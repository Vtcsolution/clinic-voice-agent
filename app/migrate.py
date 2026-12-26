"""Small, safe schema updates: columns added after a table already exists on the server.

create_all() makes new tables, but never changes an old one. A column added to a
model later goes in ADDED as well, so servers that already have the table get it.
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

# (table, column, SQL type and default)
ADDED: list[tuple[str, str, str]] = [
    ("companies", "brief", "TEXT DEFAULT ''"),
    ("companies", "panels", "JSON"),
    ("appointments", "approval", "VARCHAR(12) DEFAULT ''"),
    ("prospects", "email_opens", "INTEGER DEFAULT 0"),
    ("prospects", "email_opened_at", "TIMESTAMP WITH TIME ZONE"),
    ("prospects", "send_at", "TIMESTAMP WITH TIME ZONE"),
    ("prospects", "queued_subject", "VARCHAR(200) DEFAULT ''"),
    ("prospects", "queued_html", "TEXT DEFAULT ''"),
    ("broadcasts", "channel", "VARCHAR(10) DEFAULT 'whatsapp'"),
    ("broadcasts", "subject", "VARCHAR(200) DEFAULT ''"),
    ("broadcasts", "body", "TEXT DEFAULT ''"),
    ("broadcasts", "opens", "INTEGER DEFAULT 0"),
    ("broadcasts", "send_at", "TIMESTAMP WITH TIME ZONE"),
    ("broadcast_sends", "opened", "BOOLEAN DEFAULT FALSE"),
    ("companies", "chosen_plan", "VARCHAR(20) DEFAULT ''"),
    ("companies", "chosen_at", "TIMESTAMP WITH TIME ZONE"),
    ("companies", "live_at", "TIMESTAMP WITH TIME ZONE"),
    ("companies", "site_seen_at", "TIMESTAMP WITH TIME ZONE"),
    ("companies", "theme", "JSON"),
    ("companies", "billing", "JSON"),
    ("companies", "ai", "JSON"),
    ("companies", "ai_key", "TEXT DEFAULT ''"),
    ("companies", "smtp", "JSON"),
    ("companies", "smtp_password", "TEXT DEFAULT ''"),
    ("companies", "checks", "JSON"),
    ("companies", "social", "JSON"),
    ("companies", "social_keys", "TEXT DEFAULT ''"),
]


def upgrade(eng: Engine) -> None:
    if not ADDED:
        return
    have = inspect(eng)
    with eng.begin() as con:
        for table, column, definition in ADDED:
            if table in have.get_table_names() and column not in {c["name"] for c in have.get_columns(table)}:
                con.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {definition}"))
