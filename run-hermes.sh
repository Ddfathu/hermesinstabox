#!/usr/bin/env bash
export HOME=/data/home
export HERMES_HOME=/data/.hermes
export ANDROID_HOME=/data/toolchain/android-sdk ANDROID_SDK_ROOT=/data/toolchain/android-sdk GRADLE_USER_HOME=/data/.gradle
export PATH="/data/home/.local/bin:/data/toolchain/kotlin/bin:/data/toolchain/gradle/bin:/data/toolchain/android-sdk/cmdline-tools/latest/bin:/data/toolchain/android-sdk/build-tools/34.0.0:/data/toolchain/android-sdk/platform-tools:/data/hermes-venv/bin:/usr/local/bin:$PATH"
export CHROME_BIN=/usr/bin/chromium CHROMIUM_PATH=/usr/bin/chromium
cd /data/work || exit 1

# Health endpoint buat pinger eksternal: request ke public port
# dihitung aktivitas InstaBox dan membangunkan mesin yang idle-pause.
if ! curl -fsS --max-time 2 http://127.0.0.1:8080/health >/dev/null 2>&1; then
  nohup python3 - <<'PY' >/data/.hermes/health.log 2>&1 &
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith('/health'):
            body=b'{"ok":true,"service":"hermes-instabox"}'
            self.send_response(200); self.send_header('content-type','application/json'); self.send_header('content-length',str(len(body))); self.end_headers(); self.wfile.write(body)
        else:
            self.send_response(404); self.end_headers()
    def log_message(self,*a): pass
HTTPServer(('0.0.0.0',8080),H).serve_forever()
PY
fi

# Fitur pindah provider + cap konteks 128k wajib, dipasang ulang tiap
# start: default gemini-lb, alias /model gemini|lb|default, quick command
# /gemini /lb /resetprovider. Tanpa context_length sesi membengkak tanpa
# compression sampai request raksasa kena 429 beruntun.
if [ -f /data/home/ensure-provider-aliases.py ]; then
  /data/hermes-venv/bin/python /data/home/ensure-provider-aliases.py || true
fi
python3 - <<'PY' || true
import json, pathlib, re
# Hormati pilihan /contextlen user (provider-models.json); 128k cuma
# default kalau store belum ada/rusak. Dulu nilai ini dipaksa 128000
# tiap start, jadi pilihan 64k user balik sendiri habis cooldown.
ctx = 128000
try:
    _v = int(json.loads(pathlib.Path(
        '/data/.hermes/provider-models.json').read_text())['context_length'])
    if 4096 <= _v <= 2000000:
        ctx = _v
except Exception:
    pass
cfg = pathlib.Path('/data/.hermes/config.yaml')
if cfg.exists():
    t = cfg.read_text()
    if re.search(r'^\s*context_length:', t, re.M):
        t = re.sub(r'^(\s*context_length:).*', rf'\g<1> {ctx}', t, count=1, flags=re.M)
    else:
        t = re.sub(r'^(model:\n(?:[ \t]+.*\n)*?)(?=\S)',
                   lambda m: m.group(1).rstrip('\n') + f'\n  context_length: {ctx}\n',
                   t, count=1, flags=re.M)
    cfg.write_text(t)
PY

while true; do
  echo "[$(date -Is)] starting hermes gateway"
  hermes gateway run
  echo "[$(date -Is)] gateway exited rc=$?, restart in 5s"
  sleep 5
done
