#!/usr/bin/env bash

set -euo pipefail

REPO_URL="${NEXO_REPO_URL:-https://github.com/mohsen-farahani/nexo.git}"
INSTALL_DIR="${HOME}/.local/share/nexo"
BIN_DIR="${HOME}/.local/bin"

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

require_cmd git
require_cmd python3

mkdir -p "$INSTALL_DIR" "$BIN_DIR"

if [[ -d "$INSTALL_DIR/.git" ]]; then
  git -C "$INSTALL_DIR" pull --ff-only
else
  rm -rf "$INSTALL_DIR"
  git clone "$REPO_URL" "$INSTALL_DIR"
fi

python3 -m pip install --user --no-build-isolation "$INSTALL_DIR"

if [[ ! -x "${BIN_DIR}/nexo" ]]; then
  USER_BASE="$(python3 -m site --user-base)"
  if [[ -x "${USER_BASE}/bin/nexo" ]]; then
    mkdir -p "$BIN_DIR"
    ln -sf "${USER_BASE}/bin/nexo" "${BIN_DIR}/nexo"
  fi
fi

cat <<EOF

Nexo installed successfully.

Make sure this path is in your PATH:
  ${BIN_DIR}

If needed, add this line to ~/.zshrc or ~/.bashrc:
  export PATH="${BIN_DIR}:\$PATH"

Then run:
  nexo

EOF
