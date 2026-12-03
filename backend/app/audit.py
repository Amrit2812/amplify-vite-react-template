"""Append-only audit trail (SEBI RIA Regulations require advice records to be kept)."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("AUDIT_DB", Path(__file__).resolve().parent.parent / "audit.db"))


class AuditLog:
    def __init__(self, path: Path | str = DB_PATH):
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.execute("""CREATE TABLE IF NOT EXISTS audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, client_id TEXT NOT NULL,
            actor TEXT NOT NULL, event TEXT NOT NULL, payload TEXT)""")
        self.conn.commit()

    def log(self, client_id: str, event: str, payload: dict | None = None, actor: str = "system") -> None:
        self.conn.execute("INSERT INTO audit (ts, client_id, actor, event, payload) VALUES (?,?,?,?,?)",
                          (datetime.now(timezone.utc).isoformat(), client_id, actor, event,
                           json.dumps(payload or {}, default=str)))
        self.conn.commit()

    def history(self, client_id: str) -> list[dict]:
        rows = self.conn.execute("SELECT ts, actor, event, payload FROM audit WHERE client_id=? ORDER BY id",
                                 (client_id,)).fetchall()
        return [dict(ts=r[0], actor=r[1], event=r[2], payload=json.loads(r[3])) for r in rows]
