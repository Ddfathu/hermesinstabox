"""conv-memory — memori percakapan persisten Hermes.

Memory provider resmi Hermes (config: memory.provider = conv-memory):
- sync_turn: ringkasan tiap turn (user + jawaban, terpotong + secret
  diredaksi) disimpan ke $HERMES_HOME/conv-memory/entries.jsonl.
- on_session_end: ringkasan topik sesi disimpan juga.
- prefetch: di sesi baru, pesan user dicocokkan kata kunci ke memori lama;
  yang relevan disuntikkan sebagai konteks, jadi Hermes ingat walau sesi
  lama sudah dihapus (/new).
- Tool conv_memory_search: Hermes bisa cari memori sendiri secara eksplisit.

Batas ukuran file (MB) diatur dari menu bot /memori; lewat batas entri
tertua dibuang otomatis. List/hapus juga dari /memori.
"""
from __future__ import annotations

import json
import logging
import os
import pathlib

logger = logging.getLogger(__name__)


def _load_store():
    """store.py di folder plugin ini (relatif, biar jalan di mesin mana pun)."""
    import importlib.util
    here = pathlib.Path(__file__).resolve().parent
    candidates = [here / "store.py",
                  pathlib.Path(os.environ.get("HERMES_HOME", "/data/.hermes"))
                  / "plugins" / "conv-memory" / "store.py"]
    for path in candidates:
        if path.exists():
            spec = importlib.util.spec_from_file_location("conv_memory_store", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("conv-memory store.py tidak ketemu")


try:
    from agent.memory_provider import MemoryProvider
except Exception:  # di luar runtime Hermes (tes lokal): kelas dummy
    class MemoryProvider:  # type: ignore
        pass


class ConvMemoryProvider(MemoryProvider):
    def __init__(self):
        self._store = None
        self._session_id = ""
        self._primary = True

    @property
    def name(self) -> str:
        return "conv-memory"

    def is_available(self) -> bool:
        return True

    def initialize(self, session_id: str = "", **kwargs) -> None:
        self._session_id = session_id or ""
        # Hanya sesi utama yang menulis; subagent/cron/flush jangan ngotori.
        self._primary = kwargs.get("agent_context", "primary") in (None, "primary")
        hermes_home = kwargs.get("hermes_home")
        if hermes_home:
            os.environ.setdefault("HERMES_HOME", str(hermes_home))
        try:
            self._store = _load_store()
            self._store.store_dir()
        except Exception:
            logger.exception("conv-memory: store gagal dimuat")
            self._store = None

    def _s(self):
        if self._store is None:
            self._store = _load_store()
        return self._store

    def system_prompt_block(self) -> str:
        return (
            "Memori percakapan persisten aktif (conv-memory): ringkasan "
            "percakapan sesi-sesi sebelumnya tersimpan di file dan yang "
            "relevan disuntikkan otomatis. Kalau user menyebut kata/topik "
            "lama (\"ingat ...\", \"yang dulu ...\") dan konteksnya belum "
            "cukup, pakai tool conv_memory_search buat cari di memori lama "
            "sebelum bilang tidak ingat."
        )

    def prefetch(self, query: str, *, session_id: str = "") -> str:
        try:
            return self._s().format_recall(query, limit=5)
        except Exception:
            logger.debug("conv-memory prefetch gagal", exc_info=True)
            return ""

    def sync_turn(self, user_content: str, assistant_content: str, *,
                  session_id: str = "", messages=None, **_kw) -> None:
        if not self._primary:
            return
        try:
            self._s().add_turn(user_content, assistant_content,
                               session_id or self._session_id)
        except Exception:
            logger.debug("conv-memory sync_turn gagal", exc_info=True)

    def on_session_end(self, messages) -> None:
        if not self._primary:
            return
        try:
            self._s().add_session_summary(messages, self._session_id)
        except Exception:
            logger.debug("conv-memory on_session_end gagal", exc_info=True)

    def on_pre_compress(self, messages) -> str:
        # Sebelum konteks di-compress, simpan ringkasannya ke memori juga.
        if self._primary:
            try:
                self._s().add_session_summary(messages, self._session_id)
            except Exception:
                logger.debug("conv-memory on_pre_compress gagal", exc_info=True)
        return ""

    def on_session_switch(self, new_session_id: str, **_kw) -> None:
        self._session_id = new_session_id or self._session_id

    def get_tool_schemas(self) -> list[dict]:
        return [{
            "name": "conv_memory_search",
            "description": (
                "Cari di memori percakapan persisten (ringkasan sesi-sesi "
                "sebelumnya) pakai kata kunci. Pakai kalau user menyebut "
                "topik/kata dari percakapan lama yang tidak ada di sesi ini."),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string",
                              "description": "Kata kunci yang dicari"},
                },
                "required": ["query"],
            },
        }]

    def handle_tool_call(self, tool_name: str, args: dict, **_kw) -> str:
        if tool_name != "conv_memory_search":
            return json.dumps({"error": f"tool tidak dikenal: {tool_name}"})
        try:
            hits = self._s().search(str(args.get("query", "")), limit=8)
            return json.dumps(
                {"hits": [{"ts": h.get("ts"), "kind": h.get("kind"),
                           "text": h["text"][:900]} for h in hits]},
                ensure_ascii=False)
        except Exception as e:
            return json.dumps({"error": str(e)})


def register(ctx):
    ctx.register_memory_provider(ConvMemoryProvider())
