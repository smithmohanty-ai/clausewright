"""Job ledger in SQLite: one job per run, one row per document, subtask and field."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    mode        TEXT NOT NULL,
    corpus      TEXT NOT NULL,
    started_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    job_id      INTEGER NOT NULL REFERENCES jobs(job_id),
    doc_id      TEXT NOT NULL,
    doc_type    TEXT,
    status      TEXT NOT NULL,
    tokens_in   INTEGER NOT NULL DEFAULT 0,
    tokens_out  INTEGER NOT NULL DEFAULT 0,
    cost_usd    REAL NOT NULL DEFAULT 0,
    ms          REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (job_id, doc_id)
);
CREATE TABLE IF NOT EXISTS subtasks (
    subtask_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id      INTEGER NOT NULL,
    doc_id      TEXT NOT NULL,
    step        TEXT NOT NULL,
    specialist  TEXT,
    pass        TEXT NOT NULL,
    target      TEXT NOT NULL,
    detail      TEXT,
    tokens_in   INTEGER NOT NULL DEFAULT 0,
    tokens_out  INTEGER NOT NULL DEFAULT 0,
    cost_usd    REAL NOT NULL DEFAULT 0,
    ms          REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS fields (
    job_id      INTEGER NOT NULL,
    doc_id      TEXT NOT NULL,
    field       TEXT NOT NULL,
    value_json  TEXT,
    status      TEXT NOT NULL,
    confidence  REAL,
    clause_id   TEXT,
    flag_reason TEXT,
    PRIMARY KEY (job_id, doc_id, field)
);
"""


class Ledger:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def start_job(self, mode: str, corpus: str, started_at: str) -> int:
        cur = self.db.execute(
            "INSERT INTO jobs (mode, corpus, started_at) VALUES (?, ?, ?)",
            (mode, corpus, started_at),
        )
        self.db.commit()
        return int(cur.lastrowid)

    def subtask(self, job_id: int, doc_id: str, **row) -> None:
        self.db.execute(
            "INSERT INTO subtasks (job_id, doc_id, step, specialist, pass, target, detail,"
            " tokens_in, tokens_out, cost_usd, ms) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                job_id,
                doc_id,
                row["step"],
                row.get("specialist"),
                row["pass_"],
                row["target"],
                row.get("detail"),
                row.get("tokens_in", 0),
                row.get("tokens_out", 0),
                row.get("cost_usd", 0.0),
                row.get("ms", 0.0),
            ),
        )

    def field(self, job_id: int, doc_id: str, name: str, result) -> None:
        self.db.execute(
            "INSERT INTO fields VALUES (?,?,?,?,?,?,?,?)",
            (
                job_id,
                doc_id,
                name,
                json.dumps(result.value),
                result.status,
                result.confidence,
                result.clause_id,
                result.flag_reason,
            ),
        )

    def document(self, job_id: int, doc_id: str, **row) -> None:
        self.db.execute(
            "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?)",
            (
                job_id,
                doc_id,
                row.get("doc_type"),
                row["status"],
                row["tokens_in"],
                row["tokens_out"],
                row["cost_usd"],
                row["ms"],
            ),
        )
        self.db.commit()

    def latest_job(self, mode: str | None = None) -> int | None:
        q = "SELECT MAX(job_id) FROM jobs" + (" WHERE mode = ?" if mode else "")
        row = self.db.execute(q, (mode,) if mode else ()).fetchone()
        return row[0]

    def trail(self, job_id: int, doc_id: str) -> tuple[list[sqlite3.Row], list[sqlite3.Row]]:
        subs = self.db.execute(
            "SELECT * FROM subtasks WHERE job_id = ? AND doc_id = ? ORDER BY subtask_id",
            (job_id, doc_id),
        ).fetchall()
        fields = self.db.execute(
            "SELECT * FROM fields WHERE job_id = ? AND doc_id = ? ORDER BY rowid",
            (job_id, doc_id),
        ).fetchall()
        return subs, fields
