# hermesinstabox

Complete setup scripts to run **Hermes Agent** on an **InstaBox** machine
(Debian, `/data` persistent volume), including:

- **Hermes Agent** installer (Python 3.14 via `uv`)
- **Chromium browser** installer/verifier for Hermes browser tools
- **APK build toolchain** installer (JDK check, Kotlin, Gradle, Android SDK)
- **d2browser relay skill** so Hermes can drive the d2browser app on your
  own Android phone (relay address is a secret — placeholder only here)
- Supervisor script with health endpoint, and an APK smoke-build proof

No secrets, tokens, API keys, or relay addresses are included in this repo.
All credentials live only on your machine (`/data/.hermes/.env`, chmod 600).

## Requirements

- InstaBox machine (tested: 4 vCPU / 8 GB RAM / 20 GB disk, Debian 13,
  agent-browser template). Other Debian/Ubuntu boxes with a writable `/data`
  should work with minor path changes.
- Tools already on the box: `git`, `curl`, `unzip`, `python3`, `uv`,
  JDK 21 (`java`/`javac`). The agent-browser template already ships Chromium;
  `install-browser.sh` installs it via apt if missing.
- Free-plan behaviour to expect: idle auto-pause (~30 min), max run time
  starting ~120 min and growing up to ~480 min, then a short cooldown.
  Pause/cooldown does **not** erase disk data — Hermes, memory, browser and
  toolchain survive; only deleting/recreating the machine wipes them.

## Layout on the machine

| Path | What |
|---|---|
| `/data/hermes-agent` | Hermes Agent source (cloned by installer) |
| `/data/hermes-venv` | Python 3.14 venv with Hermes installed |
| `/data/.hermes` | `HERMES_HOME`: config, `.env`, skills, memory |
| `/data/toolchain` | Kotlin, Gradle, Android SDK |
| `/data/work` | Working directory for builds/tasks |
| `/data/home` | `HOME` used by the scripts |

## Install

Clone this repo onto the machine, then run the all-in-one setup:

```bash
git clone https://github.com/Ddfathu/hermesinstabox.git
cd hermesinstabox
bash setup-all.sh
```

`setup-all.sh` runs, in order:

1. `install-browser.sh` — finds Chromium (`chromium`, `chromium-browser`,
   `google-chrome`) or installs it with apt, symlinks it to
   `~/.local/bin/chromium`, writes `~/.browser-env.sh`
   (`CHROME_BIN`/`CHROMIUM_PATH`), and verifies headless mode against
   `https://example.com`.
2. `install-hermes.sh` — clones NousResearch `hermes-agent` to
   `/data/hermes-agent`, installs Python 3.14 with `uv`, creates
   `/data/hermes-venv`, installs `hermes-agent[all]`, links `hermes` into
   `~/.local/bin`, verifies browser presence, then runs the APK toolchain
   installer if it sits in the same folder.
3. `install-apk-tools.sh` — downloads into `/data/toolchain`:
   Kotlin compiler **2.0.21**, Gradle **8.7**, Android command-line tools,
   SDK **platform android-34**, **build-tools 34.0.0**, **platform-tools**.
   Symlinks `kotlinc`, `gradle`, `sdkmanager`, `adb`, `aapt2`, `d8`,
   `apksigner`, `zipalign` into `~/.local/bin` and writes
   `~/.android-env.sh` (`ANDROID_HOME`, `ANDROID_SDK_ROOT`,
   `GRADLE_USER_HOME=/data/.gradle`, PATH), sourced from `~/.bashrc`.
4. `install-d2browser-skill.sh` — copies the skill to
   `/data/.hermes/skills/productivity/d2browser-relay/SKILL.md` and
   `d2browser.py` to `/data/.hermes/d2browser.py` (chmod 600). If no relay
   file exists it creates a **placeholder**
   `/data/.hermes/d2browser-relay.txt` — see below.

Each installer is idempotent: re-running skips already-installed pieces
(Kotlin/Gradle/SDK downloads, existing venv, existing relay file).

## Configure (secrets stay on the machine)

### Brain / model + gateway tokens

```bash
cp .env.example /data/.hermes/.env
chmod 600 /data/.hermes/.env
# edit /data/.hermes/.env and fill in your own values
```

`.env.example` contains placeholders only: brain base URL / API key / model,
optional Gemini key, optional Telegram bot token + allowed user IDs.
Point Hermes' config at your provider/model and set the browser path, e.g.:

```yaml
browser:
  executable_path: /usr/bin/chromium
```

### d2browser relay (optional)

The relay address is effectively a password for your phone browser.
This repo ships only a placeholder. On the machine:

```bash
# edit the placeholder, replace base= with YOUR relay address
nano /data/.hermes/d2browser-relay.txt
chmod 600 /data/.hermes/d2browser-relay.txt
```

Never commit, paste, or share that file. `.gitignore` already excludes it,
along with `.env`, keystores, and token/secret files.

## Run

```bash
bash run-hermes.sh
```

`run-hermes.sh` sets `HOME=/data/home`, `HERMES_HOME=/data/.hermes`, the
Android toolchain PATH, and `CHROME_BIN`/`CHROMIUM_PATH`, starts a tiny
health endpoint on `:8080` (`GET /health` → `{"ok":true,...}` — useful for
an external pinger, since inbound requests count as InstaBox activity and
wake an idle-paused machine), then runs `hermes gateway run` in a
supervisor loop that restarts it 5 s after any exit.

## Usage

### Chat / gateway

With a Telegram bot token in `.env`, message your bot and Hermes answers
with full terminal, browser, and file tools on the machine. Keep the
allowlist limited to your own user ID — anyone who can message the bot can
run commands on the box.

### Browser

```bash
chromium --headless --no-sandbox --disable-gpu --dump-dom https://example.com
```

Hermes' browser tool uses the same Chromium via `browser.executable_path`.

### Build an APK

Toolchain check + end-to-end proof (kotlinc → d8 → aapt2 → zipalign →
apksigner, produces a signed smoke APK):

```bash
source ~/.android-env.sh
bash smoke-apk.sh
```

Manual recipe for your own app: `kotlinc -include-runtime` → `d8 --lib
android.jar` → `aapt2 link --min-sdk-version 26 --target-sdk-version 34`
→ add `classes.dex` to the APK → `zipalign` → `apksigner sign/verify`.
Gradle 8.7 is also available for normal Gradle projects.
See `TOOLS-INSTABOX.md` for the note Hermes itself reads.

### Drive d2browser on your phone

Requirements: d2browser app open on the phone, **Remote ON**, app kept in
the foreground while commands run. One command per call:

```bash
python3 /data/.hermes/d2browser.py "info"
python3 /data/.hermes/d2browser.py "opennew https://example.com"
python3 /data/.hermes/d2browser.py "text"
python3 /data/.hermes/d2browser.py "taplist"
python3 /data/.hermes/d2browser.py "tap <element text>"
python3 /data/.hermes/d2browser.py "inputlist"
python3 /data/.hermes/d2browser.py "input <n> <value>"
python3 /data/.hermes/d2browser.py "enter"
```

Other commands: `open <url>`, `tapidx <n>`, `tapxy <x> <y>`, `back`,
`reload`, `switch <n>`. Default timeout 180 s; if the phone UI was killed
by the OS while the background service stayed alive (`ui=0` / "app not
open" error), the script waits and resends until you bring d2browser to
the front. Full rules are in `d2browser-relay/SKILL.md` — notably: never
fill in the user's passwords through the relay, and never print the relay
address.

## Files

| File | Purpose |
|---|---|
| `setup-all.sh` | Run everything below in order |
| `install-hermes.sh` | Hermes Agent + Python 3.14 venv |
| `install-browser.sh` | Chromium install/verify + env |
| `install-apk-tools.sh` | Kotlin/Gradle/Android SDK toolchain |
| `install-d2browser-skill.sh` | d2browser skill + script + relay placeholder |
| `d2browser.py` | Relay client (reads secret relay file on machine) |
| `d2browser-relay/SKILL.md` | Hermes skill: commands, rules, diagnosis |
| `run-hermes.sh` | Supervisor + `:8080/health` endpoint |
| `smoke-apk.sh` | Signed-APK build proof |
| `TOOLS-INSTABOX.md` | Toolchain note for Hermes |
| `.env.example` | Placeholder env template (no real values) |

## Security notes

- No real keys/tokens/relay addresses in this repo — placeholders only.
- Keep `/data/.hermes/.env` and `/data/.hermes/d2browser-relay.txt`
  chmod 600 and off GitHub.
- A Hermes gateway with terminal tools is remote code execution for anyone
  allowed to talk to it. Allowlist only yourself.
