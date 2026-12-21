# hermesinstabox

Script setup lengkap buat jalanin **Hermes Agent** di mesin **InstaBox**
(Debian, volume persisten `/data`), isinya:

- Installer **Hermes Agent** (Python 3.14 lewat `uv`)
- Installer/pemeriksa **browser Chromium** buat tool browser Hermes
- Installer **toolchain build APK** (cek JDK, Kotlin, Gradle, Android SDK)
- **Skill relay d2browser** biar Hermes bisa ngendaliin aplikasi d2browser
  di HP Android lu sendiri (alamat relay itu rahasia — di sini cuma contoh)
- Script supervisor dengan endpoint health, plus bukti build APK smoke test

Repo ini nggak berisi secret, token, API key, atau alamat relay apa pun.
Semua kredensial cuma tinggal di mesin lu (`/data/.hermes/.env`, chmod 600).

## Syaratnya

- Mesin InstaBox (sudah dites: 4 vCPU / RAM 8 GB / disk 20 GB, Debian 13,
  template agent-browser). Mesin Debian/Ubuntu lain yang `/data`-nya bisa
  ditulis harusnya juga jalan, paling ubah path dikit.
- Tool yang sudah ada di mesin: `git`, `curl`, `unzip`, `python3`, `uv`,
  JDK 21 (`java`/`javac`). Template agent-browser sudah bawa Chromium;
  kalau belum ada, `install-browser.sh` yang install lewat apt.
- Perilaku plan Free yang perlu lu tahu: idle sekitar 30 menit bakal
  auto-pause, waktu jalan maksimal mulai sekitar 120 menit dan tumbuh
  sampai sekitar 480 menit, habis itu cooldown sebentar.
  Pause/cooldown **nggak** menghapus data disk — Hermes, ingatannya,
  browser, dan toolchain tetap aman; yang menghapus cuma kalau mesinnya
  dihapus/dibikin ulang.

## Isi folder di mesin

| Path | Isinya |
|---|---|
| `/data/hermes-agent` | Source Hermes Agent (di-clone installer) |
| `/data/hermes-venv` | Venv Python 3.14 tempat Hermes terinstall |
| `/data/.hermes` | `HERMES_HOME`: config, `.env`, skill, ingatan |
| `/data/toolchain` | Kotlin, Gradle, Android SDK |
| `/data/work` | Folder kerja buat build/tugas |
| `/data/home` | `HOME` yang dipakai script |

## Cara install

Clone repo ini ke mesin, terus jalanin setup all-in-one-nya:

```bash
git clone https://github.com/Ddfathu/hermesinstabox.git
cd hermesinstabox
bash setup-all.sh
```

`setup-all.sh` jalanin ini berurutan:

1. `install-browser.sh` — nyari Chromium (`chromium`, `chromium-browser`,
   `google-chrome`) atau install pakai apt, bikin symlink ke
   `~/.local/bin/chromium`, nulis `~/.browser-env.sh`
   (`CHROME_BIN`/`CHROMIUM_PATH`), dan ngetes mode headless ke
   `https://example.com`.
2. `install-hermes.sh` — clone `hermes-agent` dari NousResearch ke
   `/data/hermes-agent`, install Python 3.14 pakai `uv`, bikin
   `/data/hermes-venv`, install `hermes-agent[all]`, link `hermes` ke
   `~/.local/bin`, ngecek browser ada, terus jalanin installer toolchain
   APK kalau file-nya ada di folder yang sama.
3. `install-apk-tools.sh` — download ke `/data/toolchain`:
   compiler Kotlin **2.0.21**, Gradle **8.7**, Android command-line tools,
   SDK **platform android-34**, **build-tools 34.0.0**, **platform-tools**.
   Bikin symlink `kotlinc`, `gradle`, `sdkmanager`, `adb`, `aapt2`, `d8`,
   `apksigner`, `zipalign` ke `~/.local/bin` dan nulis
   `~/.android-env.sh` (`ANDROID_HOME`, `ANDROID_SDK_ROOT`,
   `GRADLE_USER_HOME=/data/.gradle`, PATH), yang di-source dari `~/.bashrc`.
4. `install-d2browser-skill.sh` — nyalin skill ke
   `/data/.hermes/skills/productivity/d2browser-relay/SKILL.md` dan
   `d2browser.py` ke `/data/.hermes/d2browser.py` (chmod 600). Kalau file
   relay belum ada, dia bikin **placeholder**
   `/data/.hermes/d2browser-relay.txt` — lihat penjelasan di bawah.

Semua installer aman dijalanin ulang: yang sudah terinstall bakal dilewati
(download Kotlin/Gradle/SDK, venv yang sudah ada, file relay yang sudah ada).

## Konfigurasi (secret tetap di mesin)

### Otak/model + token gateway

```bash
cp .env.example /data/.hermes/.env
chmod 600 /data/.hermes/.env
# edit /data/.hermes/.env dan isi pakai nilai punya lu sendiri
```

`.env.example` isinya cuma placeholder: base URL otak / API key / model,
key Gemini opsional, token bot Telegram opsional + ID user yang diizinkan.
Arahkan config Hermes ke provider/model lu dan set path browser-nya, contoh:

```yaml
model:
  context_length: 128000
browser:
  executable_path: /usr/bin/chromium
```

`context_length: 128000` itu wajib: tanpa cap ini sesi Hermes
membengkak tanpa pernah di-compress, sampai request-nya raksasa dan
kena 429 beruntun dari provider. `run-hermes.sh` memasangnya otomatis
tiap start.

### Pindah provider dari bot

`ensure-provider-aliases.py` (dijalankan `run-hermes.sh` tiap start)
memasang fitur ganti otak langsung dari Telegram:

- `/model gemini` atau `/gemini` — gemini-lb (default)
- `/model lb` atau `/lb` — uni-lb (URL dari `.env` `UNI_LB_URL`)
- `/model default` atau `/resetprovider` — reset balik ke gemini-lb

URL kedua LB dibaca dari `/data/.hermes/.env` (`GEMINI_LB_URL` dan
`UNI_LB_URL`) — template repo ini cuma bawa placeholder `example.com`,
jadi isi URL load-balancer punya lu sendiri di `.env` sebelum jalanin.
Sesudah pindah kirim `/new`. Script-nya idempotent: default dipaksa
gemini-lb model `gemini-3.5-flash-lite` cap 128k, provider `gemini_lb` +
`uni_lb` terdaftar, alias + quick command dipasang ulang, entry provider
lama yang salah endpoint dibuang. Key kedua LB dibaca dari `.env`
(`GEMINI_LB_CLIENT_KEY`, lewat `key_env`) — jangan tempel key dari chat.
Dokumentasi buat Hermes-nya ada di `provider-switch-SKILL.md` (pasang ke
`~/.hermes/skills/productivity/provider-switch/SKILL.md`).

### Relay d2browser (opsional)

Alamat relay itu ibarat password buat browser HP lu.
Repo ini cuma bawa placeholder. Di mesin:

```bash
# edit placeholder-nya, ganti base= pakai alamat relay PUNYA LU
nano /data/.hermes/d2browser-relay.txt
chmod 600 /data/.hermes/d2browser-relay.txt
```

Jangan pernah commit, paste, atau share file itu. `.gitignore` sudah
mengecualikannya, bareng `.env`, keystore, dan file token/secret.

## Cara jalanin

```bash
bash run-hermes.sh
```

`run-hermes.sh` set `HOME=/data/home`, `HERMES_HOME=/data/.hermes`, PATH
toolchain Android, dan `CHROME_BIN`/`CHROMIUM_PATH`, nyalain endpoint
health kecil di `:8080` (`GET /health` → `{"ok":true,...}` — berguna buat
pinger eksternal, karena request masuk dihitung aktivitas InstaBox dan
bangunin mesin yang lagi pause idle), terus jalanin `hermes gateway run`
dalam loop supervisor yang restart sendiri 5 detik sesudah mati.

## Cara pakai

### Chat / gateway

Kalau token bot Telegram sudah di `.env`, chat bot lu dan Hermes bakal
jawab dengan tool terminal, browser, dan file penuh di mesin itu. Allowlist
batasi cuma ID lu sendiri — siapa pun yang bisa chat bot-nya bisa jalanin
perintah di mesin.

### Browser

```bash
chromium --headless --no-sandbox --disable-gpu --dump-dom https://example.com
```

Tool browser Hermes pakai Chromium yang sama lewat `browser.executable_path`.

### Build APK

Cek toolchain + bukti end-to-end (kotlinc → d8 → aapt2 → zipalign →
apksigner, menghasilkan APK smoke yang sudah ditandatangani):

```bash
source ~/.android-env.sh
bash smoke-apk.sh
```

Resep manual buat aplikasi lu sendiri: `kotlinc -include-runtime` → `d8 --lib
android.jar` → `aapt2 link --min-sdk-version 26 --target-sdk-version 34`
→ masukkan `classes.dex` ke APK → `zipalign` → `apksigner sign/verify`.
Gradle 8.7 juga tersedia buat project Gradle biasa.
Lihat `TOOLS-INSTABOX.md` buat catatan yang dibaca Hermes sendiri.

### Ngendaliin d2browser di HP

Syaratnya: aplikasi d2browser kebuka di HP, **Remote ON**, aplikasi tetap
di depan selama perintah jalan. Satu perintah per panggilan:

```bash
python3 /data/.hermes/d2browser.py "info"
python3 /data/.hermes/d2browser.py "opennew https://example.com"
python3 /data/.hermes/d2browser.py "text"
python3 /data/.hermes/d2browser.py "taplist"
python3 /data/.hermes/d2browser.py "tap <teks elemen>"
python3 /data/.hermes/d2browser.py "inputlist"
python3 /data/.hermes/d2browser.py "input <n> <nilai>"
python3 /data/.hermes/d2browser.py "enter"
```

Perintah lain: `open <url>`, `tapidx <n>`, `tapxy <x> <y>`, `back`,
`reload`, `switch <n>`. Timeout default 180 detik; kalau UI HP dibunuh OS
sementara service latar tetap hidup (error `ui=0` / "aplikasi tidak
terbuka"), script-nya nunggu dan kirim ulang sampai lu bawa d2browser ke
depan. Aturan lengkapnya ada di `d2browser-relay/SKILL.md` — yang penting:
jangan pernah isi password user lewat relay, dan jangan pernah cetak
alamat relay-nya.

## File-file-nya

| File | Gunanya |
|---|---|
| `setup-all.sh` | Jalanin semua di bawah berurutan |
| `install-hermes.sh` | Hermes Agent + venv Python 3.14 |
| `install-browser.sh` | Install/verifikasi Chromium + env |
| `install-apk-tools.sh` | Toolchain Kotlin/Gradle/Android SDK |
| `install-d2browser-skill.sh` | Skill d2browser + script + placeholder relay |
| `d2browser.py` | Client relay (baca file relay rahasia di mesin) |
| `d2browser-relay/SKILL.md` | Skill Hermes: perintah, aturan, diagnosis |
| `run-hermes.sh` | Supervisor + endpoint `:8080/health` |
| `ensure-provider-aliases.py` | Fitur pindah provider + cap konteks 128k tiap start |
| `custom-provider.py` | Store/sync custom provider (dipakai plugin menu) |
| `provider-menu/` | Plugin menu bot: `/addprovider`, `/providers`, `/presets`, `/models`, `/addmodel`, `/fallback`, `/contextlen`, `/memori` |
| `conv-memory/` | Plugin memori percakapan persisten: ringkasan sesi otomatis tersimpan file, recall kata kunci di sesi baru, batas MB + list/hapus dari menu `/memori` |
| `provider-switch-SKILL.md` | Skill pindah provider buat Hermes |
| `smoke-apk.sh` | Bukti build APK bertanda tangan |
| `TOOLS-INSTABOX.md` | Catatan toolchain buat Hermes |
| `.env.example` | Template env placeholder (nggak ada nilai asli) |

## Catatan keamanan

- Nggak ada key/token/alamat relay asli di repo ini — cuma placeholder.
- Jaga `/data/.hermes/.env` dan `/data/.hermes/d2browser-relay.txt`
  tetap chmod 600 dan jangan masuk GitHub.
- Gateway Hermes dengan tool terminal itu sama saja remote code execution
  buat siapa pun yang diizinkan ngobrol dengannya. Allowlist cuma diri lu.
