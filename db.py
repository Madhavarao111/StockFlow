"""One connection per operation. Prices and totals are integer paise."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
URL = os.getenv("DATABASE_URL")
FILE = ROOT / "stockflow.db"
IST = timezone(timedelta(hours=5, minutes=30))
CONFLICT = (sqlite3.IntegrityError,)
if URL:
    import psycopg
    from psycopg.rows import dict_row
    CONFLICT += (psycopg.IntegrityError,)


def now():
    return datetime.now(IST).replace(tzinfo=None, microsecond=0)


class Store:
    def __init__(self, conn, store_id=None):
        self.conn = conn
        self.store_id = store_id

    def run(self, sql, args=()):
        return self.conn.execute(sql.replace("?", "%s") if URL else sql, args)

    def all(self, sql, args=()):
        return [dict(row) for row in self.run(sql, args)]

    def one(self, sql, args=()):
        row = self.run(sql, args).fetchone()
        return dict(row) if row else None

    def add(self, table, **fields):
        if table in {"users", "products", "orders", "contacts"}:
            if self.store_id is None:
                raise RuntimeError("Store required")
            fields["store_id"] = self.store_id
        # Only application-owned names are used as identifiers.
        columns = ",".join(fields)
        slots = ",".join("?" for _ in fields)
        return self.one(f"INSERT INTO {table}({columns}) VALUES({slots}) RETURNING id",
                        tuple(fields.values()))["id"]

    def log(self, actor, event, detail):
        self.add("activity", actor=actor, event=event, detail=detail, created=str(now()))


@contextmanager
def connect(write=False, store_id=None, migrating=False):
    if URL:
        with psycopg.connect(URL, row_factory=dict_row, prepare_threshold=None,
                             connect_timeout=10) as conn:
            yield Store(conn, store_id)
    else:
        if os.getenv("VERCEL"):
            raise RuntimeError("Set DATABASE_URL for persistent storage on Vercel.")
        conn = sqlite3.connect(FILE, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                conn.execute("PRAGMA foreign_keys=OFF" if migrating else "PRAGMA foreign_keys=ON")
                conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield Store(conn, store_id)
                if migrating and conn.execute("PRAGMA foreign_key_check").fetchone():
                    raise RuntimeError("Migration would break a database relationship.")
        finally:
            conn.close()


def migrate_legacy(db, statements):
    """Assign existing rows to the original store before allowing more owners."""
    if URL:
        legacy = db.one("""SELECT 1 FROM information_schema.columns
            WHERE table_schema=current_schema() AND table_name='users' AND column_name='shop'""")
    else:
        legacy = any(col["name"] == "shop" for col in db.all("PRAGMA table_info(users)"))
    if not legacy:
        return
    original = db.one("SELECT shop FROM users WHERE role='admin'")
    sid = db.add("stores", name=original["shop"]) if original else None
    db.run("DROP INDEX IF EXISTS one_owner")
    for table in ("users", "contacts", "products", "orders"):
        ddl = next(s for s in statements if s.startswith(f"CREATE TABLE IF NOT EXISTS {table}("))
        if URL:
            db.run(f"ALTER TABLE {table} ADD COLUMN store_id INTEGER REFERENCES stores")
            db.run(f"UPDATE {table} SET store_id=?", (sid,))
            db.run(f"ALTER TABLE {table} ALTER COLUMN store_id SET NOT NULL")
        else:
            # Rebuild inside one transaction to replace global SKU and barcode uniqueness.
            cols = ",".join(c["name"] for c in db.all(f"PRAGMA table_info({table})") if c["name"] != "shop")
            db.run(ddl.replace(f"IF NOT EXISTS {table}(", f"new_{table}(", 1))
            db.run(f"INSERT INTO new_{table} ({cols},store_id) SELECT {cols},? FROM {table}", (sid,))
            db.run(f"DROP TABLE {table}")
            db.run(f"ALTER TABLE new_{table} RENAME TO {table}")
    if URL:
        db.run("ALTER TABLE users DROP COLUMN shop")
        for col in ("sku", "barcode"):
            db.run(f"ALTER TABLE products DROP CONSTRAINT products_{col}_key")
            db.run(f"ALTER TABLE products ADD UNIQUE(store_id,{col})")


def initialize():
    schema = (ROOT / "schema.sql").read_text(encoding="utf-8")
    with connect(True, migrating=True) as db:
        if URL:
            db.run("SELECT pg_advisory_xact_lock(9071241)")
            schema = schema.replace(" id INTEGER PRIMARY KEY", " id SERIAL PRIMARY KEY")
        statements = [s.strip() for s in schema.split(";") if s.strip()]
        db.run(statements[0])  # stores
        migrate_legacy(db, statements)
        for stmt in statements[1:]:
            db.run(stmt)
