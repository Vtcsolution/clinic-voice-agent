"""A small SQLite store: the demo clinic's appointments and the calls the agent took.

For a real clinic the appointments table is replaced by their own booking system
(see booking.py); the calls table stays.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS appointments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_name  TEXT NOT NULL,
    phone         TEXT NOT NULL,
    day           TEXT NOT NULL,           -- YYYY-MM-DD, clinic time
    time          TEXT NOT NULL,           -- HH:MM, 24 hour, clinic time
    reason        TEXT NOT NULL DEFAULT '',
    new_patient   INTEGER NOT NULL DEFAULT 0,
    status        TEXT NOT NULL DEFAULT 'booked',   -- booked | cancelled
    call_id       TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
-- one patient per slot: the second booking of a taken slot fails
CREATE UNIQUE INDEX IF NOT EXISTS one_per_slot ON appointments (day, time) WHERE status = 'booked';

CREATE TABLE IF NOT EXISTS calls (
    call_id        TEXT PRIMARY KEY,
    call_type      TEXT,
    from_number    TEXT,
    started_at     TEXT,
    ended_at       TEXT,
    duration_sec   INTEGER,
    ended_because  TEXT,
    transcript     TEXT,
    summary        TEXT,
    sentiment      TEXT,
    lead_status    TEXT,                   -- hot | follow_up | cold
    caller_name    TEXT,
    call_reason    TEXT,
    booked         INTEGER,
    follow_up_note TEXT,
    recording_url  TEXT,
    updated_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

-- someone the front desk must call back: made from a call, or added by hand
CREATE TABLE IF NOT EXISTS followups (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id     TEXT UNIQUE,             -- one per call; empty when added by hand
    name        TEXT NOT NULL DEFAULT '',
    phone       TEXT NOT NULL DEFAULT '',
    note        TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'open',   -- open | done
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    done_at     TEXT
);
"""

# columns added after the first version: (table, column, definition)
ADDED = [
    ("appointments", "reminder_status", "TEXT NOT NULL DEFAULT ''"),  # '' | sent | confirmed
    ("appointments", "reminder_at", "TEXT"),
    ("calls", "caller_phone", "TEXT"),
]


def _add_columns(con) -> None:
    for table, column, definition in ADDED:
        if column not in {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


@contextmanager
def connect():
    path = Path(settings().db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        _add_columns(con)
        yield con
        con.commit()
    finally:
        con.close()
