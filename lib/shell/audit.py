"""Append-only record of who did what. Each row carries a hash of the row before it, so a changed or removed row shows."""
import hashlib
import json
import time


def _hash(prev, at, org_id, user_id, action, detail):
    return hashlib.sha256(f"{prev}|{at!r}|{org_id}|{user_id}|{action}|{detail}".encode()).hexdigest()


def log(db, org_id, user_id, action, detail=None):
    text = json.dumps(detail or {}, sort_keys=True, separators=(",", ":"))
    at = time.time()
    db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute("SELECT hash FROM audit WHERE org_id=? ORDER BY id DESC LIMIT 1", (org_id,)).fetchone()
        prev = row["hash"] if row else ""
        db.execute("INSERT INTO audit(at, org_id, user_id, action, detail, prev, hash) VALUES(?,?,?,?,?,?,?)",
                   (at, org_id, user_id, action, text, prev, _hash(prev, at, org_id, user_id, action, text)))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise


def verify(db, org_id):
    prev = ""
    for r in db.execute("SELECT * FROM audit WHERE org_id=? ORDER BY id", (org_id,)):
        if r["prev"] != prev or r["hash"] != _hash(prev, r["at"], r["org_id"], r["user_id"], r["action"], r["detail"]):
            return False
        prev = r["hash"]
    return True


def recent(db, org_id, limit=100):
    rows = db.execute("SELECT a.at, a.action, a.detail, u.email FROM audit a LEFT JOIN users u ON u.id=a.user_id "
                      "WHERE a.org_id=? ORDER BY a.id DESC LIMIT ?", (org_id, limit)).fetchall()
    return [{"at": r["at"], "action": r["action"], "detail": json.loads(r["detail"]), "by": r["email"] or "removed user"} for r in rows]
