"""One SQLite file per product. Every request opens its own connection."""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS orgs(id INTEGER PRIMARY KEY, name TEXT NOT NULL, plan TEXT NOT NULL DEFAULT 'trial', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL,
  pw BLOB NOT NULL, salt BLOB NOT NULL, org_id INTEGER NOT NULL REFERENCES orgs(id) ON DELETE CASCADE, role TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  csrf TEXT NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS invites(code_hash TEXT PRIMARY KEY, org_id INTEGER NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
  role TEXT NOT NULL, expires REAL NOT NULL, used_by INTEGER);
CREATE TABLE IF NOT EXISTS codes(kind TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, code_hash TEXT NOT NULL,
  expires REAL NOT NULL, tries INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(kind, user_id));
CREATE TABLE IF NOT EXISTS recovery(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, code_hash TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, to_addr TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL, sent INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(key TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS attempts_key ON attempts(key, at);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, org_id INTEGER NOT NULL, user_id INTEGER,
  action TEXT NOT NULL, detail TEXT NOT NULL, prev TEXT NOT NULL, hash TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS audit_org ON audit(org_id, id);
"""


def connect(path):
    db = sqlite3.connect(str(path), timeout=30, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=30000")
    return db


ADDED = {"users": {"verified": "INTEGER NOT NULL DEFAULT 1", "totp_secret": "TEXT", "totp_on": "INTEGER NOT NULL DEFAULT 0", "totp_last": "INTEGER NOT NULL DEFAULT 0", "scope_id": "INTEGER", "operator": "INTEGER NOT NULL DEFAULT 0", "welcome_hidden": "INTEGER NOT NULL DEFAULT 0"},
         "invites": {"scope_id": "INTEGER"}, "orgs": {"accent": "TEXT", "trial_ends": "REAL", "onboarding_hidden": "INTEGER NOT NULL DEFAULT 0", "client_welcome": "TEXT"}}


def migrate(path, extra="", added=None):
    """Create what is missing. Columns added after the first release are added to older databases here."""
    db = connect(path)
    db.executescript(SCHEMA + extra)
    new = []
    wanted = {table: dict(columns) for table, columns in ADDED.items()}
    for table, columns in (added or {}).items():             # a product may add columns to a table the shell also extends
        wanted.setdefault(table, {}).update(columns)
    for table, columns in wanted.items():
        have = {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns.items():
            if name not in have:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
                new.append((table, name))
    db.close()
    return new
