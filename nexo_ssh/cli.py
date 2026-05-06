from __future__ import annotations

import argparse
import curses
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


APP_TITLE = "Nexo SSH"
DEFAULT_GROUP = "default"
APP_TAGLINE = "Fast, elegant SSH access for your servers"
SAFE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


def get_data_dir() -> Path:
    override = os.environ.get("NEXO_SSH_CONFIG_DIR") or os.environ.get("NEXO_SSH_DATA_DIR")
    if override:
        return Path(override).expanduser()

    default_dir = Path.home() / ".config" / "nexo-ssh"
    default_parent = default_dir.parent
    if default_parent.exists() and os.access(default_parent, os.W_OK):
        return default_dir

    return Path.cwd() / ".data"


def get_data_file() -> Path:
    return get_data_dir() / "servers.json"


@dataclass
class Server:
    group: str
    alias: str
    user: str
    host: str
    port: int = 22

    @property
    def target(self) -> str:
        return f"{self.user}@{self.host}"

    @property
    def ssh_command(self) -> list[str]:
        return ["ssh", "-p", str(self.port), self.target]


@dataclass
class AppState:
    default_group: str = DEFAULT_GROUP
    servers: list[Server] | None = None

    def __post_init__(self) -> None:
        if self.servers is None:
            self.servers = []


def ensure_storage() -> None:
    data_dir = get_data_dir()
    data_file = get_data_file()
    data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(data_dir, 0o700)
    except PermissionError:
        pass
    if not data_file.exists():
        payload = {"default_group": DEFAULT_GROUP, "servers": []}
        data_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(data_file, 0o600)
    except PermissionError:
        pass


def load_state() -> AppState:
    ensure_storage()
    raw = json.loads(get_data_file().read_text(encoding="utf-8"))
    if isinstance(raw, list):
        servers = [Server(**item) for item in raw]
        return AppState(default_group=DEFAULT_GROUP, servers=servers)

    default_group = raw.get("default_group") or DEFAULT_GROUP
    servers = [Server(**item) for item in raw.get("servers", [])]
    return AppState(default_group=default_group, servers=servers)


def save_state(state: AppState) -> None:
    ensure_storage()
    payload = {
        "default_group": state.default_group,
        "servers": [asdict(server) for server in state.servers],
    }
    get_data_file().write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def sort_servers(servers: list[Server]) -> None:
    servers.sort(key=lambda item: (item.group, item.alias))


def find_by_alias(servers: list[Server], alias: str) -> Server | None:
    for server in servers:
        if server.alias == alias:
            return server
    return None


def filter_by_group(servers: list[Server], group: str | None) -> list[Server]:
    if not group:
        return servers
    return [server for server in servers if server.group == group]


def get_groups(servers: list[Server]) -> list[str]:
    groups = {server.group for server in servers}
    groups.add(DEFAULT_GROUP)
    return sorted(groups)


def connect_server(server: Server) -> int:
    return subprocess.run(server.ssh_command, check=False).returncode


def safe_addstr(
    stdscr: curses.window,
    y: int,
    x: int,
    text: str,
    style: int = 0,
) -> None:
    height, width = stdscr.getmaxyx()
    if y < 0 or y >= height or x >= width - 1:
        return
    max_len = max(0, width - x - 1)
    if max_len <= 0:
        return
    stdscr.addstr(y, x, text[:max_len], style)


def draw_box(
    stdscr: curses.window,
    y: int,
    x: int,
    width: int,
    height: int,
    title: str | None = None,
    style: int = 0,
) -> None:
    if width < 4 or height < 3:
        return
    safe_addstr(stdscr, y, x, "╭" + "─" * (width - 2) + "╮", style)
    for row in range(1, height - 1):
        safe_addstr(stdscr, y + row, x, "│", style)
        safe_addstr(stdscr, y + row, x + width - 1, "│", style)
    safe_addstr(stdscr, y + height - 1, x, "╰" + "─" * (width - 2) + "╯", style)
    if title:
        label = f" {title} "
        safe_addstr(stdscr, y, x + 2, label, style | curses.A_BOLD)


def collect_stats(state: AppState) -> list[tuple[str, str]]:
    total_servers = len(state.servers)
    groups = get_groups(state.servers)
    active_groups = len({server.group for server in state.servers})
    ports = len({server.port for server in state.servers}) or 0
    return [
        ("Servers", str(total_servers)),
        ("Groups", str(active_groups)),
        ("Default", state.default_group),
        ("Ports", str(ports)),
    ]


def render_plain_table(servers: list[Server]) -> str:
    headers = ["Group", "Alias", "User", "Host", "Port"]
    rows = [[server.group, server.alias, server.user, server.host, str(server.port)] for server in servers]
    widths = [len(header) for header in headers]
    for row in rows:
        for idx, value in enumerate(row):
            widths[idx] = max(widths[idx], len(value))

    def row_text(values: list[str]) -> str:
        return " │ ".join(value.ljust(widths[idx]) for idx, value in enumerate(values))

    top = "┌" + "┬".join("─" * (width + 2) for width in widths) + "┐"
    mid = "├" + "┼".join("─" * (width + 2) for width in widths) + "┤"
    bottom = "└" + "┴".join("─" * (width + 2) for width in widths) + "┘"
    lines = [top, "│ " + row_text(headers) + " │", mid]
    lines.extend("│ " + row_text(row) + " │" for row in rows)
    lines.append(bottom)
    return "\n".join(lines)


def cmd_add(args: argparse.Namespace) -> int:
    state = load_state()
    group = (args.group or state.default_group).strip()
    alias = args.alias.strip()
    user = args.user.strip()
    host = args.host.strip()
    port = int(args.port)
    error = validate_form(
        {"group": group, "alias": alias, "user": user, "host": host, "port": str(port)},
        state,
    )
    if error:
        print(error, file=sys.stderr)
        return 1
    if find_by_alias(state.servers, alias):
        print(f"Alias '{alias}' already exists.", file=sys.stderr)
        return 1

    state.servers.append(
        Server(
            group=group,
            alias=alias,
            user=user,
            host=host,
            port=port,
        )
    )
    sort_servers(state.servers)
    save_state(state)
    print(f"Added server '{alias}' in group '{group}'.")
    return 0


def cmd_add_interactive(_: argparse.Namespace) -> int:
    return curses.wrapper(run_add_form)


def cmd_list(args: argparse.Namespace) -> int:
    state = load_state()
    servers = filter_by_group(state.servers, args.group)
    if not servers:
        print("No servers found.")
        return 0
    print(render_plain_table(servers))
    return 0


def cmd_groups(_: argparse.Namespace) -> int:
    state = load_state()
    groups = get_groups(state.servers)
    for group in groups:
        count = sum(1 for server in state.servers if server.group == group)
        marker = " (default)" if group == state.default_group else ""
        print(f"• {group} [{count}]{marker}")
    return 0


def cmd_set_default_group(args: argparse.Namespace) -> int:
    state = load_state()
    group = args.group.strip()
    if not SAFE_NAME_PATTERN.fullmatch(group):
        print("Default group may only contain letters, numbers, dot, dash, and underscore.", file=sys.stderr)
        return 1
    state.default_group = group
    save_state(state)
    print(f"Default group set to '{group}'.")
    return 0


def cmd_add_group(args: argparse.Namespace) -> int:
    group = args.group.strip()
    if not SAFE_NAME_PATTERN.fullmatch(group):
        print("Group may only contain letters, numbers, dot, dash, and underscore.", file=sys.stderr)
        return 1
    print(f"Group '{group}' is ready to use.")
    return 0


def draw_header(stdscr: curses.window, subtitle: str) -> None:
    height, width = stdscr.getmaxyx()
    safe_addstr(stdscr, 0, 2, "●", curses.color_pair(2) | curses.A_BOLD)
    safe_addstr(stdscr, 0, 4, APP_TITLE, curses.color_pair(6) | curses.A_BOLD)
    safe_addstr(stdscr, 0, max(2, width - 24), "Terminal SSH Manager", curses.color_pair(3))
    safe_addstr(stdscr, 2, 2, subtitle, curses.color_pair(3))


def draw_footer(stdscr: curses.window, text: str) -> None:
    height, width = stdscr.getmaxyx()
    safe_addstr(stdscr, height - 2, 2, text, curses.color_pair(4))


def draw_hero(stdscr: curses.window, state: AppState) -> int:
    _, width = stdscr.getmaxyx()
    hero_width = min(max(56, width - 4), 92)
    hero_x = max(2, (width - hero_width) // 2)
    hero_y = 4
    draw_box(stdscr, hero_y, hero_x, hero_width, 8, "Overview", curses.color_pair(6))
    safe_addstr(stdscr, hero_y + 1, hero_x + 3, APP_TITLE, curses.color_pair(2) | curses.A_BOLD)
    safe_addstr(stdscr, hero_y + 2, hero_x + 3, APP_TAGLINE, curses.color_pair(5))
    safe_addstr(
        stdscr,
        hero_y + 4,
        hero_x + 3,
        "Manage aliases, browse groups, and connect instantly with Enter.",
        curses.color_pair(3),
    )
    safe_addstr(
        stdscr,
        hero_y + 5,
        hero_x + 3,
        f"Default group: {state.default_group}",
        curses.color_pair(4) | curses.A_BOLD,
    )
    return hero_y + 9


def draw_stats(stdscr: curses.window, state: AppState, start_y: int) -> int:
    _, width = stdscr.getmaxyx()
    stats = collect_stats(state)
    gap = 2
    card_width = max(16, min(22, (width - 6 - gap * (len(stats) - 1)) // len(stats)))
    total_width = card_width * len(stats) + gap * (len(stats) - 1)
    start_x = max(2, (width - total_width) // 2)

    for idx, (label, value) in enumerate(stats):
        x = start_x + idx * (card_width + gap)
        draw_box(stdscr, start_y, x, card_width, 5, label, curses.color_pair(7))
        safe_addstr(stdscr, start_y + 2, x + 3, value, curses.color_pair(2) | curses.A_BOLD)

    return start_y + 6


def validate_form(form: dict[str, str], state: AppState) -> str | None:
    alias = form["alias"].strip()
    group = normalize_group(form["group"], state)
    user = form["user"].strip()
    host = form["host"].strip()
    port = form["port"].strip() or "22"
    if not alias:
        return "Alias is required."
    if not SAFE_NAME_PATTERN.fullmatch(alias):
        return "Alias may only contain letters, numbers, dot, dash, and underscore."
    if find_by_alias(state.servers, alias):
        return "Alias already exists."
    if not SAFE_NAME_PATTERN.fullmatch(group):
        return "Group may only contain letters, numbers, dot, dash, and underscore."
    if not user:
        return "User is required."
    if not SAFE_NAME_PATTERN.fullmatch(user):
        return "User may only contain letters, numbers, dot, dash, and underscore."
    if not host:
        return "Host is required."
    if any(char.isspace() for char in host):
        return "Host may not contain spaces."
    if not port.isdigit() or not (1 <= int(port) <= 65535):
        return "Port must be between 1 and 65535."
    return None


def normalize_group(value: str, state: AppState) -> str:
    return value.strip() or state.default_group


def draw_input_field(
    stdscr: curses.window,
    y: int,
    x: int,
    width: int,
    label: str,
    value: str,
    active: bool,
    hint: str = "",
) -> None:
    label_style = curses.color_pair(2) | curses.A_BOLD if active else curses.color_pair(3)
    field_style = curses.color_pair(1) | curses.A_BOLD if active else curses.color_pair(5)
    safe_addstr(stdscr, y, x, label, label_style)
    draw_box(stdscr, y + 1, x, width, 3, None, field_style)
    display = value if value else hint
    display_style = field_style if value else curses.color_pair(4)
    safe_addstr(stdscr, y + 2, x + 2, display, display_style)
    

def draw_summary_card(stdscr: curses.window, y: int, x: int, width: int, form: dict[str, str], state: AppState) -> None:
    draw_box(stdscr, y, x, width, 9, "Quick Preview", curses.color_pair(7))
    group = normalize_group(form["group"], state)
    alias = form["alias"] or "not-set"
    user = form["user"] or "user"
    host = form["host"] or "host"
    port = form["port"].strip() or "22"
    lines = [
        f"Alias   : {alias}",
        f"Group   : {group}",
        f"Target  : {user}@{host}",
        f"Port    : {port}",
    ]
    for idx, line in enumerate(lines):
        style = curses.color_pair(5)
        safe_addstr(stdscr, y + 2 + idx, x + 2, line, style)
    safe_addstr(stdscr, y + 6, x + 2, f"ssh -p {port} {user}@{host}", curses.color_pair(2) | curses.A_BOLD)


def draw_status_banner(stdscr: curses.window, y: int, x: int, width: int, text: str, is_error: bool = False) -> None:
    style = curses.color_pair(4) if is_error else curses.color_pair(3)
    draw_box(stdscr, y, x, width, 3, "Status", style)
    safe_addstr(stdscr, y + 1, x + 2, text, style | curses.A_BOLD)


def choose_group_tui(stdscr: curses.window, state: AppState, current: str) -> str | None:
    groups = get_groups(state.servers) + ["+ Create New Group"]
    index = groups.index(current) if current in groups else 0

    while True:
        stdscr.clear()
        draw_header(stdscr, "Choose a group for this server")
        draw_box(stdscr, 5, 2, max(36, min(60, stdscr.getmaxyx()[1] - 4)), len(groups) + 4, "Group Picker", curses.color_pair(6))
        for offset, group in enumerate(groups):
            row = 7 + offset
            prefix = "❯ " if offset == index else "  "
            style = curses.color_pair(1) | curses.A_BOLD if offset == index else curses.color_pair(5)
            safe_addstr(stdscr, row, 5, f"{prefix}{group}", style)
        draw_footer(stdscr, "↑/↓ move • Enter select • q cancel")
        stdscr.refresh()

        key = stdscr.getch()
        if key in (curses.KEY_UP, ord("k")):
            index = (index - 1) % len(groups)
        elif key in (curses.KEY_DOWN, ord("j")):
            index = (index + 1) % len(groups)
        elif key in (10, 13, curses.KEY_ENTER):
            if groups[index] == "+ Create New Group":
                return edit_inline_value(stdscr, "New Group", "", "Type new group name")
            return groups[index]
        elif key in (27, ord("q")):
            return None


def edit_inline_value(stdscr: curses.window, label: str, initial: str, hint: str) -> str | None:
    value = initial
    curses.curs_set(1)
    while True:
        stdscr.clear()
        draw_header(stdscr, f"Editing {label}")
        draw_box(stdscr, 6, 2, max(48, min(72, stdscr.getmaxyx()[1] - 4)), 7, label, curses.color_pair(6))
        draw_input_field(stdscr, 8, 5, max(38, min(62, stdscr.getmaxyx()[1] - 10)), "Value", value, True, hint)
        draw_footer(stdscr, "Type text • Backspace delete • Enter save • Esc cancel")
        stdscr.move(11, min(stdscr.getmaxyx()[1] - 3, 7 + len(value)))
        stdscr.refresh()

        key = stdscr.getch()
        if key in (10, 13, curses.KEY_ENTER):
            curses.curs_set(0)
            return value.strip()
        if key == 27:
            curses.curs_set(0)
            return None
        if key in (curses.KEY_BACKSPACE, 127, 8):
            value = value[:-1]
        elif 32 <= key <= 126:
            value += chr(key)


def run_add_form(stdscr: curses.window) -> int:
    curses.curs_set(0)
    curses.use_default_colors()
    curses.start_color()
    curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_CYAN)
    curses.init_pair(2, curses.COLOR_CYAN, -1)
    curses.init_pair(3, curses.COLOR_MAGENTA, -1)
    curses.init_pair(4, curses.COLOR_YELLOW, -1)
    curses.init_pair(5, curses.COLOR_WHITE, -1)
    curses.init_pair(6, curses.COLOR_BLUE, -1)
    curses.init_pair(7, curses.COLOR_GREEN, -1)
    stdscr.keypad(True)

    state = load_state()
    form = {
        "group": state.default_group,
        "alias": "",
        "user": "",
        "host": "",
        "port": "22",
    }
    field_order = ["group", "alias", "user", "host", "port"]
    labels = {
        "group": "Group",
        "alias": "Alias",
        "user": "User",
        "host": "Host / IP",
        "port": "Port",
    }
    hints = {
        "group": "Press Enter to choose or create",
        "alias": "example: api-prod-1",
        "user": "example: ubuntu",
        "host": "example: 192.168.1.20",
        "port": "default: 22",
    }
    active = 0
    status = "Type directly in the active field • Ctrl+S saves"
    status_error = False

    while True:
        stdscr.clear()
        height, width = stdscr.getmaxyx()
        form_width = min(70, max(54, width - 8))
        form_x = max(2, (width - form_width) // 2)

        draw_header(stdscr, "Simple and fast server setup")
        draw_box(stdscr, 4, form_x, form_width, 24, "Add SSH Server", curses.color_pair(6))
        safe_addstr(stdscr, 6, form_x + 2, "Fill the fields here. Enter moves forward, Ctrl+S saves instantly.", curses.color_pair(3))

        draw_input_field(stdscr, 8, form_x + 2, form_width - 4, labels["group"], form["group"], field_order[active] == "group", hints["group"])
        draw_input_field(stdscr, 12, form_x + 2, form_width - 4, labels["alias"], form["alias"], field_order[active] == "alias", hints["alias"])
        draw_input_field(stdscr, 16, form_x + 2, form_width - 4, labels["user"], form["user"], field_order[active] == "user", hints["user"])
        draw_input_field(stdscr, 20, form_x + 2, form_width - 4, labels["host"], form["host"], field_order[active] == "host", hints["host"])
        draw_input_field(stdscr, 24, form_x + 2, form_width - 4, labels["port"], form["port"], field_order[active] == "port", hints["port"])

        draw_summary_card(stdscr, 29, form_x, form_width, form, state)
        draw_status_banner(stdscr, 39, form_x, form_width, status, status_error)

        draw_footer(stdscr, "↑/↓ move • type directly • Enter next • Ctrl+S save • q cancel")
        active_field = field_order[active]
        if active_field in form:
            cursor_y = {"group": 10, "alias": 14, "user": 18, "host": 22, "port": 26}[active_field]
            cursor_x = form_x + 4 + len(form[active_field])
            stdscr.move(cursor_y, min(form_x + form_width - 3, cursor_x))
            curses.curs_set(1)
        else:
            curses.curs_set(0)
        stdscr.refresh()

        key = stdscr.getch()
        if key in (curses.KEY_UP, ord("k")):
            active = (active - 1) % len(field_order)
        elif key in (curses.KEY_DOWN, ord("j")):
            active = (active + 1) % len(field_order)
        elif key in (27, ord("q")):
            return 0
        elif key == 19:
            error = validate_form(form, state)
            if error:
                status = error
                status_error = True
                continue
            code = cmd_add(
                argparse.Namespace(
                    group=normalize_group(form["group"], state),
                    alias=form["alias"].strip(),
                    user=form["user"].strip(),
                    host=form["host"].strip(),
                    port=int(form["port"].strip() or "22"),
                )
            )
            status = "Server saved successfully."
            status_error = False
            return code
        elif key in (10, 13, curses.KEY_ENTER):
            current = field_order[active]
            if current == "group":
                selected = choose_group_tui(stdscr, state, normalize_group(form["group"], state))
                if selected is not None and selected.strip():
                    form["group"] = selected.strip()
                    status = f"Selected group: {form['group']}"
                    status_error = False
            else:
                active = (active + 1) % len(field_order)
                status_error = False
        elif key in (curses.KEY_BACKSPACE, 127, 8):
            current = field_order[active]
            if current in form and current != "group":
                form[current] = form[current][:-1]
                status = f"{labels[current]} updated."
                status_error = False
        elif 32 <= key <= 126:
            current = field_order[active]
            if current in form and current != "group":
                form[current] += chr(key)
                status = f"{labels[current]} updated."
                status_error = False


def interactive_menu(
    stdscr: curses.window,
    title: str,
    subtitle: str,
    items: list[str],
    footer: str,
    top_y: int = 4,
    state: AppState | None = None,
) -> int | None:
    index = 0
    while True:
        stdscr.clear()
        draw_header(stdscr, subtitle)
        if state is not None and top_y > 4:
            stats_y = draw_hero(stdscr, state)
            top_y = draw_stats(stdscr, state, stats_y) + 1
        draw_box(stdscr, top_y, 2, max(34, min(56, stdscr.getmaxyx()[1] - 4)), len(items) + 4, title, curses.color_pair(6))

        for offset, item in enumerate(items):
            row = top_y + 2 + offset
            prefix = "❯ " if offset == index else "  "
            style = curses.color_pair(1) | curses.A_BOLD if offset == index else curses.color_pair(5)
            safe_addstr(stdscr, row, 5, f"{prefix}{item}", style)

        draw_footer(stdscr, footer)
        stdscr.refresh()

        key = stdscr.getch()
        if key in (curses.KEY_UP, ord("k")):
            index = (index - 1) % len(items)
        elif key in (curses.KEY_DOWN, ord("j")):
            index = (index + 1) % len(items)
        elif key in (10, 13, curses.KEY_ENTER):
            return index
        elif key in (27, ord("q")):
            return None


def draw_server_browser(
    stdscr: curses.window,
    title: str,
    servers: list[Server],
    selected: int,
    group_label: str,
) -> None:
    stdscr.clear()
    draw_header(stdscr, f"{group_label} • {len(servers)} server(s)")
    height, width = stdscr.getmaxyx()
    draw_box(stdscr, 4, 2, max(40, width - 4), min(height - 8, len(servers) + 8), title, curses.color_pair(6))

    headers = ["Alias", "User", "Host", "Port", "Group"]
    rows = [[server.alias, server.user, server.host, str(server.port), server.group] for server in servers]
    widths = [len(header) for header in headers]
    for row in rows:
        for idx, value in enumerate(row):
            widths[idx] = max(widths[idx], len(value))

    x = 4
    for idx, header in enumerate(headers):
        safe_addstr(stdscr, 6, x, header.ljust(widths[idx] + 2), curses.color_pair(3) | curses.A_BOLD)
        x += widths[idx] + 3

    for offset, row in enumerate(rows):
        y = 8 + offset
        x = 4
        style = curses.color_pair(1) | curses.A_BOLD if offset == selected else curses.color_pair(5)
        marker = "❯ " if offset == selected else "  "
        safe_addstr(stdscr, y, x, marker, style)
        x += 2
        for idx, value in enumerate(row):
            safe_addstr(stdscr, y, x, value.ljust(widths[idx] + 2), style)
            x += widths[idx] + 3

    selected_server = servers[selected]
    info_y = 10 + len(servers)
    draw_box(stdscr, info_y, 2, max(40, width - 4), 4, "Quick Connect", curses.color_pair(7))
    safe_addstr(
        stdscr,
        info_y + 1,
        4,
        f"ssh -p {selected_server.port} {selected_server.user}@{selected_server.host}",
        curses.color_pair(2) | curses.A_BOLD,
    )
    draw_footer(stdscr, "↑/↓ move • Enter connect • g groups • a add • q back")


def browse_servers(stdscr: curses.window, state: AppState, group: str | None = None) -> int:
    servers = filter_by_group(state.servers, group)
    if not servers:
        stdscr.clear()
        draw_header(stdscr, "No servers found")
        draw_footer(stdscr, "Press any key to go back")
        stdscr.refresh()
        stdscr.getch()
        return 0

    selected = 0
    while True:
        label = f"Group: {group or 'All'}"
        draw_server_browser(stdscr, "Servers", servers, selected, label)
        stdscr.refresh()
        key = stdscr.getch()
        if key in (curses.KEY_UP, ord("k")):
            selected = (selected - 1) % len(servers)
        elif key in (curses.KEY_DOWN, ord("j")):
            selected = (selected + 1) % len(servers)
        elif key in (10, 13, curses.KEY_ENTER):
            curses.endwin()
            return connect_server(servers[selected])
        elif key == ord("a"):
            curses.endwin()
            return cmd_add_interactive(argparse.Namespace())
        elif key in (27, ord("q")):
            return 0


def browse_groups(stdscr: curses.window, state: AppState) -> int:
    groups = ["All Servers"] + get_groups(state.servers)
    while True:
        choice = interactive_menu(
            stdscr,
            "Groups",
            f"Default group: {state.default_group}",
            groups,
            "↑/↓ move • Enter open • d set default • q back",
            top_y=6,
        )
        if choice is None:
            return 0
        if choice == 0:
            code = browse_servers(stdscr, state, None)
        else:
            code = browse_servers(stdscr, state, groups[choice])
        if code != 0:
            return code


def server_menu(stdscr: curses.window, state: AppState) -> int:
    items = [
        "Show All Servers",
        "Show Servers By Group",
        "Add Server",
        "Back",
    ]
    while True:
        choice = interactive_menu(
            stdscr,
            "Server Menu",
            "Manage and connect to SSH servers",
            items,
            "↑/↓ move • Enter select • q back",
            top_y=18,
            state=state,
        )
        if choice is None or choice == 3:
            return 0
        if choice == 0:
            code = browse_servers(stdscr, state, None)
            if code != 0:
                return code
        elif choice == 1:
            return browse_groups(stdscr, state)
        elif choice == 2:
            return cmd_add_interactive(argparse.Namespace())


def group_menu(stdscr: curses.window, state: AppState) -> int:
    items = [
        "Show Groups",
        "Browse Group Servers",
        "Add Group",
        f"Set Default Group ({state.default_group})",
        "Back",
    ]
    while True:
        choice = interactive_menu(
            stdscr,
            "Group Menu",
            "Organize your SSH servers by group",
            items,
            "↑/↓ move • Enter select • q back",
            top_y=18,
            state=state,
        )
        if choice is None or choice == 4:
            return 0
        if choice == 0:
            return browse_groups(stdscr, state)
        if choice == 1:
            return browse_groups(stdscr, state)
        if choice == 2:
            group = edit_inline_value(stdscr, "New Group", "", "Type new group")
            if group:
                return cmd_add_group(argparse.Namespace(group=group))
            return 0
        if choice == 3:
            group = edit_inline_value(stdscr, "Default Group", state.default_group, "Type default group")
            if group:
                return cmd_set_default_group(argparse.Namespace(group=group))
            return 0


def run_tui(stdscr: curses.window) -> int:
    curses.curs_set(0)
    curses.use_default_colors()
    curses.start_color()
    curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_CYAN)
    curses.init_pair(2, curses.COLOR_CYAN, -1)
    curses.init_pair(3, curses.COLOR_MAGENTA, -1)
    curses.init_pair(4, curses.COLOR_YELLOW, -1)
    curses.init_pair(5, curses.COLOR_WHITE, -1)
    curses.init_pair(6, curses.COLOR_BLUE, -1)
    curses.init_pair(7, curses.COLOR_GREEN, -1)
    stdscr.keypad(True)

    while True:
        state = load_state()
        items = [
            "Server",
            "Group",
            "Quit",
        ]
        choice = interactive_menu(
            stdscr,
            "Main Menu",
            "Fast SSH access with arrow keys",
            items,
            "↑/↓ move • Enter select • q quit",
            top_y=18,
            state=state,
        )

        if choice is None or choice == 2:
            return 0
        if choice == 0:
            code = server_menu(stdscr, state)
            if code != 0:
                return code
        elif choice == 1:
            code = group_menu(stdscr, state)
            if code != 0:
                return code
        elif choice == 2:
            return 0


def cmd_menu(_: argparse.Namespace) -> int:
    return curses.wrapper(run_tui)


def cmd_select(args: argparse.Namespace) -> int:
    state = load_state()
    servers = filter_by_group(state.servers, args.group)
    if not servers:
        print("No servers found.")
        return 0
    if args.connect:
        return curses.wrapper(lambda stdscr: browse_servers(stdscr, state, args.group))
    print(render_plain_table(servers))
    return 0


def cmd_ssh(args: argparse.Namespace) -> int:
    state = load_state()
    server = find_by_alias(state.servers, args.alias)
    if not server:
        print(f"Alias '{args.alias}' not found.", file=sys.stderr)
        return 1
    if args.print_only:
        print(" ".join(server.ssh_command))
        return 0
    return connect_server(server)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nexo", description="Manage SSH servers with a terminal UI.")
    subparsers = parser.add_subparsers(dest="command")

    add_parser = subparsers.add_parser("add", help="Add a new server")
    add_parser.add_argument("--group", help="Group name")
    add_parser.add_argument("--alias", required=True, help="Unique alias name")
    add_parser.add_argument("--user", required=True, help="SSH user")
    add_parser.add_argument("--host", required=True, help="Server IP or hostname")
    add_parser.add_argument("--port", type=int, default=22, help="SSH port")
    add_parser.set_defaults(func=cmd_add)

    list_parser = subparsers.add_parser("list", help="List servers")
    list_parser.add_argument("--group", help="Filter by group")
    list_parser.set_defaults(func=cmd_list)

    groups_parser = subparsers.add_parser("groups", help="Show groups")
    groups_parser.set_defaults(func=cmd_groups)

    default_parser = subparsers.add_parser("default-group", help="Set default group")
    default_parser.add_argument("group", help="Default group name")
    default_parser.set_defaults(func=cmd_set_default_group)

    select_parser = subparsers.add_parser("select", help="Open interactive server browser")
    select_parser.add_argument("--group", help="Filter by group")
    select_parser.add_argument("--connect", action="store_true", help="Connect from the browser")
    select_parser.set_defaults(func=cmd_select)

    ssh_parser = subparsers.add_parser("ssh", help="Connect by alias")
    ssh_parser.add_argument("alias", help="Server alias")
    ssh_parser.add_argument("--print-only", action="store_true", help="Print the SSH command")
    ssh_parser.set_defaults(func=cmd_ssh)

    menu_parser = subparsers.add_parser("menu", help="Open interactive menu")
    menu_parser.set_defaults(func=cmd_menu)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if not getattr(args, "command", None):
        args = argparse.Namespace(func=cmd_menu)
    raise SystemExit(args.func(args))
