#!/usr/bin/env bash
# Install d2browser relay skill + script into Hermes home.
# Relay address is a secret: this script NEVER writes a real one.
# It only creates a placeholder file if none exists; fill it yourself.
set -euo pipefail
export HERMES_HOME="${HERMES_HOME:-/data/.hermes}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HERMES_HOME/skills/productivity/d2browser-relay"
cp "$SCRIPT_DIR/d2browser-relay/SKILL.md" \
   "$HERMES_HOME/skills/productivity/d2browser-relay/SKILL.md"
cp "$SCRIPT_DIR/d2browser.py" "$HERMES_HOME/d2browser.py"
chmod 600 "$HERMES_HOME/d2browser.py"
if [ ! -f "$HERMES_HOME/d2browser-relay.txt" ]; then
  printf 'base=https://YOUR-RELAY-EXAMPLE.invalid\n' > "$HERMES_HOME/d2browser-relay.txt"
  chmod 600 "$HERMES_HOME/d2browser-relay.txt"
  echo "Created placeholder $HERMES_HOME/d2browser-relay.txt"
  echo "Edit it yourself and replace the base= value with your own relay address."
  echo "Never commit or share that file."
else
  chmod 600 "$HERMES_HOME/d2browser-relay.txt"
  echo "Existing relay file kept untouched."
fi
python3 -m py_compile "$HERMES_HOME/d2browser.py"
echo "=== D2BROWSER SKILL OK ==="
echo "Test (d2browser open on phone, Remote ON):"
echo "  python3 $HERMES_HOME/d2browser.py \"info\""
