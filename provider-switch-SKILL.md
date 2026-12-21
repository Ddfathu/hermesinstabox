---
name: provider-switch
description: "Pindah otak/provider Hermes InstaBox dari bot: /model gemini (default gemini-lb), /model lb (uni-lb), /resetprovider balik default. Cap konteks 128k selalu."
version: 1.0.0
platforms: [linux]
metadata:
  hermes:
    tags: [Provider, Model, LoadBalancer, gemini-lb, uni-lb]
---

# Pindah Provider (otak) Hermes InstaBox

Fitur ini buat user ganti otak langsung dari Telegram, tanpa nunggu Pepper
dan tanpa edit config manual. Kejadian 2026-12-21: config ketukar endpoint
9router tapi key-nya key gemini-lb, hasilnya 401 dan bot mati otak.

## Perintah user di bot

- `/model gemini` atau `/gemini` — otak gemini-lb (URL dari `.env`
  `GEMINI_LB_URL`, model `gemini-3.5-flash-lite`). Ini DEFAULT.
- `/model lb` atau `/lb` — otak uni-lb (URL dari `.env` `UNI_LB_URL`,
  model sama `gemini-3.5-flash-lite`; uni-lb bisa pool provider resmi lain
  kalau key-nya ditambah di admin uni-lb).
- `/model default` atau `/resetprovider` — reset balik ke gemini-lb.
- `/status` — cek model + konteks aktif. Denominator konteks wajib
  `128.000`, bukan 1.050.000.

Sesudah pindah provider, kirim `/new` biar sesi bersih pakai otak baru.

## Aturan buat Hermes (jangan dilanggar)

- JANGAN ganti otak ke 9router / pooling akun ChatGPT, dan jangan pasang
  endpoint itu ke config. Itu di luar batas.
- JANGAN tempel API key dari chat ke config, dan jangan minta user kirim
  key lewat chat. Key kedua LB sudah ada di `.env` sebagai
  `GEMINI_LB_CLIENT_KEY`; alias/provider nunjuk ke env itu lewat `key_env`.
- Kalau user bilang otak error/401: suruh `/resetprovider` lalu `/new`,
  jangan utak-atik `model.base_url` / `providers.*` manual.
- `context_length: 128000` wajib di `model:` dan tiap entry `providers:`.
  Tanpa cap, sesi membengkak tanpa compression sampai request raksasa
  kena 429 beruntun (kejadian 2026-12-21 pagi).
- Jangan klaim provider sudah pindah cuma dari config/health. Bukti =
  chat balas beneran sesudah switch + `/status` nunjukin model/konteks
  yang benar.

## Mekanisme persist

`run-hermes.sh` menjalankan `ensure-provider-aliases.py` tiap start,
sebelum gateway: default dipaksa gemini-lb, provider `gemini_lb` +
`uni_lb`, alias `gemini`/`lb`/`default`, quick command
`/gemini`/`/lb`/`/resetprovider`, entry 9router lama dibuang, dan
`BRAIN_API_KEY` disamakan ke `GEMINI_LB_CLIENT_KEY`. Jadi restart/cooldown
InstaBox tidak menghilangkan fitur ini. Kalau mau ganti default permanen,
edit script itu juga, bukan cuma config.yaml.

## Custom provider — menu bot langsung (bukan lewat Hermes)

User bisa tes provider OpenAI-compatible apa pun (Grok/xAI, Groq,
OpenRouter, DeepSeek, Cloudflare Workers AI, custom) lewat MENU BOT
plugin `provider-menu`, ditangani gateway langsung, BUKAN LLM. Hermes
tidak perlu (dan tidak boleh) menjalankan apa pun buat ini:

- `/addprovider` — wizard bertahap: tombol preset/custom, lalu bot tanya
  nama → base_url → model → api_key satu-satu. Pesan api_key dihapus bot
  sesudah diterima. Ketik `batal` buat membatalkan.
- `/providers` — list provider + tombol per provider: pakai (switch),
  edit URL/model/key, hapus; plus tombol tambah/preset/reset default.
- `/presets` — tombol preset universal: groq, openrouter, deepseek,
  cloudflare (bot tanya Account ID), xai (Grok), custom.
- Sesudah switch/reset dari menu, user kirim `/new`. Pilihan provider
  valid dipertahankan antar restart oleh ensure-provider-aliases.py.

Store `/data/.hermes/custom-providers.json` chmod 600, key tidak pernah
dicetak/di-echo. Kalau user tanya cara tambah provider, arahkan ke
`/addprovider`. Jangan minta user kirim api_key ke chat biasa di luar
wizard, dan jangan jalankan custom-provider.py atas nama user kecuali
dia eksplisit minta lewat terminal.

## Menu model, fallback, context length

- `/models` — model per provider (gemini/lb/custom): tambah/edit/hapus,
  pilih model aktif, pakai sekarang. Tiap provider bisa banyak model.
- `/addmodel` — wizard tambah model: pilih provider (tombol), ketik nama
  model, lalu pilih pakai sekarang / jadikan fallback / nanti.
- `/fallback` — fallback chain urutan model/provider: tambah (tombol
  provider lalu model), naik/turun, hapus, kosongkan. Disync ke
  `fallback_providers` bawaan Hermes; otak utama gagal, Hermes coba
  entri chain berurutan.
- `/contextlen` — ubah context length: preset 32k/64k/128k/256k atau
  custom angka. Persisten antar restart (store provider-models.json).
  Sesudah ubah, user kirim `/new` lalu `/status`; denominator harus
  sama dengan angka pilihan. Ingatkan: makin besar makin gemuk request
  (risiko 429), 128k yang aman terbukti. `/context` adalah command
  bawaan Hermes, jangan pakai nama itu.
- Semua menu ini ditangani gateway (plugin), bukan LLM. Arahkan user ke
  menu itu; jangan edit config manual atas nama user.
