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
]


def upgrade(eng: Engine) -> None:
    if not ADDED:
        return
    have = inspect(eng)
    with eng.begin() as con:
        for table, column, definition in ADDED:
            if table in have.get_table_names() and column not in {c["name"] for c in have.get_columns(table)}:
                con.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {definition}"))
