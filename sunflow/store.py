"""可选 SQLite 持久化层：审计记录、对话会话、限流事件。

仅在 SUNFLOW_DB_PATH 设置时启用；未设置时全部函数为 no-op 并返回安全默认值，
保证本地开发、纯库调用与零 token 回归测试完全不受影响。

容器部署时由 compose 注入 SUNFLOW_DB_PATH=/app/data/sunflow.db，
数据落在具名卷 sunflow-data 上，重启不丢。
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

_DB_PATH = ""


def db_path() -> str:
    return (os.environ.get("SUNFLOW_DB_PATH") or "").strip()


def enabled() -> bool:
    return bool(db_path())


def _connect() -> sqlite3.Connection:
    p = db_path()
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p, timeout=10)
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def init_db() -> bool:
    """建表与索引，幂等。返回是否真正启用。"""
    if not enabled():
        return False
    with _connect() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS audits (
                audit_id   TEXT PRIMARY KEY,
                payload    TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chat_messages (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role       TEXT NOT NULL,
                content    TEXT NOT NULL,
                audit_id   TEXT,
                channel    TEXT,
                created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_chat_session ON chat_messages(session_id, id);
            CREATE TABLE IF NOT EXISTS rate_events (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                bucket     TEXT NOT NULL,
                ip         TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_rate ON rate_events(bucket, ip, created_at);
            """
        )
    return True


# ---------------------------------------------------------------- 审计
def save_audit(rec: dict[str, Any]) -> None:
    if not enabled() or not rec.get("audit_id"):
        return
    try:
        with _connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO audits(audit_id,payload,created_at) VALUES(?,?,?)",
                (rec["audit_id"], json.dumps(rec, ensure_ascii=False, default=str), time.time()),
            )
    except Exception:
        pass  # 持久化失败不影响主链路


def get_audit(audit_id: str) -> dict[str, Any] | None:
    if not enabled():
        return None
    try:
        with _connect() as conn:
            row = conn.execute("SELECT payload FROM audits WHERE audit_id=?", (audit_id,)).fetchone()
        return json.loads(row[0]) if row else None
    except Exception:
        return None


def list_audits(limit: int = 50) -> list[dict[str, Any]]:
    if not enabled():
        return []
    try:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT payload FROM audits ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [json.loads(r[0]) for r in rows]
    except Exception:
        return []


# ---------------------------------------------------------------- 对话
def save_chat(session_id: str, role: str, user_text: str, answer: str,
              audit_id: str = "", channel: str = "") -> None:
    if not enabled():
        return
    now = time.time()
    try:
        with _connect() as conn:
            conn.executemany(
                "INSERT INTO chat_messages(session_id,role,content,audit_id,channel,created_at) "
                "VALUES(?,?,?,?,?,?)",
                [(session_id, "user", user_text, "", "", now),
                 (session_id, "assistant", answer, audit_id, channel, now + 1e-6)],
            )
    except Exception:
        pass


def chat_history(session_id: str, limit: int = 12) -> list[dict[str, str]]:
    if not enabled():
        return []
    try:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT role,content FROM chat_messages WHERE session_id=? "
                "ORDER BY id DESC LIMIT ?", (session_id, limit)
            ).fetchall()
        return [{"role": r[0], "content": r[1]} for r in reversed(rows)]
    except Exception:
        return []


# ---------------------------------------------------------------- 限流计数
def add_event(bucket: str, ip: str) -> None:
    if not enabled():
        return
    try:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO rate_events(bucket,ip,created_at) VALUES(?,?,?)",
                (bucket, ip, time.time()),
            )
    except Exception:
        pass


def count_events(bucket: str, ip: str, window_s: float) -> int:
    if not enabled():
        return 0
    try:
        with _connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM rate_events WHERE bucket=? AND ip=? AND created_at>=?",
                (bucket, ip, time.time() - window_s),
            ).fetchone()
        return int(row[0])
    except Exception:
        return 0


def count_events_today(bucket: str) -> int:
    if not enabled():
        return 0
    try:
        t = time.localtime()
        midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
        with _connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM rate_events WHERE bucket=? AND created_at>=?",
                (bucket, midnight),
            ).fetchone()
        return int(row[0])
    except Exception:
        return 0


def stats() -> dict[str, Any]:
    if not enabled():
        return {"enabled": False}
    try:
        with _connect() as conn:
            out = {"enabled": True, "path": db_path()}
            for table in ("audits", "chat_messages", "rate_events"):
                out[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return out
    except Exception as e:
        return {"enabled": True, "error": str(e)}
