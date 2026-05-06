# Nexo SSH

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![GitHub Repo](https://img.shields.io/badge/github-mohsen--farahani%2Fnexo-black.svg)](https://github.com/mohsen-farahani/nexo)

Elegant terminal access for SSH servers with a keyboard-driven interface.

## Goal

Nexo SSH makes server access faster, cleaner, and easier to manage from the terminal.
Instead of remembering SSH commands, ports, aliases, or groups, users browse a polished
interface, select a target, and connect instantly.

It is designed for people who work with multiple servers and want a better terminal
experience around SSH without exposing implementation details to end users.

## Why Nexo

- Fast access to SSH targets by alias
- Group-based organization for servers
- Arrow-key navigation in terminal
- Direct connect from the UI
- Clean local storage for server definitions
- Default group support for faster setup

## Main Menus

### Server

- Show all servers
- Show servers by group
- Add server

### Group

- Show groups
- Browse group servers
- Add group
- Set default group

## Preview

Example terminal preview:

```text
╭────────────────────────────── Nexo SSH ──────────────────────────────╮
│ Fast, elegant SSH access for your servers                            │
│                                                                      │
│  Servers      8      Groups      3      Default      prod            │
│                                                                      │
│  ❯ Server                                                           │
│    Group                                                            │
│    Quit                                                             │
│                                                                      │
│  Connection Summary                                                  │
│  Alias   : api-prod-1                                                │
│  Group   : prod                                                      │
│  Target  : ubuntu@10.0.0.10                                          │
│  Command : ssh -p 22 ubuntu@10.0.0.10                                │
╰──────────────────────────────────────────────────────────────────────╯
```

Preview asset: `assets/preview.txt:1`

## Installation

### macOS

```bash
curl -fsSL https://raw.githubusercontent.com/mohsen-farahani/nexo/main/install/install.sh | bash
```

### Linux

```bash
curl -fsSL https://raw.githubusercontent.com/mohsen-farahani/nexo/main/install/install.sh | bash
```

After installation:

```bash
nexo
```

If `nexo` is not found, add this to your shell config:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

## Security Notes

- Stored configuration is written with user-only permissions when possible
- SSH commands are executed without a shell wrapper
- Server alias, group, and user fields are validated to reduce unsafe input
- Host values reject whitespace to avoid malformed targets

## License

MIT — see `LICENSE`
