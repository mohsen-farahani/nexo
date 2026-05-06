#!/usr/bin/env bash

set -euo pipefail

echo "Release checklist"
echo "1. Review README, LICENSE, SECURITY.md"
echo "2. Run: python3 -m pip install --user --no-build-isolation ."
echo "3. Run: python3 -m nexo_ssh list"
echo "4. Push to main"
echo "5. Verify installer URL:"
echo "   curl -fsSL https://raw.githubusercontent.com/mohsen-farahani/nexo/main/install/install.sh | bash"
