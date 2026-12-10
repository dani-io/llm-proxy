"""
Conversation history for the admin chat (chat.bp / #/chat).

Its own SQLite file (CHATS_DB, default data/chats.db), apart from stats.db:
the public model API still never stores prompts — only conversations typed in
the admin chat are kept, and they can be deleted on their own.
"""
import json
import sqlite3
import threading
import time

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT    NOT NULL DEFAULT 'New chat',
    key_id        INTEGER,               -- api_keys.id the chat runs as
    model         TEXT,                  -- model alias last chosen
    system_prompt TEXT,
    created_at    REAL    NOT NULL,
    updated_at    REAL    NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id   INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role              TEXT    NOT NULL,  -- user | assistant
    content           TEXT    NOT NULL DEFAULT '',
    model             TEXT,              -- alias that answered (assistant)
    tools             TEXT,              -- JSON list of server tool calls with results
    error             TEXT,
    reasoning         TEXT,              -- the model's thinking, if it streamed any
    prompt_tokens     INTEGER,
    completion_tokens INTEGER,
    created_at        REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, id);
"""

CONV_FIELDS = ("title", "key_id", "model", "system_prompt")


class ChatStore:
    def __init__(self, path: str):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(messages)")}
        if "reasoning" not in cols:
            self.db.execute("ALTER TABLE messages ADD COLUMN reasoning TEXT")

    def _all(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args)]

    # ── conversations ──
    def all(self) -> list[dict]:
        return self._all("""
            SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
            FROM conversations c ORDER BY c.updated_at DESC""")

    def get(self, conv_id: int) -> dict | None:
        rows = self._all("SELECT * FROM conversations WHERE id = ?", (conv_id,))
        return rows[0] if rows else None

    def create(self, fields: dict) -> dict:
        now = time.time()
        f = {k: fields.get(k) for k in CONV_FIELDS}
        f["title"] = f["title"] or "New chat"
        with self.lock:
            cur = self.db.execute(
                f"INSERT INTO conversations ({','.join(CONV_FIELDS)}, created_at, updated_at) "
                f"VALUES ({','.join('?' * len(CONV_FIELDS))}, ?, ?)", (*f.values(), now, now))
            new_id = cur.lastrowid
        return self.get(new_id)

    def update(self, conv_id: int, fields: dict, touch: bool = True) -> dict | None:
        sets = {k: v for k, v in fields.items() if k in CONV_FIELDS}
        if sets or touch:
            cols = [f"{k} = ?" for k in sets] + (["updated_at = ?"] if touch else [])
            vals = list(sets.values()) + ([time.time()] if touch else [])
            with self.lock:
                self.db.execute(f"UPDATE conversations SET {', '.join(cols)} WHERE id = ?", (*vals, conv_id))
        return self.get(conv_id)

    def delete(self, conv_id: int) -> bool:
        with self.lock:
            return self.db.execute("DELETE FROM conversations WHERE id = ?", (conv_id,)).rowcount == 1

    # ── messages ──
    def messages(self, conv_id: int) -> list[dict]:
        rows = self._all("SELECT * FROM messages WHERE conversation_id = ? ORDER BY id", (conv_id,))
        for r in rows:
            r["tools"] = json.loads(r["tools"]) if r["tools"] else []
        return rows

    def add_message(self, conv_id: int, role: str, content: str, **extra) -> dict:
        tools = extra.get("tools")
        with self.lock:
            cur = self.db.execute(
                """INSERT INTO messages (conversation_id, role, content, model, tools, error, reasoning,
                                         prompt_tokens, completion_tokens, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (conv_id, role, content, extra.get("model"), json.dumps(tools) if tools else None,
                 extra.get("error"), extra.get("reasoning") or None,
                 extra.get("prompt_tokens"), extra.get("completion_tokens"), time.time()))
            mid = cur.lastrowid
        return next(m for m in self.messages(conv_id) if m["id"] == mid)

    def delete_from(self, conv_id: int, message_id: int) -> int:
        """Delete this message and every later one (edit / regenerate)."""
        with self.lock:
            return self.db.execute("DELETE FROM messages WHERE conversation_id = ? AND id >= ?",
                                   (conv_id, message_id)).rowcount


_store: ChatStore | None = None


def chats() -> ChatStore:
    global _store
    if _store is None:
        _store = ChatStore(config.CHATS_DB)
    return _store
