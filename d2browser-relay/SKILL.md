---
name: d2browser-relay
description: "Kendalikan d2browser di HP user (IP/perangkat asli user) lewat relay: buka URL, baca teks, tap, isi form."
version: 1.0.0
platforms: [linux]
metadata:
  hermes:
    tags: [Browser, Android, Remote, d2browser]
---

# d2browser Relay

## Kapan dipakai
- User minta buka/cek situs dari HP-nya, situs memblokir browser server, atau butuh IP/perangkat asli user.
- Syarat: d2browser di HP terbuka mode biasa + Remote ON. Kalau tidak ada balasan, laporkan apa adanya, jangan mengarang.

## Cara
Satu perintah per panggilan, tunggu hasil sebelum perintah berikutnya (kotak relay cuma muat satu):

    python3 /data/.hermes/d2browser.py "info"
    python3 /data/.hermes/d2browser.py "opennew https://example.com"
    python3 /data/.hermes/d2browser.py "text"
    python3 /data/.hermes/d2browser.py "taplist"
    python3 /data/.hermes/d2browser.py "tap <teks elemen>"
    python3 /data/.hermes/d2browser.py "inputlist"
    python3 /data/.hermes/d2browser.py "input <n> <nilai>"
    python3 /data/.hermes/d2browser.py "enter"

Perintah lain: open <url> (tab aktif), tapidx <n> (nomor dari taplist),
tapxy <x> <y> (koordinat CSS px / pecahan 0-1), back, reload, switch <n>.
Timeout bawaan 180 detik (HP bisa lambat bangun dari tidur).

## Alur baca halaman
1. `opennew <url>` -> tunggu konfirmasi.
2. `text` -> isi halaman. 3. Laporkan ke user.
Alur klik: `taplist` dulu, lalu `tap <teks>` (baris akun Google/div
clickable dikenali sejak v1.74). Alur form: `inputlist`, `input`, `enter`.

## Aturan
- Alamat relay di /data/.hermes/d2browser-relay.txt itu rahasia seperti
  password: jangan dicetak ke chat/log/file publik, jangan di-commit.
- Jangan meminta/menerima/mengisi password user lewat remote; halaman
  login: berhenti, user ketik sendiri di HP. Tombol "Login with Google"
  boleh di-tap; verifikasi HP tetap urusan user.
- CAPTCHA puzzle di-tap user sendiri.
- Jangan buka situs di luar yang diminta user.

## Diagnosis UI mati (2026-12-19)
Layanan latar bisa hidup + Remote ON sementara UI d2browser dimatikan HyperOS saat user pindah aplikasi. Tandanya balasan ERR "aplikasi sedang tidak terbuka" / heartbeat ui=0. Itu bukan relay mati dan bukan Remote OFF. Script d2browser.py sekarang menunggu + mengirim ulang sampai timeout; minta user membuka d2browser dan membiarkannya DI DEPAN selama perintah jalan, jangan pindah aplikasi dulu.
