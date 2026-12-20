#!/usr/bin/env bash
set -euo pipefail
export HOME=/data/home
export HERMES_HOME=/data/.hermes
export UV_PYTHON_INSTALL_DIR=/data/.uv-python
export UV_CACHE_DIR=/data/.uv-cache
export PATH="$HOME/.local/bin:/usr/local/bin:$PATH"
mkdir -p "$HERMES_HOME" /data/work "$HOME/.local/bin"

if [ -d /data/hermes-agent/.git ]; then
  git -C /data/hermes-agent pull --ff-only
else
  git clone --depth 1 https://github.com/NousResearch/hermes-agent /data/hermes-agent
fi

uv python install 3.14
if [ ! -x /data/hermes-venv/bin/python ]; then
  uv venv --python 3.14 /data/hermes-venv
fi
uv pip install --python /data/hermes-venv/bin/python -e '/data/hermes-agent[all]'
ln -sf /data/hermes-venv/bin/hermes "$HOME/.local/bin/hermes"

echo "=== HERMES VERSION ==="
/data/hermes-venv/bin/python --version
/data/hermes-venv/bin/hermes --version || true
/data/hermes-venv/bin/hermes --help | head -40
echo "=== BROWSER ==="
chromium --version || chromium-browser --version || google-chrome --version || echo "chromium missing (template agent-browser seharusnya bawa)"

# Pembuat APK sekalian, kalau script-nya ada di folder yang sama
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$SCRIPT_DIR/install-apk-tools.sh" ]; then
  bash "$SCRIPT_DIR/install-apk-tools.sh"
fi
echo "=== INSTALL OK ==="
