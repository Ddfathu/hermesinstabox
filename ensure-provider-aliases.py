#!/usr/bin/env python3
"""Pastikan fitur pindah provider Hermes InstaBox selalu terpasang.

Dijalankan run-hermes.sh tiap start (sebelum gateway). Idempotent:
- Default otak: gemini-lb, model gemini-3.5-flash-lite, cap konteks 128k.
  Pilihan provider valid user (uni_lb / custom_<nama> dari menu bot)
  dipertahankan antar restart; route tak dikenal dipaksa balik gemini-lb.
- Provider terdaftar: gemini_lb (gemini-lb) + uni_lb (uni-lb). URL kedua
  LB dibaca dari .env (GEMINI_LB_URL / UNI_LB_URL); template ini cuma
  bawa placeholder example.com, isi URL LB punya lu sendiri di .env.
- Alias /model: gemini, lb, default (default = balik ke gemini-lb).
- Quick command bot: /gemini, /lb, /resetprovider. /addprovider /providers
  /presets /models /addmodel /fallback /contextlen adalah plugin provider-menu
  (menu bot langsung), bukan quick command — quick command lama dengan nama
  itu dibuang biar tidak shadow.
- Model per provider + fallback chain + context length pilihan user ada di
  provider-models.json; custom-provider.py sync (dijalankan di akhir script
  ini) yang menulisnya ke config, jadi pilihan user awet antar restart.
  Nilai 128k di script ini cuma default kalau store belum ada/sync gagal.
- Plugin provider-menu disync dari folder sumber (SRC_HOME) dan di-enable.
- Plugin conv-memory (memori percakapan persisten) disync + memory.provider
  diset ke conv-memory; menu bot /memori buat list/cari/hapus/batas MB.
- Menu Telegram: command provider-menu diprioritaskan di setMyCommands
  (platforms.telegram.extra.command_menu, cap 70) biar muncul di daftar
  menu bot, bukan cuma bisa diketik manual.
- Entry provider lama yang nunjuk 9router dibuang (sumber error 401 kemarin:
  endpoint 9router tapi key-nya key gemini-lb).
- BRAIN_API_KEY disamakan ke GEMINI_LB_CLIENT_KEY (key resmi kedua LB),
  nilai tidak pernah dicetak.

Jalankan dengan python venv Hermes (punya ruamel.yaml):
  /data/hermes-venv/bin/python ensure-provider-aliases.py
"""
import os
import pathlib
import stat
import sys

try:
    from ruamel.yaml import YAML
except ImportError:
    print("ruamel.yaml tidak ada, lewati ensure-provider-aliases", file=sys.stderr)
    sys.exit(0)

HERMES_HOME = pathlib.Path(os.environ.get(
    "HERMES_HOME",
    "/data/.hermes" if pathlib.Path("/data/.hermes").is_dir()
    else str(pathlib.Path.home() / ".hermes")))
# Folder sumber template di mesin: InstaBox /data/home, VPS ~/hermes-home.
SRC_HOME = pathlib.Path(os.environ.get(
    "PROVIDER_MENU_HOME",
    "/data/home" if pathlib.Path("/data/home/provider-menu").is_dir()
    else str(pathlib.Path.home() / "hermes-home")))
CFG_PATH = HERMES_HOME / "config.yaml"
ENV_PATH = HERMES_HOME / ".env"

def _env_url(name, placeholder):
    """URL LB dari environment / .env mesin; template cuma placeholder."""
    if os.environ.get(name):
        return os.environ[name].rstrip("/")
    try:
        for line in ENV_PATH.read_text().splitlines():
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"\'').rstrip("/")
    except Exception:
        pass
    return placeholder


GEMINI_LB_URL = _env_url("GEMINI_LB_URL", "https://gemini-lb.example.com/v1")
UNI_LB_URL = _env_url("UNI_LB_URL", "https://uni-lb.example.com/v1")
MODEL = "gemini-3.5-flash-lite"
KEY_ENV = "GEMINI_LB_CLIENT_KEY"
CONTEXT_LENGTH = 128000


def provider_entry(url):
    return {
        "base_url": url,
        "key_env": KEY_ENV,
        "default_model": MODEL,
        "api_mode": "openai_chat",
        "context_length": CONTEXT_LENGTH,
    }


def alias_entry(provider, url):
    return {
        "model": MODEL,
        "provider": provider,
        "base_url": url,
        "key_env": KEY_ENV,
    }


def main():
    if not CFG_PATH.exists():
        print(f"{CFG_PATH} tidak ada, lewati", file=sys.stderr)
        return
    yaml = YAML()
    yaml.preserve_quotes = True
    cfg = yaml.load(CFG_PATH.read_text()) or {}

    # Default: gemini-lb; pilihan valid user dipertahankan antar restart
    model = cfg.get("model")
    if not isinstance(model, dict):
        model = {}
        cfg["model"] = model
    import json as _json
    _store_path = HERMES_HOME / "custom-providers.json"
    _custom_names = set()
    if _store_path.exists():
        try:
            _custom_names = set(_json.loads(_store_path.read_text()).keys())
        except Exception:
            _custom_names = set()
    _chosen = str(model.get("provider") or "")
    _keep = _chosen in ("gemini_lb", "uni_lb") or (
        _chosen.startswith("custom_") and _chosen[7:] in _custom_names)
    if not _keep:
        model["default"] = MODEL
        model["provider"] = "gemini_lb"
        model["base_url"] = GEMINI_LB_URL
    model["api_mode"] = "openai_chat"
    model["context_length"] = CONTEXT_LENGTH

    # Provider terdaftar; buang entry 9router lama
    providers = cfg.get("providers")
    if not isinstance(providers, dict):
        providers = {}
        cfg["providers"] = providers
    for name in list(providers.keys()):
        entry = providers.get(name)
        blob = str(entry).lower() if entry is not None else ""
        if "9router" in blob or "gpt-5.6-terra" in blob:
            del providers[name]
    providers["gemini_lb"] = provider_entry(GEMINI_LB_URL)
    providers["uni_lb"] = provider_entry(UNI_LB_URL)

    # Alias /model gemini | lb | default
    aliases = cfg.get("model_aliases")
    if not isinstance(aliases, dict):
        aliases = {}
        cfg["model_aliases"] = aliases
    aliases["gemini"] = alias_entry("gemini_lb", GEMINI_LB_URL)
    aliases["lb"] = alias_entry("uni_lb", UNI_LB_URL)
    aliases["default"] = alias_entry("gemini_lb", GEMINI_LB_URL)

    # Quick command: /gemini, /lb, /resetprovider
    quick = cfg.get("quick_commands")
    if not isinstance(quick, dict):
        quick = {}
        cfg["quick_commands"] = quick
    quick["gemini"] = {
        "type": "alias",
        "target": "/model gemini",
        "description": "Pindah otak ke gemini-lb (default)",
    }
    quick["lb"] = {
        "type": "alias",
        "target": "/model lb",
        "description": "Pindah otak ke uni-lb",
    }
    # /providers /presets /addprovider = plugin provider-menu; quick command
    # lama nama itu akan shadow plugin, jadi dibuang.
    for _shadow in ("providers", "presets", "addprovider", "models",
                    "addmodel", "fallback", "contextlen", "memori"):
        quick.pop(_shadow, None)
    quick["resetprovider"] = {
        "type": "alias",
        "target": "/model gemini",
        "description": "Reset otak ke default gemini-lb",
    }

    # Menu Telegram (setMyCommands): cap bawaan 60 penuh builtin/skill,
    # command plugin provider-menu ada di urutan belakang dan tidak pernah
    # masuk menu. Prioritaskan command menu provider di depan dan naikkan
    # cap ke 70 supaya builtin penting tidak terbuang.
    platforms_cfg = cfg.get("platforms")
    if not isinstance(platforms_cfg, dict):
        platforms_cfg = {}
        cfg["platforms"] = platforms_cfg
    telegram_cfg = platforms_cfg.get("telegram")
    if not isinstance(telegram_cfg, dict):
        telegram_cfg = {}
        platforms_cfg["telegram"] = telegram_cfg
    extra_cfg = telegram_cfg.get("extra")
    if not isinstance(extra_cfg, dict):
        extra_cfg = {}
        telegram_cfg["extra"] = extra_cfg
    extra_cfg["command_menu"] = {
        "max_commands": 70,
        "priority_mode": "prepend",
        "priority": ["addprovider", "providers", "presets", "models",
                     "addmodel", "fallback", "contextlen", "memori",
                     "gemini", "lb", "resetprovider"],
    }

    # Plugin provider-menu: enable + sync file dari /data/home/provider-menu
    plugins_cfg = cfg.get("plugins")
    if not isinstance(plugins_cfg, dict):
        plugins_cfg = {}
        cfg["plugins"] = plugins_cfg
    enabled = plugins_cfg.get("enabled")
    if not isinstance(enabled, list):
        enabled = []
        plugins_cfg["enabled"] = enabled
    if "provider-menu" not in enabled:
        enabled.append("provider-menu")
    try:
        import shutil
        for _plugin, _files in (("provider-menu", ("__init__.py", "plugin.yaml")),
                                ("conv-memory", ("__init__.py", "plugin.yaml",
                                                 "store.py"))):
            _src = SRC_HOME / _plugin
            if _src.is_dir():
                _dst = HERMES_HOME / "plugins" / _plugin
                _dst.mkdir(parents=True, exist_ok=True)
                for _f in _files:
                    if (_src / _f).exists():
                        shutil.copyfile(_src / _f, _dst / _f)
    except Exception as e:
        print(f"plugin sync lewati: {e}", file=sys.stderr)

    # Memori percakapan persisten: memory.provider = conv-memory.
    # Built-in memory (MEMORY.md) tetap jalan; ini provider eksternalnya.
    memory_cfg = cfg.get("memory")
    if not isinstance(memory_cfg, dict):
        memory_cfg = {}
        cfg["memory"] = memory_cfg
    memory_cfg["provider"] = "conv-memory"
    memory_cfg.setdefault("memory_enabled", True)

    tmp = CFG_PATH.with_suffix(".yaml.tmp-ensure")
    with tmp.open("w") as fh:
        yaml.dump(cfg, fh)
    os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
    tmp.replace(CFG_PATH)

    # BRAIN_API_KEY = key client LB resmi (tanpa mencetak nilai)
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text().splitlines()
        values = {}
        for line in lines:
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip()
        client_key = values.get(KEY_ENV, "")
        if client_key and values.get("BRAIN_API_KEY") != client_key:
            out, done = [], False
            for line in lines:
                if line.startswith("BRAIN_API_KEY="):
                    out.append(f"BRAIN_API_KEY={client_key}")
                    done = True
                else:
                    out.append(line)
            if not done:
                out.append(f"BRAIN_API_KEY={client_key}")
            ENV_PATH.write_text("\n".join(out) + "\n")
            os.chmod(ENV_PATH, stat.S_IRUSR | stat.S_IWUSR)
    # Custom provider user (add/edit/remove via custom-provider.py) disync
    # ulang biar awet restart; default tetap gemini-lb di atas.
    try:
        import subprocess
        subprocess.run([sys.executable, str(SRC_HOME / "custom-provider.py"), "sync"],
                       check=False, timeout=30)
    except Exception as e:
        print(f"custom-provider sync lewati: {e}", file=sys.stderr)
    print("provider aliases OK: default=gemini_lb, alias gemini/lb/default")


if __name__ == "__main__":
    main()
