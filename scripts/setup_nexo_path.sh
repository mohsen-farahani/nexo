#!/usr/bin/env bash

set -euo pipefail

python_bin_dir="$(python3 -m site --user-base)/bin"
shell_rc="$HOME/.zshrc"

echo "Detected user script path:"
echo "  $python_bin_dir"
echo

if [[ ":$PATH:" == *":$python_bin_dir:"* ]]; then
  echo "Your PATH already includes $python_bin_dir"
  exit 0
fi

echo "Add this line to $shell_rc:"
echo
echo "export PATH=\"$python_bin_dir:\$PATH\""
echo
echo "Then run:"
echo "source $shell_rc"
