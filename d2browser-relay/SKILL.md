---
name: d2browser-relay
description: "Kendalikan d2browser di HP user (IP/perangkat asli user) lewat relay: buka URL, baca teks, tap, isi form, daftar/login tanpa kehilangan tab OTP."
version: 1.2.0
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
    python3 /data/.hermes/d2browser.py "switch <n>"

Perintah lain: open <url> (MENGGANTI isi tab aktif), tapidx <n> (nomor dari
taplist), tapxy <x> <y> (koordinat CSS px / pecahan 0-1), back, reload,
dialog (lihat dialog JS terakhir), dialog ok [nilai] (jawab OK/prompt),
dialog cancel (batalkan confirm/prompt), dialog clear (hapus catatan).
Perintah tab/layar (d2browser v1.78+): `tabs` (indeks+judul+URL semua tab,
pakai ini buat nyari tab OTP, jangan switch buta), `closetab <n>` (tutup tab n;
JANGAN tutup tab OTP/daftar yang lagi jalan), `forward`, `scroll [down|up|top|bottom|px]`,
`screenshot [quality]` (hasilnya disimpan script ke /data/work/d2browser-shot.jpg,
lihat pakai vision tool kalau teks tidak cukup, mis. CAPTCHA/layout).
Sesudah tap/input/enter yang mungkin memicu alert/confirm situs, cek `dialog`
atau baris DIALOG di `info`; alert otomatis OK saat Remote ON, confirm/prompt
menunggu jawaban dialog ok/cancel. Jangan biarkan dialog menggantung.
`info` membalas: indeks tab aktif, judul, URL tab aktif, dan daftar semua tab
`[indeks] judul`. Timeout bawaan 180 detik (HP bisa lambat bangun).

## ATURAN TAB — INI YANG PALING SERING BIKIN GAGAL
- `opennew <url>` = tab BARU. `open <url>` = tab aktif DITIMPA halaman baru.
- Sekali sebuah tab sudah sampai halaman OTP/verifikasi, tab itu TAB SUCI:
  - DILARANG `opennew` situs yang sama lagi. Tab baru = halaman login/daftar
    dari nol, BUKAN halaman OTP. OTP tidak akan nyambung ke tab baru itu.
  - DILARANG `open <url apa pun>` di tab OTP, isinya ketimpa dan state OTP hilang.
  - DILARANG `reload`/`back` di tab OTP kecuali halaman jelas error.
- Mau baca email buat ambil OTP: buka email di tab baru (`opennew <mail>`),
  baca kodenya, lalu BALIK ke tab OTP pakai `switch <indeks tab OTP>`.
  Baliknya pakai switch, BUKAN open/opennew alamat situsnya lagi.
- Sebelum pindah tab, CATAT indeks tab penting dari `info` (angka `aktif: n`).
  Indeks tab tidak berubah selama tidak ada tab ditutup/dibuka di tengah.
- Sesudah `switch`, WAJIB verifikasi dulu sebelum isi apa pun:
  1. `info` — indeks aktif dan URL harus tab tujuan.
  2. `text` — harus kelihatan halaman OTP (mis. "enter code" / "verification").
  3. `inputlist` — harus ada kolom kode/OTP.
  Kalau bukan halaman OTP, JANGAN isi kode, JANGAN opennew situsnya.
  Cari tab yang benar: dari daftar tab di `info`, `switch` ke kandidat satu
  per satu lalu `text` sampai ketemu halaman OTP-nya.

## Alur daftar/login + OTP email (Railway dll)
1. `opennew <situs>` SEKALI saja di awal. `info`, catat indeks tab ini = TAB_DAFTAR.
2. Kalau ada tombol "Login/Register with Google", tap itu DULUAN
   (`taplist` lalu `tap ...`). Jangan mulai dari form email kalau Google ada.
3. Kalau jalur email: `inputlist` -> `input <n> <email>` -> tap tombol kirim kode.
4. Tunggu, lalu `text` di TAB_DAFTAR yang sama sampai halaman OTP muncul.
   `info` lagi, pastikan indeks aktif masih TAB_DAFTAR. Catat URL-nya.
5. Ambil kode: `opennew <halaman email>` (tab baru KHUSUS email), `text`,
   baca OTP dari email terbaru. Jangan tutup tab daftar.
6. `switch <TAB_DAFTAR>`. Verifikasi `info` + `text` + `inputlist` = halaman OTP.
7. `input <n kolom OTP> <kode>` -> tap tombol verify / `enter`.
8. `text` buat bukti hasil (dashboard/sukses/gagal). Laporkan apa adanya.
Gagal di tengah: laporkan langkah persisnya dan isi `info` terakhir.
Jangan mengulang dari opennew situsnya tanpa bilang ke user, itu membuang
state OTP dan bikin kode baru/kode lama tidak berlaku.

## Alur baca halaman biasa
1. `opennew <url>` -> tunggu konfirmasi. 2. `text`. 3. Laporkan.
Alur klik: `taplist` dulu, lalu `tap <teks>` (baris akun Google/div
clickable dikenali sejak v1.74). Alur form: `inputlist`, `input`, `enter`.

## Aturan
- Alamat relay di /data/.hermes/d2browser-relay.txt itu rahasia seperti
  password: jangan dicetak ke chat/log/file publik, jangan di-commit.
- Jangan meminta/menerima/mengisi password user lewat remote; halaman
  login password: berhenti, user ketik sendiri di HP. Tombol "Login with
  Google" boleh di-tap; verifikasi HP tetap urusan user.
- Kode OTP dari email user boleh dibaca dan diisi untuk tugas daftar/login
  yang user minta. Jangan sebutkan kodenya di laporan akhir.
- CAPTCHA puzzle di-tap user sendiri.
- Jangan buka situs di luar yang diminta user.

## Diagnosis UI mati (2026-12-19)
Layanan latar bisa hidup + Remote ON sementara UI d2browser dimatikan HyperOS saat user pindah aplikasi. Tandanya balasan ERR "aplikasi sedang tidak terbuka" / heartbeat ui=0. Itu bukan relay mati dan bukan Remote OFF. Script d2browser.py sekarang menunggu + mengirim ulang sampai timeout; minta user membuka d2browser dan membiarkannya DI DEPAN selama perintah jalan, jangan pindah aplikasi dulu.
