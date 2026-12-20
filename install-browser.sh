#!/usr/bin/env bash
# Install/verify Chromium for Hermes browser tools on InstaBox (Debian).
set -euo pipefail
export HOME="${HOME:-/data/home}"
mkdir -p "$HOME/.local/bin"

find_chromium() {
  for b in chromium chromium-browser google-chrome google-chrome-stable; do
    if command -v "$b" >/dev/null 2>&1; then command -v "$b"; return 0; fi
  done
  for p in /usr/bin/chromium /usr/bin/chromium-browser /usr/bin/google-chrome; do
    if [ -x "$p" ]; then echo "$p"; return 0; fi
  done
  return 1
}

if ! CHROME="$(find_chromium)"; then
  echo "Chromium not found, installing via apt..."
  if command -v sudo >/dev/null 2>&1; then SUDO=sudo; else SUDO=""; fi
  $SUDO apt-get update
  $SUDO apt-get install -y chromium || $SUDO apt-get install -y chromium-browser
  CHROME="$(find_chromium)"
fi

ln -sf "$CHROME" "$HOME/.local/bin/chromium"
cat > "$HOME/.browser-env.sh" <<EOF
export CHROME_BIN=$CHROME
export CHROMIUM_PATH=$CHROME
export PATH="\$HOME/.local/bin:\$PATH"
EOF

echo "=== BROWSER ==="
"$CHROME" --version
"$CHROME" --headless --no-sandbox --disable-gpu --dump-dom https://example.com 2>/dev/null \
  | grep -o '<title>[^<]*</title>' || echo "headless dump-dom check skipped/failed"
echo "Set Hermes config: browser.executable_path: $CHROME"
echo "=== BROWSER OK ==="
