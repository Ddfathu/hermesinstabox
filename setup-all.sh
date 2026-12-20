#!/usr/bin/env bash
# Complete Hermes InstaBox setup:
# Hermes Agent + Chromium browser + APK build toolchain + d2browser skill.
set -euo pipefail
cd "$(dirname "$0")"
bash install-browser.sh
bash install-hermes.sh
bash install-apk-tools.sh
bash install-d2browser-skill.sh
cp TOOLS-INSTABOX.md "${HERMES_HOME:-/data/.hermes}/TOOLS-INSTABOX.md" 2>/dev/null || true
echo "=== SETUP ALL OK ==="
echo "Next: fill /data/.hermes/.env (see .env.example), set brain/model in Hermes config,"
echo "fill d2browser relay placeholder if used, then run: bash run-hermes.sh"
