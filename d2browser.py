#!/usr/bin/env python3
"""Kendali d2browser di HP user lewat relay kotak-surat.
Usage: d2browser.py "<perintah>" [timeout_detik]
Perintah: info | open <url> | opennew <url> | text | taplist | tap <teks> |
  tapidx <n> | tapxy <x> <y> | inputlist | input <n> <nilai> | enter |
  back | forward | reload | switch <n> | tabs | closetab <n> | scroll [down|up|top|bottom|px] | screenshot [quality] | dialog | dialog ok [nilai] | dialog cancel | dialog clear
Alamat relay dibaca dari /data/.hermes/d2browser-relay.txt (chmod 600, rahasia:
jangan dicetak/ditulis ke file publik).

Catatan diagnosis 2026-12-19: layanan latar HP bisa hidup dan polling relay
(Remote ON, heartbeat ui=0) sementara Activity UI-nya sudah dimatikan
HyperOS saat user pindah aplikasi. HP lalu membalas ERR "aplikasi sedang
tidak terbuka". Itu BUKAN relay mati. Script ini menunggu dan mengirim
ulang sampai timeout, jadi begitu user membuka d2browser ke depan,
perintah langsung tembus tanpa perlu perintah baru.
"""
import json, os, subprocess, sys, time

RELAY_FILE = os.path.expanduser("/data/.hermes/d2browser-relay.txt")
BASE = ""
with open(RELAY_FILE) as f:
    for ln in f:
        if ln.startswith("base="):
            BASE = ln.strip().split("=", 1)[1]
assert BASE, "relay base missing"
UA = ("Mozilla/5.0 (Linux; Android 14; Mobile) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/141.0.0.0 Mobile Safari/537.36")

def curl(args):
    out = subprocess.run(["curl", "-s", "--max-time", "25", "-H", "User-Agent: " + UA] + args,
                         capture_output=True, text=True, timeout=30)
    return out.stdout

def get_res():
    try:
        return json.loads(curl([BASE + "/res"]))
    except Exception:
        return []

def attempt(cmdline, deadline):
    """Satu kali kirim. Return (status, output): status ok|noui|timeout."""
    get_res()  # buang hasil basi; /res destructive-read
    cid = str(int(time.time() * 1000))
    curl(["-X", "POST", BASE + "/cmd", "-H", "Content-Type: text/plain; charset=utf-8",
          "--data-binary", f"CMD {cid} {cmdline}"])
    parts, total = {}, None
    # Perintah normal dibalas hitungan detik; batasi satu attempt 25 detik
    # supaya retry noui tidak menggantung, tapi hormati deadline global.
    attempt_deadline = min(deadline, time.time() + 25)
    while time.time() < attempt_deadline:
        for msg in get_res():
            if msg.startswith(f"RES {cid} "):
                head, _, chunk = msg[len(f"RES {cid} "):].partition(" ")
                try:
                    p, t = head.split("/"); parts[int(p)] = chunk; total = int(t)
                except Exception:
                    pass
                if total and len(parts) >= total:
                    return "ok", "".join(parts[i] for i in sorted(parts))
            elif msg.startswith(f"OK {cid} "):
                return "ok", msg
            elif msg.startswith(f"ERR {cid} "):
                if "tidak terbuka" in msg:
                    return "noui", msg
                return "ok", msg
        time.sleep(1)
    if parts:
        return "ok", "".join(parts[i] for i in sorted(parts)) + f"\n[partial {len(parts)}/{total}]"
    return "timeout", ""

def main():
    if len(sys.argv) < 2:
        print(__doc__); return 2
    cmdline = sys.argv[1]
    timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 180
    deadline = time.time() + timeout
    saw_noui = False
    while True:
        status, out = attempt(cmdline, deadline)
        if status == "ok":
            if cmdline.startswith("screenshot"):
                # Balasan screenshot = base64 JPEG chunked; simpan jadi file
                # supaya bisa dilihat pakai vision tool, jangan cetak base64-nya.
                import base64
                try:
                    payload = out.split("base64:",1)[1] if "base64:" in out else out
                    data = base64.b64decode("".join(payload.split()))
                    path = "/data/work/d2browser-shot.jpg"
                    os.makedirs("/data/work", exist_ok=True)
                    with open(path, "wb") as f: f.write(data)
                    print(f"screenshot tersimpan: {path} ({len(data)} byte)")
                    return 0
                except Exception as e:
                    print(f"[screenshot gagal decode: {e}]", file=sys.stderr)
            print(out); return 0
        if status == "noui":
            saw_noui = True
        if time.time() >= deadline:
            break
        # UI mati / belum balas: tunggu sebentar lalu kirim ulang.
        # Begitu user membuka d2browser ke depan, attempt berikutnya tembus.
        time.sleep(min(8, max(0, deadline - time.time())))
        if time.time() >= deadline:
            break
    if saw_noui:
        print("[layanan latar d2browser HIDUP dan Remote ON, tapi UI aplikasi "
              "sedang tidak di depan (dimatikan sistem saat pindah aplikasi). "
              "Minta user membuka d2browser dan membiarkannya di depan, "
              "lalu ulangi perintah.]", file=sys.stderr)
    else:
        print(f"[tidak ada balasan {timeout}s: Remote mungkin OFF / app tertutup]",
              file=sys.stderr)
    return 1

if __name__ == "__main__":
    sys.exit(main())
