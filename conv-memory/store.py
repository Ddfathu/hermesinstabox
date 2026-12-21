"""Store memori percakapan persisten Hermes (conv-memory).

Ringkasan tiap turn + ringkasan akhir sesi disimpan sebagai JSONL di
$HERMES_HOME/conv-memory/entries.jsonl, batas ukuran (MB) bisa diatur
dari menu bot /memori (settings.json di folder yang sama). Lewat batas,
entri tertua dibuang otomatis. Recall: pencarian kata kunci sederhana
(skor = jumlah kata query yang cocok, entri baru menang seri).

Dipakai bareng oleh:
- plugin memory provider conv-memory (sync_turn/prefetch), dan
- menu bot /memori di plugin provider-menu (list/cari/hapus/batas).

Secret tidak pernah disimpan utuh: pola key/token diredaksi sebelum tulis.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import threading
import time
import uuid

DEFAULT_LIMIT_MB = 5.0
MIN_LIMIT_MB = 0.1
MAX_LIMIT_MB = 500.0
USER_MAX = 600        # karakter pesan user yang disimpan per turn
ASSISTANT_MAX = 1000  # karakter jawaban yang disimpan per turn
_LOCK = threading.Lock()

_SECRET_RES = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"\b(?:api[_-]?key|token|password|passwd|secret)\s*[:=]\s*\S+", re.I),
    re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{8,}", re.I),
    re.compile(r"\b\d{8,}:[A-Za-z0-9_\-]{20,}"),  # token bot Telegram
]
_STOPWORDS = {
    "yang", "dan", "atau", "ini", "itu", "gua", "lu", "saya", "aku", "kamu",
    "bos", "tolong", "coba", "apa", "apakah", "gimana", "bagaimana", "kenapa",
    "the", "a", "an", "is", "are", "to", "of", "in", "on", "for", "with",
    "ingat", "inget", "dulu", "tadi", "kemarin", "pernah", "kata", "soal",
    "tentang", "waktu", "pas", "lagi", "dong", "donk", "ya", "yah", "nih",
}


def home() -> pathlib.Path:
    return pathlib.Path(os.environ.get("HERMES_HOME", "/data/.hermes"))


def store_dir() -> pathlib.Path:
    d = home() / "conv-memory"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def _entries_path() -> pathlib.Path:
    return store_dir() / "entries.jsonl"


def _settings_path() -> pathlib.Path:
    return store_dir() / "settings.json"


def redact(text: str) -> str:
    for rx in _SECRET_RES:
        text = rx.sub("[REDACTED]", text)
    return text


def _clean(text, limit: int) -> str:
    text = redact(str(text or "")).strip()
    text = re.sub(r"\s+", " ", text)
    return text[:limit]


# ------------------------------------------------------------------ settings

def limit_mb() -> float:
    try:
        value = float(json.loads(_settings_path().read_text())["limit_mb"])
        return min(max(value, MIN_LIMIT_MB), MAX_LIMIT_MB)
    except Exception:
        return DEFAULT_LIMIT_MB


def set_limit_mb(value) -> float:
    """Terima angka MB atau teks seperti '10', '10mb', '512kb'. Return MB."""
    if isinstance(value, str):
        m = re.fullmatch(r"\s*([0-9]+(?:[.,][0-9]+)?)\s*(kb|mb|gb)?\s*", value.lower())
        if not m:
            raise ValueError("Format batas tidak dikenal. Contoh: 5, 10mb, 512kb, 1gb")
        number = float(m.group(1).replace(",", "."))
        unit = m.group(2) or "mb"
        value = number / 1024 if unit == "kb" else number * 1024 if unit == "gb" else number
    value = float(value)
    if not (MIN_LIMIT_MB <= value <= MAX_LIMIT_MB):
        raise ValueError(f"Batas harus {MIN_LIMIT_MB}–{MAX_LIMIT_MB:g} MB.")
    with _LOCK:
        path = _settings_path()
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"limit_mb": value}))
        os.chmod(tmp, 0o600)
        tmp.replace(path)
        _prune_locked()
    return value


# ------------------------------------------------------------------ entries

def _read_all() -> list[dict]:
    path = _entries_path()
    if not path.exists():
        return []
    out = []
    for line in path.read_text(errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except Exception:
            continue
        if isinstance(entry, dict) and entry.get("text"):
            out.append(entry)
    return out


def _write_all(entries: list[dict]) -> None:
    path = _entries_path()
    tmp = path.with_suffix(".jsonl.tmp")
    with tmp.open("w") as fh:
        for entry in entries:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def _prune_locked() -> int:
    """Buang entri tertua sampai ukuran file <= batas. Return jumlah dibuang."""
    path = _entries_path()
    if not path.exists():
        return 0
    cap = int(limit_mb() * 1024 * 1024)
    if path.stat().st_size <= cap:
        return 0
    entries = _read_all()
    dropped = 0
    while entries:
        size = sum(len((json.dumps(e, ensure_ascii=False) + "\n").encode()) for e in entries)
        if size <= cap:
            break
        entries.pop(0)
        dropped += 1
    _write_all(entries)
    return dropped


def add_entry(kind: str, text: str, session_id: str = "") -> dict | None:
    text = _clean(text, USER_MAX + ASSISTANT_MAX + 200)
    if len(text) < 3:
        return None
    entry = {
        "id": uuid.uuid4().hex[:10],
        "ts": int(time.time()),
        "kind": kind,  # turn | session
        "session": str(session_id or "")[:64],
        "text": text,
    }
    with _LOCK:
        entries = _read_all()
        # Dedupe: turn yang sama persis dari sesi yang sama tidak dobel.
        if entries and entries[-1]["text"] == text and entries[-1].get("session") == entry["session"]:
            return entries[-1]
        entries.append(entry)
        _write_all(entries)
        _prune_locked()
    return entry


def add_turn(user_content: str, assistant_content: str, session_id: str = "") -> dict | None:
    user = _clean(user_content, USER_MAX)
    assistant = _clean(assistant_content, ASSISTANT_MAX)
    if not user and not assistant:
        return None
    if user.startswith("/") and len(user) < 40 and not assistant:
        return None  # command bot doang, bukan percakapan
    text = f"User: {user}\nHermes: {assistant}" if assistant else f"User: {user}"
    return add_entry("turn", text, session_id)


def add_session_summary(messages, session_id: str = "") -> dict | None:
    """Ringkasan akhir sesi: daftar topik dari pesan user (ekstraktif)."""
    topics = []
    for msg in messages or []:
        if not isinstance(msg, dict) or msg.get("role") != "user":
            continue
        content = msg.get("content")
        if isinstance(content, list):
            content = " ".join(
                str(part.get("text", "")) for part in content if isinstance(part, dict))
        topic = _clean(content, 160)
        if topic and not topic.startswith("/") and topic not in topics:
            topics.append(topic)
    if not topics:
        return None
    text = "Ringkasan sesi — yang dibahas: " + " | ".join(topics[-12:])
    return add_entry("session", text, session_id)


def list_entries(limit: int = 20) -> list[dict]:
    return list(reversed(_read_all()[-max(1, limit):]))


def delete_entry(entry_id: str) -> bool:
    with _LOCK:
        entries = _read_all()
        kept = [e for e in entries if e.get("id") != entry_id]
        if len(kept) == len(entries):
            return False
        _write_all(kept)
        return True


def clear_all() -> int:
    with _LOCK:
        count = len(_read_all())
        _write_all([])
        return count


def stats() -> dict:
    path = _entries_path()
    size = path.stat().st_size if path.exists() else 0
    return {
        "entries": len(_read_all()),
        "size_bytes": size,
        "size_mb": round(size / 1024 / 1024, 3),
        "limit_mb": limit_mb(),
    }


# ------------------------------------------------------------------ recall

def _keywords(query: str) -> list[str]:
    words = re.findall(r"[a-z0-9][a-z0-9_\-]{2,}", (query or "").lower())
    seen, out = set(), []
    for w in words:
        if w not in _STOPWORDS and w not in seen:
            seen.add(w)
            out.append(w)
    return out


def search(query: str, limit: int = 5) -> list[dict]:
    """Cari entri yang cocok kata kunci query; skor tertinggi + terbaru dulu."""
    keys = _keywords(query)
    if not keys:
        return []
    scored = []
    for entry in _read_all():
        text = entry["text"].lower()
        score = sum(1 for k in keys if k in text)
        # Frasa persis (2+ kata berurutan dari query) bobot ekstra.
        if len(keys) >= 2 and " ".join(keys[:3]) in text:
            score += 2
        if score:
            scored.append((score, entry.get("ts", 0), entry))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [entry for _score, _ts, entry in scored[:max(1, limit)]]


def format_recall(query: str, limit: int = 5) -> str:
    hits = search(query, limit)
    if not hits:
        return ""
    lines = ["[Memori percakapan lama yang relevan — dari sesi sebelumnya, "
             "pakai kalau nyambung dengan pertanyaan user:]"]
    for entry in hits:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry.get("ts", 0)))
        lines.append(f"- ({when}) {entry['text'][:700]}")
    return "\n".join(lines)
