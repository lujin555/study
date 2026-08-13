"""SQLite 持久化层：会话与消息。

替代原来的 sessions.json 整文件读写。每个操作使用独立连接，
配合线程锁保证并发安全；启用 WAL 提升并发读写表现。
支持从旧的 sessions.json 一次性迁移。
"""

import json
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from pathlib import Path


class Storage:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._lock:
            with closing(self._connect()) as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA foreign_keys=ON")
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS sessions (
                        id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        system_prompt TEXT NOT NULL DEFAULT '',
                        created_at REAL NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        seq INTEGER NOT NULL,
                        FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_messages_session
                        ON messages(session_id, seq);
                    """
                )
                conn.commit()

    def migrate_from_json(self, json_path):
        """把旧版 sessions.json 导入 SQLite（幂等，可重复执行）。"""
        path = Path(json_path)
        if not path.exists():
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except (json.JSONDecodeError, IOError):
            return
        if not isinstance(payload, dict):
            return
        with self._lock:
            with closing(self._connect()) as conn:
                for sid, data in payload.items():
                    conn.execute(
                        "INSERT OR IGNORE INTO sessions (id, title, system_prompt, created_at)"
                        " VALUES (?, ?, ?, ?)",
                        (
                            sid,
                            data.get("title", "旧对话"),
                            data.get("system_prompt", ""),
                            data.get("created_at", time.time()),
                        ),
                    )
                    for i, msg in enumerate(data.get("messages", [])):
                        conn.execute(
                            "INSERT OR IGNORE INTO messages"
                            " (session_id, role, content, seq) VALUES (?, ?, ?, ?)",
                            (sid, msg.get("role", "user"), msg.get("content", ""), i),
                        )
                conn.commit()

    def create_session(self, title=None, system_prompt=""):
        sid = str(uuid.uuid4())
        if not title:
            title = f"新对话{time.strftime('%H:%M')}"
        created_at = time.time()
        with self._lock:
            with closing(self._connect()) as conn:
                conn.execute(
                    "INSERT INTO sessions (id, title, system_prompt, created_at)"
                    " VALUES (?, ?, ?, ?)",
                    (sid, title, system_prompt, created_at),
                )
                conn.commit()
        return {
            "id": sid,
            "title": title,
            "system_prompt": system_prompt,
            "created_at": created_at,
            "messages": [],
        }

    def get_session(self, sid):
        with self._lock:
            with closing(self._connect()) as conn:
                row = conn.execute(
                    "SELECT id, title, system_prompt, created_at FROM sessions WHERE id = ?",
                    (sid,),
                ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "title": row["title"],
            "system_prompt": row["system_prompt"],
            "created_at": row["created_at"],
            "messages": self.get_messages(sid),
        }

    def list_sessions(self):
        with self._lock:
            with closing(self._connect()) as conn:
                rows = conn.execute(
                    "SELECT id, title, created_at FROM sessions ORDER BY created_at DESC"
                ).fetchall()
        return [
            {"id": r["id"], "title": r["title"], "created_at": r["created_at"]}
            for r in rows
        ]

    def delete_session(self, sid):
        with self._lock:
            with closing(self._connect()) as conn:
                cur = conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))
                conn.commit()
        return cur.rowcount > 0

    def get_messages(self, sid):
        with self._lock:
            with closing(self._connect()) as conn:
                rows = conn.execute(
                    "SELECT role, content FROM messages"
                    " WHERE session_id = ? ORDER BY seq",
                    (sid,),
                ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in rows]

    def append_message(self, sid, role, content):
        with self._lock:
            with closing(self._connect()) as conn:
                row = conn.execute(
                    "SELECT COALESCE(MAX(seq), -1) + 1 AS seq FROM messages"
                    " WHERE session_id = ?",
                    (sid,),
                ).fetchone()
                seq = row["seq"]
                conn.execute(
                    "INSERT INTO messages (session_id, role, content, seq)"
                    " VALUES (?, ?, ?, ?)",
                    (sid, role, content, seq),
                )
                conn.commit()
        return seq

    def truncate_messages(self, sid, from_index):
        """删除 seq >= from_index 的消息，返回剩余条数。"""
        with self._lock:
            with closing(self._connect()) as conn:
                conn.execute(
                    "DELETE FROM messages WHERE session_id = ? AND seq >= ?",
                    (sid, from_index),
                )
                row = conn.execute(
                    "SELECT COUNT(*) AS n FROM messages WHERE session_id = ?",
                    (sid,),
                ).fetchone()
                conn.commit()
        return row["n"]

    def get_system_prompt(self, sid):
        with self._lock:
            with closing(self._connect()) as conn:
                row = conn.execute(
                    "SELECT system_prompt FROM sessions WHERE id = ?", (sid,)
                ).fetchone()
        return row["system_prompt"] if row else None

    def set_system_prompt(self, sid, system_prompt):
        with self._lock:
            with closing(self._connect()) as conn:
                cur = conn.execute(
                    "UPDATE sessions SET system_prompt = ? WHERE id = ?",
                    (system_prompt, sid),
                )
                conn.commit()
        return cur.rowcount > 0

    def set_title(self, sid, title):
        with self._lock:
            with closing(self._connect()) as conn:
                cur = conn.execute(
                    "UPDATE sessions SET title = ? WHERE id = ?", (title, sid)
                )
                conn.commit()
        return cur.rowcount > 0
