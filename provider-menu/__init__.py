"""provider-menu — menu bot langsung buat custom provider Hermes.

Command ditangani gateway (plugin slash command), BUKAN LLM:
- /addprovider : wizard bertahap (tombol preset/custom, lalu ketik
  nama -> base_url -> model -> api_key satu-satu)
- /providers   : list provider + tombol switch/edit/hapus/tambah/preset/reset
- /presets     : tombol preset universal (Groq/OpenRouter/DeepSeek/
  Cloudflare/xAI/Custom) -> wizard preset
- /models      : menu model per provider (tambah/edit/hapus/pilih aktif)
- /addmodel    : wizard tambah model ke provider pilihan
- /fallback    : atur fallback chain urutan model/provider (tombol
  tambah/naik/turun/hapus/kosongkan), disync ke fallback_providers Hermes
- /contextlen  : ubah context length (preset 32k/64k/128k/256k/custom),
  persisten antar restart; sesudah ubah kirim /new
- /memori      : memori percakapan persisten (list/cari/hapus entri,
  atur batas ukuran file MB); ringkasan sesi otomatis tersimpan dan
  di-recall kata kunci di sesi baru oleh plugin conv-memory

Mekanisme: tombol lewat ctx.ask_choice (clarify card Telegram), input teks
bebas lewat clarify open-ended (pesan berikutnya = jawaban, di-intercept
gateway sebelum sampai LLM). Pesan api_key dihapus bot lewat hook
pre_gateway_dispatch begitu diterima (best-effort). Key disimpan
custom-provider.py di store chmod 600, tidak pernah dicetak/di-echo.

Ketik "batal" di langkah mana pun buat membatalkan wizard.
"""
from __future__ import annotations

import asyncio
import importlib.util
import logging
import os
import pathlib
import re
import time
import uuid

logger = logging.getLogger(__name__)

CTX_LEN = 128000  # default; nilai aktif dari store (menu /contextlen)
ASK_TIMEOUT = 300
CANCEL_WORDS = {"batal", "cancel", "/batal"}

# (platform, chat_id, user_id) -> expiry; pesan berikutnya dari user itu
# di chat itu adalah api_key dan harus dihapus bot.
_armed_secret: dict[tuple, float] = {}


def _cp():
    """Modul custom-provider.py (store/sync/preset), dimuat segar tiap pakai."""
    path = pathlib.Path(os.environ.get("CUSTOM_PROVIDER_PY", "/data/home/custom-provider.py"))
    spec = importlib.util.spec_from_file_location("custom_provider_menu", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _home() -> pathlib.Path:
    return pathlib.Path(os.environ.get("HERMES_HOME", "/data/.hermes"))


def _mem_store():
    """Modul store conv-memory (plugin memory provider), dimuat segar."""
    candidates = [
        _home() / "plugins" / "conv-memory" / "store.py",
        pathlib.Path(os.environ.get("CONV_MEMORY_STORE", "")),
        pathlib.Path("/data/home/conv-memory/store.py"),
        pathlib.Path.home() / "hermes-home" / "conv-memory" / "store.py",
    ]
    for path in candidates:
        if str(path) and path.exists():
            spec = importlib.util.spec_from_file_location("conv_memory_menu", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("conv-memory store.py tidak ketemu")


# ---------------------------------------------------------------- wizard IO

def _ask_text(ctx, source, session_key, question, secret=False):
    """Tanya teks bebas: pesan berikutnya user = jawaban. None = batal/timeout."""
    from approval import clarify_gateway
    from approval.context import prompt_authority

    clarify_id = uuid.uuid4().hex[:10]
    clarify_gateway.register(
        clarify_id, session_key, question, None,
        authority=prompt_authority(
            getattr(source, "user_id", "") or "",
            getattr(source, "user_name", "") or "",
            getattr(source, "chat_type", "") or ""))
    arm_key = None
    if secret:
        arm_key = (str(getattr(getattr(source, "platform", None), "value", "") or ""),
                   str(getattr(source, "chat_id", "") or ""),
                   str(getattr(source, "user_id", "") or ""))
        _armed_secret[arm_key] = time.time() + ASK_TIMEOUT
    try:
        ctx.post_message(question + "\n\nKetik jawabannya, atau ketik: batal")
        resp = clarify_gateway.wait_for_response(clarify_id, ASK_TIMEOUT)
    finally:
        if arm_key:
            _armed_secret.pop(arm_key, None)
    if resp is None or resp in (clarify_gateway.SKIPPED, clarify_gateway.CANCELLED):
        return None
    resp = resp.strip()
    if not resp or resp.lower() in CANCEL_WORDS:
        return None
    return resp


def _ask_choice(ctx, question, choices):
    """Tombol pilihan; choices = [(value, label)]. None = batal/timeout."""
    return ctx.ask_choice(question, [{"value": v, "label": label} for v, label in choices])


async def _pre_gateway_dispatch(event=None, gateway=None, **_kw):
    """Hapus pesan api_key wizard begitu masuk (sebelum sampai LLM)."""
    try:
        source = getattr(event, "source", None)
        if source is None or gateway is None:
            return None
        key = (str(getattr(getattr(source, "platform", None), "value", "") or ""),
               str(getattr(source, "chat_id", "") or ""),
               str(getattr(source, "user_id", "") or ""))
        expiry = _armed_secret.get(key)
        if not expiry or expiry < time.time():
            return None
        text = (getattr(event, "text", "") or "").strip()
        if not text or text.startswith("/"):
            return None
        _armed_secret.pop(key, None)
        adapter = gateway._delivery_adapter_for(source)
        message_id = getattr(event, "message_id", None)
        if adapter is not None and message_id:
            async def _delete():
                try:
                    await adapter.delete_message(str(source.chat_id), str(message_id))
                except Exception:
                    logger.debug("provider-menu: hapus pesan key gagal", exc_info=True)
            asyncio.create_task(_delete())
    except Exception:
        logger.debug("provider-menu: hook pre_gateway_dispatch gagal", exc_info=True)
    return None


# ---------------------------------------------------------------- config ops

def _write_model(provider, model, base_url):
    """Tulis pilihan otak ke config.yaml (switch/reset), cap 128k tetap."""
    from ruamel.yaml import YAML
    cfg_path = _home() / "config.yaml"
    yaml = YAML(); yaml.preserve_quotes = True
    cfg = yaml.load(cfg_path.read_text()) or {}
    section = cfg.get("model")
    if not isinstance(section, dict):
        section = {}; cfg["model"] = section
    section["default"] = model
    section["provider"] = provider
    section["base_url"] = base_url
    section["api_mode"] = "openai_chat"
    try:
        section["context_length"] = _cp().load_state()["context_length"]
    except Exception:
        section["context_length"] = CTX_LEN
    tmp = cfg_path.with_suffix(".yaml.tmp-provider-menu")
    with tmp.open("w") as fh:
        yaml.dump(cfg, fh)
    os.chmod(tmp, 0o600); tmp.replace(cfg_path)


def _switch_to(name, model=None):
    cp = _cp()
    route = cp.provider_route(name)
    if route is None:
        return f"Provider '{name}' tidak ada."
    pid, url, _key = route
    if model is None:
        model = cp.load_state()["active"][name]
    cp.set_active_model(name, model)
    _write_model(pid, model, url)
    return (f"✅ Otak dipindah ke '{name}' model {model}.\n"
            "Kirim /new biar sesi baru pakai otak ini. Balik default: /providers → Reset default.")


def _reset_default():
    cp = _cp()
    model = cp.load_state()["active"]["gemini"]
    _write_model("gemini_lb", model, cp.provider_route("gemini")[1])
    return "✅ Otak balik ke default gemini-lb. Kirim /new biar sesi baru pakai otak ini."


def _save_provider(name, base_url, model, api_key):
    cp = _cp(); data = cp.load()
    data[name] = {"base_url": base_url.rstrip("/"), "model": model, "api_key": api_key}
    cp.save(data); cp.sync()


# ---------------------------------------------------------------- wizard

def _wizard(ctx, source, session_key, preset=None):
    cp = _cp()
    if preset and preset != "custom":
        url, model = cp.PRESETS[preset]
        name = _ask_text(ctx, source, session_key,
                         f"Preset {preset}\n1/4 Nama provider? Ketik ok buat pakai '{preset}', atau ketik nama lain.")
        if name is None:
            return "Wizard dibatalkan."
        if name.lower() == "ok":
            name = preset
        if "{ACCOUNT_ID}" in url:
            account = _ask_text(ctx, source, session_key,
                                "2/4 Account ID Cloudflare-nya? (buat ngisi URL)")
            if account is None:
                return "Wizard dibatalkan."
            url = url.replace("{ACCOUNT_ID}", account)
            step_model = "3/4"
        else:
            step_model = "2/4"
        model_in = _ask_text(ctx, source, session_key,
                             f"{step_model} Model? Ketik ok buat '{model}', atau ketik nama model lain.")
        if model_in is None:
            return "Wizard dibatalkan."
        if model_in.lower() != "ok":
            model = model_in
    else:
        name = _ask_text(ctx, source, session_key,
                         "Tambah custom provider\n1/4 Nama provider? (huruf kecil, contoh: grokku)")
        if name is None:
            return "Wizard dibatalkan."
        url = _ask_text(ctx, source, session_key,
                        "2/4 Base URL endpoint OpenAI-compatible? (contoh: https://api.contoh.com/v1)")
        if url is None:
            return "Wizard dibatalkan."
        model = _ask_text(ctx, source, session_key, "3/4 Nama modelnya?")
        if model is None:
            return "Wizard dibatalkan."
    name = name.strip().lower()
    if not re.fullmatch(r"[a-z][a-z0-9_-]{1,30}", name) or name in cp.RESERVED:
        return f"❌ Nama '{name}' tidak valid/cadangan. Ulangi /addprovider."
    if not url.startswith("http"):
        return "❌ Base URL harus diawali http(s)://. Ulangi /addprovider."
    if name in cp.load():
        pick = _ask_choice(ctx, f"Provider '{name}' sudah ada. Timpa?",
                           [("timpa", "Timpa"), ("batal", "Batal")])
        if pick != "timpa":
            return "Wizard dibatalkan, provider lama utuh."
    api_key = _ask_text(ctx, source, session_key,
                        "4/4 API key-nya? Pesan key akan dihapus bot sesudah diterima.",
                        secret=True)
    if api_key is None:
        return "Wizard dibatalkan."
    _save_provider(name, url, model, api_key)
    pick = _ask_choice(ctx, f"✅ Provider '{name}' tersimpan ({url}, model {model}). Langsung pakai?",
                       [("pakai", f"Pakai {name} sekarang"), ("nanti", "Nanti saja")])
    if pick == "pakai":
        return _switch_to(name)
    return f"✅ Provider '{name}' tersimpan. Pakai kapan saja lewat /providers."


def _provider_submenu(ctx, source, session_key, name):
    while True:
        cp = _cp(); data = cp.load()
        if name not in data:
            return f"Provider '{name}' sudah tidak ada."
        p = data[name]
        pick = _ask_choice(
            ctx,
            f"Provider '{name}'\nURL: {p['base_url']}\nModel: {p['model']}\nKey: tersimpan",
            [("switch", f"▶️ Pakai {name}"), ("models", "🧠 Model-modelnya"),
             ("url", "✏️ Edit URL"), ("model", "✏️ Edit model aktif"),
             ("key", "🔑 Edit API key"),
             ("hapus", "🗑 Hapus"), ("kembali", "⬅️ Kembali")])
        if pick is None or pick == "kembali":
            return None
        if pick == "switch":
            return _switch_to(name)
        if pick == "models":
            result = _models_menu(ctx, source, session_key, provider=name)
            if result is not None:
                return result
            continue
        if pick == "hapus":
            confirm = _ask_choice(ctx, f"Hapus provider '{name}' permanen?",
                                  [("ya", "Ya, hapus"), ("tidak", "Tidak")])
            if confirm == "ya":
                data = cp.load(); data.pop(name, None); cp.save(data); cp.sync()
                return f"🗑 Provider '{name}' dihapus."
            continue
        field = {"url": ("base_url", "Base URL baru?"),
                 "model": ("model", "Nama model baru?"),
                 "key": ("api_key", "API key baru? Pesan key akan dihapus bot.")}[pick]
        value = _ask_text(ctx, source, session_key, field[1], secret=(pick == "key"))
        if value is None:
            continue
        if pick == "url" and not value.startswith("http"):
            ctx.post_message("❌ Base URL harus diawali http(s)://, tidak diubah.")
            continue
        if pick == "model":
            try:
                cp.edit_model(name, cp.load_state()["active"][name], value)
            except ValueError as e:
                ctx.post_message(f"❌ {e}")
                continue
        else:
            data = cp.load()
            data[name][field[0]] = value.rstrip("/") if pick == "url" else value
            cp.save(data); cp.sync()
        ctx.post_message(f"✅ {name}: {field[0]} diperbarui.")


# ---------------------------------------------------------------- model menu

def _provider_choices(cp, data=None):
    return [(n, f"{n} ({'gemini-lb' if n == 'gemini' else 'uni-lb' if n == 'lb' else 'custom'})")
            for n in cp.all_provider_names(data)]


def _pick_provider(ctx, question="Pilih provider:"):
    cp = _cp()
    choices = _provider_choices(cp) + [("batal", "Batal")]
    pick = _ask_choice(ctx, question, choices)
    return None if pick in (None, "batal") else pick


def _pick_model(ctx, provider, question=None):
    cp = _cp(); state = cp.load_state()
    models = state["models"].get(provider, [])
    if not models:
        return None
    choices = [(m, f"{'⭐ ' if m == state['active'][provider] else ''}{m}") for m in models]
    choices.append(("batal", "Batal"))
    pick = _ask_choice(ctx, question or f"Pilih model di '{provider}':", choices)
    return None if pick in (None, "batal") else pick


def _add_model_flow(ctx, source, session_key, provider=None):
    cp = _cp()
    if provider is None:
        provider = _pick_provider(ctx, "Tambah model — ke provider mana?")
        if provider is None:
            return "Dibatalkan."
    model = _ask_text(ctx, source, session_key,
                      f"Nama model baru buat provider '{provider}'?")
    if model is None:
        return "Dibatalkan."
    try:
        cp.add_model(provider, model)
    except ValueError as e:
        return f"❌ {e}"
    pick = _ask_choice(ctx, f"✅ Model '{model}' ditambah ke '{provider}'. Terus?",
                       [("pakai", "▶️ Pakai sekarang"), ("fallback", "⛓ Jadikan fallback"),
                        ("nanti", "Nanti saja")])
    if pick == "pakai":
        return _switch_to(provider, model)
    if pick == "fallback":
        cp.fallback_add(provider, model)
        return (f"✅ '{provider} / {model}' masuk fallback chain urutan "
                f"{len(cp.load_state()['fallback'])}. Atur urutan: /fallback")
    return f"✅ Model '{model}' tersimpan di '{provider}'. Lihat: /models"


def _model_submenu(ctx, source, session_key, provider, model):
    cp = _cp()
    state = cp.load_state()
    in_chain = {"provider": provider, "model": model} in state["fallback"]
    pick = _ask_choice(
        ctx,
        f"Model '{model}'\nProvider: {provider}"
        f"{' (aktif)' if state['active'].get(provider) == model else ''}"
        f"{' (di fallback chain)' if in_chain else ''}",
        [("pakai", "▶️ Pakai model ini"), ("aktif", "⭐ Jadikan model aktif provider"),
         ("edit", "✏️ Edit nama model"), ("fallback", "⛓ Tambah ke fallback chain"),
         ("hapus", "🗑 Hapus model"), ("kembali", "⬅️ Kembali")])
    if pick is None or pick == "kembali":
        return None
    if pick == "pakai":
        return _switch_to(provider, model)
    if pick == "aktif":
        cp.set_active_model(provider, model)
        return (f"⭐ Model aktif '{provider}' sekarang {model}. "
                "Kalau otak lagi di provider ini, kirim /new.")
    if pick == "fallback":
        cp.fallback_add(provider, model)
        return (f"✅ '{provider} / {model}' masuk fallback chain urutan "
                f"{len(cp.load_state()['fallback'])}. Atur: /fallback")
    if pick == "edit":
        new = _ask_text(ctx, source, session_key, f"Nama model baru pengganti '{model}'?")
        if new is None:
            return None
        try:
            cp.edit_model(provider, model, new)
        except ValueError as e:
            return f"❌ {e}"
        return f"✅ Model '{model}' diganti jadi '{new}' di '{provider}'."
    if pick == "hapus":
        confirm = _ask_choice(ctx, f"Hapus model '{model}' dari '{provider}'?",
                              [("ya", "Ya, hapus"), ("tidak", "Tidak")])
        if confirm != "ya":
            return None
        try:
            cp.remove_model(provider, model)
        except ValueError as e:
            return f"❌ {e}"
        return f"🗑 Model '{model}' dihapus dari '{provider}'."
    return None


def _models_menu(ctx, source, session_key, provider=None):
    while True:
        cp = _cp(); state = cp.load_state()
        if provider is None:
            lines = ["Model per provider (⭐ = model aktif):"]
            for n in cp.all_provider_names():
                lines.append(f"- {n}: {len(state['models'][n])} model, aktif {state['active'][n]}")
            lines.append(f"Fallback chain: {len(state['fallback'])} entri. Context: {state['context_length']:,}")
            choices = [(f"p:{n}", f"🧠 {n}") for n in cp.all_provider_names()]
            choices += [("tambah", "➕ Tambah model"), ("fallback", "⛓ Fallback chain"),
                        ("context", "📏 Context length"), ("tutup", "Tutup")]
            pick = _ask_choice(ctx, "\n".join(lines), choices)
            if pick is None or pick == "tutup":
                return "Menu model ditutup."
            if pick == "tambah":
                return _add_model_flow(ctx, source, session_key)
            if pick == "fallback":
                return _fallback_menu(ctx, source, session_key)
            if pick == "context":
                return _context_menu(ctx, source, session_key)
            provider = pick[2:]
            continue
        state = cp.load_state()
        if provider not in state["models"]:
            return f"Provider '{provider}' tidak ada."
        lines = [f"Model di '{provider}' (⭐ = aktif):"]
        lines += [f"- {'⭐ ' if m == state['active'][provider] else ''}{m}"
                  for m in state["models"][provider]]
        choices = [(f"m:{m}", f"{'⭐ ' if m == state['active'][provider] else ''}{m}")
                   for m in state["models"][provider]]
        choices += [("tambah", "➕ Tambah model"), ("kembali", "⬅️ Semua provider"),
                    ("tutup", "Tutup")]
        pick = _ask_choice(ctx, "\n".join(lines), choices)
        if pick is None or pick == "tutup":
            return "Menu model ditutup."
        if pick == "kembali":
            provider = None
            continue
        if pick == "tambah":
            return _add_model_flow(ctx, source, session_key, provider=provider)
        result = _model_submenu(ctx, source, session_key, provider, pick[2:])
        if result is not None:
            return result


def _fallback_menu(ctx, source, session_key):
    while True:
        cp = _cp(); state = cp.load_state()
        chain = state["fallback"]
        lines = ["⛓ Fallback chain — urutan coba kalau otak utama gagal:"]
        if chain:
            lines += [f"{i}. {e['provider']} / {e['model']}" for i, e in enumerate(chain, 1)]
        else:
            lines.append("(kosong — otak utama gagal = error, tidak ada cadangan)")
        choices = [(f"e:{i}", f"{i + 1}. {e['provider']} / {e['model']}")
                   for i, e in enumerate(chain)]
        choices += [("tambah", "➕ Tambah fallback")]
        if chain:
            choices.append(("kosongkan", "🧹 Kosongkan chain"))
        choices.append(("tutup", "Tutup"))
        pick = _ask_choice(ctx, "\n".join(lines), choices)
        if pick is None or pick == "tutup":
            return "Menu fallback ditutup."
        if pick == "tambah":
            provider = _pick_provider(ctx, "Fallback dari provider mana?")
            if provider is None:
                continue
            model = _pick_model(ctx, provider)
            if model is None:
                continue
            cp.fallback_add(provider, model)
            ctx.post_message(f"✅ '{provider} / {model}' masuk chain urutan "
                             f"{len(cp.load_state()['fallback'])}.")
            continue
        if pick == "kosongkan":
            confirm = _ask_choice(ctx, "Kosongkan fallback chain?",
                                  [("ya", "Ya, kosongkan"), ("tidak", "Tidak")])
            if confirm == "ya":
                cp.fallback_clear()
                return "🧹 Fallback chain dikosongkan."
            continue
        index = int(pick[2:])
        entry = chain[index]
        action = _ask_choice(
            ctx, f"Fallback {index + 1}: {entry['provider']} / {entry['model']}",
            [("naik", "⬆️ Naik (dicoba lebih dulu)"), ("turun", "⬇️ Turun"),
             ("hapus", "🗑 Hapus dari chain"), ("kembali", "⬅️ Kembali")])
        if action in (None, "kembali"):
            continue
        try:
            if action == "naik":
                cp.fallback_move(index, -1)
            elif action == "turun":
                cp.fallback_move(index, 1)
            elif action == "hapus":
                cp.fallback_remove(index)
        except ValueError as e:
            ctx.post_message(f"❌ {e}")


def _context_menu(ctx, source, session_key):
    cp = _cp()
    current = cp.load_state()["context_length"]
    pick = _ask_choice(
        ctx,
        f"📏 Context length sekarang: {current:,} token.\n"
        "Makin besar = ingatan sesi makin panjang, tapi request makin gemuk "
        "(risiko 429/lambat). 128k itu yang aman terbukti.",
        [("32000", "32k"), ("64000", "64k"), ("128000", "128k (aman)"),
         ("256000", "256k"), ("custom", "✏️ Custom angka"), ("batal", "Batal")])
    if pick is None or pick == "batal":
        return "Dibatalkan."
    if pick == "custom":
        value = _ask_text(ctx, source, session_key,
                          "Context length berapa token? Contoh: 96000 atau 96k")
        if value is None:
            return "Dibatalkan."
        pick = value
    try:
        value = cp.set_context_length(pick)
    except ValueError as e:
        return f"❌ {e}"
    return (f"✅ Context length jadi {value:,} token, persisten antar restart.\n"
            "Kirim /new lalu /status — denominator-nya harus "
            f"{value:,}.")


# ---------------------------------------------------------------- memori menu

def _mem_preview(entry):
    when = time.strftime("%d/%m %H:%M", time.localtime(entry.get("ts", 0)))
    text = entry["text"].replace("\n", " ")[:90]
    return f"{when} [{entry.get('kind', 'turn')}] {text}"


def _memori_menu(ctx, source, session_key):
    while True:
        try:
            store = _mem_store()
        except Exception as e:
            return f"❌ Memori percakapan belum terpasang: {e}"
        stats = store.stats()
        lines = [
            "🧠 Memori percakapan persisten",
            f"Entri: {stats['entries']} | Ukuran: {stats['size_mb']:g} MB "
            f"dari batas {stats['limit_mb']:g} MB",
            "Ringkasan tiap percakapan otomatis tersimpan; di sesi baru "
            "Hermes ingat lagi lewat kata kunci. Lewat batas, yang tertua "
            "dibuang otomatis.",
        ]
        entries = store.list_entries(8)
        choices = [(f"e:{e['id']}", f"🗑 {_mem_preview(e)}") for e in entries]
        choices += [("cari", "🔎 Cari kata kunci"), ("batas", "📦 Atur batas MB"),
                    ("hapus_semua", "🧹 Hapus semua memori"), ("tutup", "Tutup")]
        pick = _ask_choice(ctx, "\n".join(lines), choices)
        if pick is None or pick == "tutup":
            return "Menu memori ditutup."
        if pick == "cari":
            query = _ask_text(ctx, source, session_key,
                              "Kata kunci yang dicari di memori lama?")
            if query is None:
                continue
            hits = store.search(query, limit=8)
            if not hits:
                ctx.post_message(f"Tidak ada memori cocok kata kunci '{query}'.")
            else:
                ctx.post_message(
                    f"🔎 {len(hits)} memori cocok '{query}':\n" + "\n".join(
                        f"- {_mem_preview(h)}\n  {h['text'][:300]}" for h in hits))
            continue
        if pick == "batas":
            result = _memori_limit_menu(ctx, source, session_key, store)
            if result is not None:
                return result
            continue
        if pick == "hapus_semua":
            confirm = _ask_choice(
                ctx, f"Hapus SEMUA {stats['entries']} entri memori permanen?",
                [("ya", "Ya, hapus semua"), ("tidak", "Tidak")])
            if confirm == "ya":
                return f"🧹 {store.clear_all()} entri memori dihapus."
            continue
        if pick.startswith("e:"):
            entry_id = pick[2:]
            entry = next((e for e in store.list_entries(200)
                          if e["id"] == entry_id), None)
            if entry is None:
                continue
            confirm = _ask_choice(
                ctx, f"Hapus entri ini?\n{_mem_preview(entry)}\n{entry['text'][:400]}",
                [("ya", "Ya, hapus"), ("tidak", "Tidak")])
            if confirm == "ya" and store.delete_entry(entry_id):
                ctx.post_message("🗑 Entri memori dihapus.")
            continue


def _memori_limit_menu(ctx, source, session_key, store):
    current = store.limit_mb()
    pick = _ask_choice(
        ctx,
        f"📦 Batas penyimpanan memori sekarang: {current:g} MB.\n"
        "Lewat batas, entri tertua dibuang otomatis.",
        [("1", "1 MB"), ("5", "5 MB"), ("10", "10 MB"), ("25", "25 MB"),
         ("50", "50 MB"), ("custom", "✏️ Custom"), ("batal", "Batal")])
    if pick is None or pick == "batal":
        return None
    if pick == "custom":
        value = _ask_text(ctx, source, session_key,
                          "Batas berapa? Contoh: 10, 10mb, 512kb, 1gb")
        if value is None:
            return None
        pick = value
    try:
        value = store.set_limit_mb(pick)
    except ValueError as e:
        return f"❌ {e}"
    stats = store.stats()
    return (f"✅ Batas memori jadi {value:g} MB. Sekarang terpakai "
            f"{stats['size_mb']:g} MB, {stats['entries']} entri.")


# ---------------------------------------------------------------- commands

def register(ctx):
    def cmd_addprovider(raw_args, source=None, session_key="", **_kw):
        cp = _cp()
        choices = [("custom", "✏️ Custom (isi sendiri)")]
        choices += [(n, f"Preset {n}") for n in cp.PRESETS if n != "custom"]
        choices.append(("batal", "Batal"))
        pick = _ask_choice(ctx, "Tambah provider — pilih preset atau custom:", choices)
        if pick is None or pick == "batal":
            return "Wizard dibatalkan."
        return _wizard(ctx, source, session_key, preset=pick)

    def cmd_presets(raw_args, source=None, session_key="", **_kw):
        cp = _cp()
        choices = [(n, f"{n} — {m}") for n, (u, m) in cp.PRESETS.items()]
        choices.append(("batal", "Batal"))
        pick = _ask_choice(ctx, "Preset provider universal — pilih satu:", choices)
        if pick is None or pick == "batal":
            return "Dibatalkan."
        return _wizard(ctx, source, session_key, preset=pick)

    def cmd_providers(raw_args, source=None, session_key="", **_kw):
        while True:
            cp = _cp(); data = cp.load()
            lines = ["Provider custom terdaftar:"]
            if data:
                lines += [f"- {n}: {p['base_url']} model={p['model']}"
                          for n, p in sorted(data.items())]
            else:
                lines.append("(belum ada)")
            lines.append("Default: gemini-lb. Pilih tombol di bawah:")
            choices = [(f"p:{n}", f"⚙️ {n}") for n in sorted(data)]
            choices += [("tambah", "➕ Tambah provider"), ("preset", "🎛 Preset"),
                        ("reset", "↩️ Reset default (gemini-lb)"), ("tutup", "Tutup")]
            pick = _ask_choice(ctx, "\n".join(lines), choices)
            if pick is None or pick == "tutup":
                return "Menu provider ditutup."
            if pick == "tambah":
                return cmd_addprovider("", source=source, session_key=session_key)
            if pick == "preset":
                return cmd_presets("", source=source, session_key=session_key)
            if pick == "reset":
                return _reset_default()
            if pick.startswith("p:"):
                result = _provider_submenu(ctx, source, session_key, pick[2:])
                if result is not None:
                    return result
                continue
            return "Menu provider ditutup."

    ctx.register_command("addprovider", handler=cmd_addprovider,
                         description="Wizard tambah custom provider (menu bot langsung)")
    ctx.register_command("providers", handler=cmd_providers,
                         description="Menu provider: list, switch, edit, hapus")
    def cmd_models(raw_args, source=None, session_key="", **_kw):
        return _models_menu(ctx, source, session_key)

    def cmd_addmodel(raw_args, source=None, session_key="", **_kw):
        return _add_model_flow(ctx, source, session_key)

    def cmd_fallback(raw_args, source=None, session_key="", **_kw):
        return _fallback_menu(ctx, source, session_key)

    def cmd_context(raw_args, source=None, session_key="", **_kw):
        return _context_menu(ctx, source, session_key)

    ctx.register_command("models", handler=cmd_models,
                         description="Menu model per provider: tambah/edit/hapus/pilih aktif")
    ctx.register_command("addmodel", handler=cmd_addmodel,
                         description="Wizard tambah model ke provider")
    ctx.register_command("fallback", handler=cmd_fallback,
                         description="Atur fallback chain urutan model/provider")
    ctx.register_command("contextlen", handler=cmd_context,
                         description="Ubah context length (32k/64k/128k/256k/custom)")
    ctx.register_command("presets", handler=cmd_presets,
                         description="Preset provider universal (Groq/OpenRouter/DeepSeek/Cloudflare/xAI)")

    def cmd_memori(raw_args, source=None, session_key="", **_kw):
        return _memori_menu(ctx, source, session_key)

    ctx.register_command("memori", handler=cmd_memori,
                         description="Memori percakapan: list/cari/hapus, atur batas MB")
    ctx.register_hook("pre_gateway_dispatch", _pre_gateway_dispatch)
