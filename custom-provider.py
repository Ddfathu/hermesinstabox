#!/usr/bin/env python3
"""Kelola custom provider (OpenAI-compatible) Hermes InstaBox.

Simpan di /data/.hermes/custom-providers.json (chmod 600, berisi API key,
tidak pernah dicetak). Sync ke config.yaml: providers.custom_<nama> +
model_aliases.<nama> (switch: /model <nama>), key ke .env sebagai
CUSTOM_<NAMA>_KEY (chmod 600). Default tetap gemini-lb; reset: /model gemini.

Pakai:
  custom-provider.py list
  custom-provider.py presets
  custom-provider.py add <nama> <base_url> <model> <api_key>
  custom-provider.py addpreset <groq|openrouter|deepseek|cloudflare|xai> <api_key> [model]
  custom-provider.py edit <nama> [--url URL] [--model MODEL] [--key KEY]
  custom-provider.py remove <nama>
  custom-provider.py sync

Model per provider + fallback chain (menu bot /models /addmodel /fallback /contextlen):
  custom-provider.py models [provider]
  custom-provider.py addmodel <provider> <model>
  custom-provider.py delmodel <provider> <model>
  custom-provider.py fallback [add <provider> <model>|del <nomor>|clear]
Provider bawaan: gemini (gemini-lb), lb (uni-lb). Tiap provider bisa
banyak model; satu model aktif per provider. Fallback chain disync ke
config `fallback_providers` bawaan Hermes (urutan = urutan coba).
"""
import json, os, pathlib, re, stat, sys

HOME = pathlib.Path(os.environ.get("HERMES_HOME", "/data/.hermes"))
STORE = HOME / "custom-providers.json"
MODELS_STORE = HOME / "provider-models.json"
CFG = HOME / "config.yaml"
ENV = HOME / ".env"
CTX = 128000
CTX_MIN, CTX_MAX = 4096, 2000000
RESERVED = {"gemini", "lb", "default", "custom", "gemini_lb", "uni_lb"}

PRESETS = {
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "openrouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
    "deepseek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "cloudflare": ("https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/v1",
                   "@cf/meta/llama-3.3-70b-instruct-fp8-fast"),
    "xai": ("https://api.x.ai/v1", "grok-4"),
    "custom": ("<base_url OpenAI-compatible, contoh https://api.contoh.com/v1>", "<nama-model>"),
}

def load():
    if STORE.exists():
        return json.loads(STORE.read_text())
    return {}

def save(data):
    STORE.write_text(json.dumps(data, indent=2))
    os.chmod(STORE, stat.S_IRUSR | stat.S_IWUSR)

def env_name(name):
    return "CUSTOM_" + re.sub(r"[^A-Z0-9]", "_", name.upper()) + "_KEY"

def check_name(name):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{1,30}", name) or name in RESERVED:
        sys.exit(f"nama tidak valid/cadangan: {name} (huruf kecil, angka, - _)")

# Provider bawaan: nama menu -> (id provider Hermes, base_url, key_env)
# URL LB dibaca dari environment / .env (GEMINI_LB_URL / UNI_LB_URL);
# template cuma placeholder example.com — isi URL LB punya lu di .env.
def _env_url(name, placeholder):
    if os.environ.get(name):
        return os.environ[name].rstrip("/")
    try:
        for line in ENV.read_text().splitlines():
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"\'').rstrip("/")
    except Exception:
        pass
    return placeholder


BUILTINS = {
    "gemini": ("gemini_lb", _env_url("GEMINI_LB_URL", "https://gemini-lb.example.com/v1"), "GEMINI_LB_CLIENT_KEY"),
    "lb": ("uni_lb", _env_url("UNI_LB_URL", "https://uni-lb.example.com/v1"), "GEMINI_LB_CLIENT_KEY"),
}
BUILTIN_MODEL = "gemini-3.5-flash-lite"

def provider_route(name, data=None):
    """(provider_id, base_url, key_env) buat nama menu, atau None."""
    if name in BUILTINS:
        return BUILTINS[name]
    data = load() if data is None else data
    if name in data:
        return (f"custom_{name}", data[name]["base_url"], env_name(name))
    return None

def all_provider_names(data=None):
    data = load() if data is None else data
    return list(BUILTINS) + sorted(data)

def _empty_state():
    return {"models": {}, "active": {}, "fallback": [], "aliases": [],
            "context_length": CTX}

def load_state(data=None):
    """State model/fallback, dinormalisasi terhadap provider yang ada."""
    data = load() if data is None else data
    state = _empty_state()
    if MODELS_STORE.exists():
        try:
            raw = json.loads(MODELS_STORE.read_text())
            if isinstance(raw, dict):
                for k in state:
                    if isinstance(raw.get(k), type(state[k])):
                        state[k] = raw[k]
        except Exception:
            pass
    names = all_provider_names(data)
    for name in names:
        models = [m for m in state["models"].get(name, [])
                  if isinstance(m, str) and m.strip()]
        seed = BUILTIN_MODEL if name in BUILTINS else data[name]["model"]
        if seed and seed not in models:
            models.insert(0, seed)
        state["models"][name] = models
        if state["active"].get(name) not in models:
            state["active"][name] = seed if seed in models else (models[0] if models else seed)
    for name in list(state["models"]):
        if name not in names:
            del state["models"][name]
            state["active"].pop(name, None)
    try:
        ctx = int(state.get("context_length") or CTX)
    except (TypeError, ValueError):
        ctx = CTX
    state["context_length"] = ctx if CTX_MIN <= ctx <= CTX_MAX else CTX
    chain, seen = [], set()
    for entry in state["fallback"]:
        if not isinstance(entry, dict):
            continue
        prov, model = entry.get("provider"), entry.get("model")
        if prov in names and model in state["models"].get(prov, []) \
           and (prov, model) not in seen:
            seen.add((prov, model))
            chain.append({"provider": prov, "model": model})
    state["fallback"] = chain
    return state

def save_state(state):
    MODELS_STORE.write_text(json.dumps(state, indent=2))
    os.chmod(MODELS_STORE, stat.S_IRUSR | stat.S_IWUSR)

def _commit(data, state):
    # model aktif custom provider = field "model" lama (kompat menu lama)
    for name, p in data.items():
        if state["active"].get(name):
            p["model"] = state["active"][name]
    save(data); save_state(state); sync()

def add_model(provider, model):
    model = model.strip()
    if not model:
        raise ValueError("nama model kosong")
    data = load(); state = load_state(data)
    if provider not in state["models"]:
        raise ValueError(f"provider {provider} tidak ada")
    if model not in state["models"][provider]:
        state["models"][provider].append(model)
    _commit(data, state)
    return state

def edit_model(provider, old, new):
    new = new.strip()
    if not new:
        raise ValueError("nama model kosong")
    data = load(); state = load_state(data)
    models = state["models"].get(provider, [])
    if old not in models:
        raise ValueError(f"model {old} tidak ada di {provider}")
    if new != old and new in models:
        raise ValueError(f"model {new} sudah ada di {provider}")
    state["models"][provider] = [new if m == old else m for m in models]
    if state["active"].get(provider) == old:
        state["active"][provider] = new
    for entry in state["fallback"]:
        if entry["provider"] == provider and entry["model"] == old:
            entry["model"] = new
    _commit(data, state)
    return state

def remove_model(provider, model):
    data = load(); state = load_state(data)
    models = state["models"].get(provider, [])
    if model not in models:
        raise ValueError(f"model {model} tidak ada di {provider}")
    if len(models) <= 1:
        raise ValueError("model terakhir provider tidak bisa dihapus")
    state["models"][provider] = [m for m in models if m != model]
    if state["active"].get(provider) == model:
        state["active"][provider] = state["models"][provider][0]
    state["fallback"] = [e for e in state["fallback"]
                          if not (e["provider"] == provider and e["model"] == model)]
    _commit(data, state)
    return state

def set_active_model(provider, model):
    data = load(); state = load_state(data)
    if model not in state["models"].get(provider, []):
        raise ValueError(f"model {model} tidak ada di {provider}")
    state["active"][provider] = model
    _commit(data, state)
    return state

def fallback_add(provider, model):
    data = load(); state = load_state(data)
    if model not in state["models"].get(provider, []):
        raise ValueError(f"model {model} tidak ada di {provider}")
    entry = {"provider": provider, "model": model}
    if entry not in state["fallback"]:
        state["fallback"].append(entry)
    _commit(data, state)
    return state

def fallback_remove(index):
    data = load(); state = load_state(data)
    if not 0 <= index < len(state["fallback"]):
        raise ValueError("nomor fallback tidak ada")
    del state["fallback"][index]
    _commit(data, state)
    return state

def fallback_move(index, delta):
    data = load(); state = load_state(data)
    j = index + delta
    if not (0 <= index < len(state["fallback"]) and 0 <= j < len(state["fallback"])):
        raise ValueError("tidak bisa digeser ke situ")
    state["fallback"][index], state["fallback"][j] = \
        state["fallback"][j], state["fallback"][index]
    _commit(data, state)
    return state

def fallback_clear():
    data = load(); state = load_state(data)
    state["fallback"] = []
    _commit(data, state)
    return state

def set_context_length(value):
    try:
        value = int(str(value).strip().lower().replace("k", "000")
                    if str(value).strip().lower().endswith("k") else value)
    except (TypeError, ValueError):
        raise ValueError("context length harus angka, contoh 64000 atau 64k")
    if not CTX_MIN <= value <= CTX_MAX:
        raise ValueError(f"context length harus {CTX_MIN}-{CTX_MAX}")
    data = load(); state = load_state(data)
    state["context_length"] = value
    _commit(data, state)
    return value

def model_alias(provider, model):
    slug = re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")[:40]
    return f"{provider}-{slug}"

def sync():
    from ruamel.yaml import YAML
    data = load()
    yaml = YAML(); yaml.preserve_quotes = True
    cfg = yaml.load(CFG.read_text()) or {}
    providers = cfg.setdefault("providers", {})
    aliases = cfg.setdefault("model_aliases", {})
    # buang custom lama yang sudah tidak ada di store
    for k in list(providers):
        if k.startswith("custom_") and k[7:] not in data:
            del providers[k]
    for k in list(aliases):
        if k not in RESERVED and k not in data and isinstance(aliases[k], dict) \
           and str(aliases[k].get("provider", "")).startswith("custom_"):
            del aliases[k]
    env_lines = ENV.read_text().splitlines() if ENV.exists() else []
    env = {}
    for line in env_lines:
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1); env[k.strip()] = v.strip()
    state = load_state(data)
    ctx = state["context_length"]
    # alias model lama dibuang, ditulis ulang di bawah
    for k in state.get("aliases", []):
        aliases.pop(k, None)
    state["aliases"] = []
    for name in all_provider_names(data):
        pid, url, key = provider_route(name, data)
        active = state["active"][name]
        providers[pid] = {
            "base_url": url, "key_env": key,
            "default_model": active, "api_mode": "openai_chat",
            "context_length": ctx}
        if name not in BUILTINS:
            aliases[name] = {"model": active, "provider": pid,
                             "base_url": url, "key_env": key, "context_length": ctx}
            env[key] = data[name]["api_key"]
        for m in state["models"][name]:
            a = model_alias(name, m)
            aliases[a] = {"model": m, "provider": pid, "base_url": url, "key_env": key,
                          "context_length": ctx}
            state["aliases"].append(a)
    # alias bawaan ikut model aktif pilihan user
    for alias, name in (("gemini", "gemini"), ("lb", "lb"), ("default", "gemini")):
        pid, url, key = provider_route(name, data)
        aliases[alias] = {"model": state["active"][name], "provider": pid,
                          "base_url": url, "key_env": key, "context_length": ctx}
    # fallback chain bawaan Hermes, urutan = urutan coba
    cfg["fallback_providers"] = [
        {"provider": provider_route(e["provider"], data)[0],
         "model": e["model"],
         "base_url": provider_route(e["provider"], data)[1],
         "key_env": provider_route(e["provider"], data)[2],
         "context_length": ctx}
        for e in state["fallback"]]
    cfg.pop("fallback_model", None)
    # otak aktif: kalau modelnya sudah tidak terdaftar, pakai model aktif
    section = cfg.get("model")
    if isinstance(section, dict):
        section["context_length"] = ctx
        for name in all_provider_names(data):
            pid, url, _ = provider_route(name, data)
            if section.get("provider") == pid:
                if section.get("default") not in state["models"][name]:
                    section["default"] = state["active"][name]
                section["base_url"] = url
                break
    save_state(state)
    tmp = CFG.with_suffix(".yaml.tmp-custom")
    with tmp.open("w") as fh: yaml.dump(cfg, fh)
    os.chmod(tmp, 0o600); tmp.replace(CFG)
    out, seen = [], set()
    for line in env_lines:
        k = line.split("=", 1)[0].strip() if "=" in line else ""
        if k in env and k not in seen:
            out.append(f"{k}={env[k]}"); seen.add(k)
        elif k.startswith("CUSTOM_") and k.endswith("_KEY") and k not in env:
            continue
        else:
            out.append(line)
    for k, v in env.items():
        if k not in seen and k.startswith("CUSTOM_"):
            out.append(f"{k}={v}")
    ENV.write_text("\n".join(out) + "\n"); os.chmod(ENV, 0o600)

def main(argv):
    if not argv or argv[0] == "list":
        data = load()
        if not data:
            print("Belum ada custom provider. Preset: " + ", ".join(PRESETS))
            print("Tambah: bilang ke Hermes 'addprovider <nama> <base_url> <model> <api_key>'")
            return
        for n, p in sorted(data.items()):
            print(f"- {n}: {p['base_url']} model={p['model']} key=tersimpan (switch: /model {n})")
        print("Default/reset: /model gemini")
        return
    cmd = argv[0]
    if cmd == "presets":
        for n, (u, m) in PRESETS.items():
            print(f"- {n}: {u} model={m}")
        print("Pakai: addpreset <preset> <api_key> [model]  (cloudflare: ganti {ACCOUNT_ID} di URL dulu via add)")
        return
    if cmd in ("models", "addmodel", "delmodel", "fallback"):
        try:
            if cmd == "models":
                state = load_state()
                names = [argv[1]] if len(argv) > 1 else all_provider_names()
                for n in names:
                    print(f"{n} (aktif: {state['active'].get(n)}):")
                    for m in state["models"].get(n, []):
                        print(f"  {'*' if m == state['active'].get(n) else '-'} {m}")
            elif cmd == "addmodel":
                add_model(argv[1], argv[2]); print(f"OK model {argv[2]} ditambah ke {argv[1]}")
            elif cmd == "delmodel":
                remove_model(argv[1], argv[2]); print(f"OK model {argv[2]} dihapus dari {argv[1]}")
            elif len(argv) == 1:
                state = load_state()
                if not state["fallback"]:
                    print("Fallback chain kosong.")
                for i, e in enumerate(state["fallback"], 1):
                    print(f"{i}. {e['provider']} / {e['model']}")
            elif argv[1] == "add":
                fallback_add(argv[2], argv[3]); print("OK fallback ditambah")
            elif argv[1] == "del":
                fallback_remove(int(argv[2]) - 1); print("OK fallback dihapus")
            elif argv[1] == "clear":
                fallback_clear(); print("OK fallback dikosongkan")
            else:
                sys.exit(__doc__)
        except (ValueError, IndexError) as e:
            sys.exit(str(e))
        return
    data = load()
    if cmd == "add":
        _, name, url, model, key = argv[:5]
        check_name(name)
        if not url.startswith("http"): sys.exit("base_url harus http(s)://")
        data[name] = {"base_url": url.rstrip("/"), "model": model, "api_key": key}
    elif cmd == "addpreset":
        preset, key = argv[1], argv[2]
        if preset not in PRESETS or preset == "custom": sys.exit("preset tidak dikenal")
        url, model = PRESETS[preset]
        if len(argv) > 3: model = argv[3]
        check_name(preset)
        data[preset] = {"base_url": url, "model": model, "api_key": key}
        name = preset
    elif cmd == "edit":
        name = argv[1]; check_name(name)
        if name not in data: sys.exit(f"provider {name} tidak ada")
        it = iter(argv[2:])
        for a in it:
            if a == "--url": data[name]["base_url"] = next(it).rstrip("/")
            elif a == "--model": data[name]["model"] = next(it)
            elif a == "--key": data[name]["api_key"] = next(it)
            else: sys.exit(f"opsi tidak dikenal: {a}")
    elif cmd == "remove":
        name = argv[1]
        if name not in data: sys.exit(f"provider {name} tidak ada")
        del data[name]
    elif cmd == "sync":
        sync(); print("sync OK"); return
    else:
        sys.exit(__doc__)
    save(data); sync()
    print(f"OK {cmd} {name}. Switch: /model {name} lalu /new. Reset default: /model gemini")

if __name__ == "__main__":
    main(sys.argv[1:])
