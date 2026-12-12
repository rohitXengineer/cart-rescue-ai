"""PostgreSQL support for the fixed, parameterized audit queries."""
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


class AuditConnection(psycopg.Connection):
    def execute(self, query, params=None, **kwargs):
        # Audit queries only use question marks as positional placeholders.
        query = query.replace("?", "%s").replace(
            "timestamp >= datetime('now', '-7 days')",
            "timestamp::timestamptz >= CURRENT_TIMESTAMP - INTERVAL '7 days'",
        )
        return super().execute(query, params, **kwargs)


def connect(url):
    return AuditConnection.connect(url, row_factory=dict_row, connect_timeout=5)


def migrate(conn):
    conn.execute("SELECT pg_advisory_xact_lock(810274)")
    conn.execute("CREATE TABLE IF NOT EXISTS cart_migrations (name TEXT PRIMARY KEY)")
    known = {row["name"] for row in conn.execute("SELECT name FROM cart_migrations")}
    for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
        if path.name not in known:
            conn.execute(path.read_text(encoding="utf8"))
            conn.execute("INSERT INTO cart_migrations VALUES (?)", (path.name,))
