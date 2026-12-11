"""Accounts, sign-in, sessions, organisations, roles and invites."""
import hashlib
import hmac
import re
import secrets
import time

from . import Refused, audit

EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s]{1,180}\.[^@\s.]{2,24}")
ROLES = ("owner", "staff")
_DUMMY_SALT = b"\x00" * 16


def hash_password(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _clean(text, limit, what):
    text = " ".join(str(text or "").split())
    if not text or len(text) > limit:
        raise Refused(400, "bad_" + what, f"Give a {what.replace('_', ' ')} of 1 to {limit} characters.")
    return text


def sign_up(db, cfg, email, password, name, practice=None, invite=None):
    email = str(email or "").strip().lower()
    if not EMAIL.fullmatch(email) or len(email) > 254:
        raise Refused(400, "bad_email", "Give a valid email address.")
    password = str(password or "")
    floor = cfg.get("password_min_length", 10)
    if len(password) < floor or len(password) > 200 or password.lower() == email:
        raise Refused(400, "weak_password", f"Use a password of at least {floor} characters that is not your email address.")
    name = _clean(name, 80, "name")
    salt = secrets.token_bytes(16)
    pw = hash_password(password, salt)
    now = time.time()
    db.execute("BEGIN IMMEDIATE")
    try:
        if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise Refused(409, "email_taken", "An account with this email address already exists.")
        if invite:
            row = db.execute("SELECT * FROM invites WHERE code_hash=?", (_digest(str(invite)),)).fetchone()
            if not row or row["used_by"] is not None or row["expires"] < now:
                raise Refused(400, "bad_invite", "This invite code is not valid or has expired.")
            org_id, role = row["org_id"], row["role"]
        else:
            org_id = db.execute("INSERT INTO orgs(name, created) VALUES(?,?)", (_clean(practice, 120, "practice_name"), now)).lastrowid
            role = "owner"
        user_id = db.execute("INSERT INTO users(email, name, pw, salt, org_id, role, created) VALUES(?,?,?,?,?,?,?)",
                             (email, name, pw, salt, org_id, role, now)).lastrowid
        if invite:
            db.execute("UPDATE invites SET used_by=? WHERE code_hash=?", (user_id, _digest(str(invite))))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    audit.log(db, org_id, user_id, "account_created", {"role": role, "invited": bool(invite)})
    return user_id


def sign_in(db, cfg, email, password):
    email = str(email or "").strip().lower()[:254]
    now = time.time()
    window = cfg.get("signin_window_minutes", 15) * 60
    db.execute("DELETE FROM attempts WHERE at<?", (now - window,))
    if db.execute("SELECT COUNT(*) FROM attempts WHERE key=?", (email,)).fetchone()[0] >= cfg.get("signin_attempts", 5):
        raise Refused(429, "too_many_attempts", "Too many failed attempts. Wait a few minutes and try again.")
    user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    given = hash_password(str(password or "")[:200], user["salt"] if user else _DUMMY_SALT)
    if not user or not hmac.compare_digest(given, user["pw"]):
        db.execute("INSERT INTO attempts(key, at) VALUES(?,?)", (email, now))
        if user:
            audit.log(db, user["org_id"], user["id"], "sign_in_failed")
        raise Refused(401, "bad_credentials", "The email address or password is wrong.")
    db.execute("DELETE FROM attempts WHERE key=?", (email,))
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    db.execute("DELETE FROM sessions WHERE expires<?", (now,))
    db.execute("INSERT INTO sessions(token_hash, user_id, csrf, expires) VALUES(?,?,?,?)",
               (_digest(token), user["id"], csrf, now + cfg.get("session_hours", 12) * 3600))
    audit.log(db, user["org_id"], user["id"], "signed_in")
    return token


def session(db, token):
    if not token:
        return None
    row = db.execute("SELECT s.csrf, s.expires, u.id AS user_id, u.email, u.name, u.role, u.org_id, o.name AS org_name, o.plan "
                     "FROM sessions s JOIN users u ON u.id=s.user_id JOIN orgs o ON o.id=u.org_id WHERE s.token_hash=?",
                     (_digest(token),)).fetchone()
    if not row or row["expires"] < time.time():
        return None
    return dict(row)


def sign_out(db, token):
    db.execute("DELETE FROM sessions WHERE token_hash=?", (_digest(token or ""),))


def check_password(db, user_id, password):
    user = db.execute("SELECT pw, salt FROM users WHERE id=?", (user_id,)).fetchone()
    return bool(user) and hmac.compare_digest(hash_password(str(password or "")[:200], user["salt"]), user["pw"])


def create_invite(db, sess, role="staff", days=7):
    if role not in ROLES:
        raise Refused(400, "bad_role", "Choose owner or staff.")
    code = secrets.token_urlsafe(9)
    db.execute("INSERT INTO invites(code_hash, org_id, role, expires) VALUES(?,?,?,?)",
               (_digest(code), sess["org_id"], role, time.time() + days * 86400))
    audit.log(db, sess["org_id"], sess["user_id"], "invite_created", {"role": role})
    return code


def members(db, org_id):
    return [dict(r) for r in db.execute("SELECT id, email, name, role FROM users WHERE org_id=? ORDER BY id", (org_id,))]


def remove_member(db, sess, user_id):
    row = db.execute("SELECT id, role FROM users WHERE id=? AND org_id=?", (user_id, sess["org_id"])).fetchone()
    if not row:
        raise Refused(404, "not_found", "No such person in this practice.")
    if row["id"] == sess["user_id"]:
        raise Refused(400, "cannot_remove_self", "You cannot remove yourself. Delete the practice instead.")
    db.execute("DELETE FROM users WHERE id=?", (user_id,))
    audit.log(db, sess["org_id"], sess["user_id"], "member_removed", {"user": user_id})


def delete_org(db, sess, password):
    if not check_password(db, sess["user_id"], password):
        raise Refused(403, "bad_credentials", "The password is wrong.")
    db.execute("DELETE FROM audit WHERE org_id=?", (sess["org_id"],))
    db.execute("DELETE FROM orgs WHERE id=?", (sess["org_id"],))
