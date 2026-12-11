"""Accounts, sign-in, sessions, organisations, roles and invites."""
import base64
import hashlib
import hmac
import re
import secrets
import struct
import time

from . import Refused, audit, mail

EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s]{1,180}\.[^@\s.]{2,24}")
ROLES = ("owner", "staff", "client")        # a client is an outside person tied to one record (scope_id) of the practice
_DUMMY_SALT = b"\x00" * 16


def hash_password(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def check_new_password(cfg, email, password):
    password = str(password or "")
    floor = cfg.get("password_min_length", 10)
    if len(password) < floor or len(password) > 200 or password.lower() == email:
        raise Refused(400, "weak_password", f"Use a password of at least {floor} characters that is not your email address.")
    return password


# ---- one-time codes sent by email
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def issue_code(db, kind, user_id, minutes):
    code = "".join(secrets.choice(ALPHABET) for _ in range(8))
    db.execute("INSERT OR REPLACE INTO codes(kind, user_id, code_hash, expires, tries) VALUES(?,?,?,?,0)", (kind, user_id, _digest(code), time.time() + minutes * 60))
    return code


def use_code(db, kind, user_id, code):
    """True once, for the right code, before it expires. Five wrong tries burn the code."""
    row = db.execute("SELECT * FROM codes WHERE kind=? AND user_id=?", (kind, user_id)).fetchone()
    if not row or row["expires"] < time.time():
        return False
    if not hmac.compare_digest(row["code_hash"], _digest(str(code or "").strip().upper())):
        if row["tries"] >= 4:
            db.execute("DELETE FROM codes WHERE kind=? AND user_id=?", (kind, user_id))
        else:
            db.execute("UPDATE codes SET tries=tries+1 WHERE kind=? AND user_id=?", (kind, user_id))
        return False
    db.execute("DELETE FROM codes WHERE kind=? AND user_id=?", (kind, user_id))
    return True


def _throttle(db, cfg, key, limit):
    now = time.time()
    db.execute("DELETE FROM attempts WHERE at<?", (now - cfg.get("signin_window_minutes", 15) * 60,))
    if db.execute("SELECT COUNT(*) FROM attempts WHERE key=?", (key,)).fetchone()[0] >= limit:
        raise Refused(429, "too_many_attempts", "Too many requests. Wait a few minutes and try again.")
    db.execute("INSERT INTO attempts(key, at) VALUES(?,?)", (key, now))


def send_verification(db, cfg, user_id, email):
    _throttle(db, cfg, "verify:" + email, 4)
    code = issue_code(db, "verify", user_id, 60)
    mail.send(db, cfg, email, "Confirm your email address", f"Your confirmation code is: {code}\n\nIt works once, for one hour.")


def verify_email(db, sess, code):
    if not use_code(db, "verify", sess["user_id"], code):
        raise Refused(400, "bad_code", "That code is wrong or has expired. Ask for a new one.")
    db.execute("UPDATE users SET verified=1 WHERE id=?", (sess["user_id"],))
    audit.log(db, sess["org_id"], sess["user_id"], "email_confirmed")


def request_reset(db, cfg, email):
    """Always answers the same, whether or not the address has an account."""
    email = str(email or "").strip().lower()[:254]
    if not mail.on(cfg):
        raise Refused(400, "email_off", "Email is not set up on this server, so passwords cannot be reset by email. Ask the practice owner or the operator.")
    _throttle(db, cfg, "reset:" + email, 3)
    user = db.execute("SELECT id, org_id FROM users WHERE email=?", (email,)).fetchone()
    if user:
        code = issue_code(db, "reset", user["id"], 30)
        mail.send(db, cfg, email, "Reset your password", f"Your password reset code is: {code}\n\nIt works once, for 30 minutes. If you did not ask for it, ignore this email.")
        audit.log(db, user["org_id"], user["id"], "password_reset_requested")


def confirm_reset(db, cfg, email, code, password):
    email = str(email or "").strip().lower()[:254]
    password = check_new_password(cfg, email, password)
    user = db.execute("SELECT id, org_id FROM users WHERE email=?", (email,)).fetchone()
    if not user or not use_code(db, "reset", user["id"], code):
        raise Refused(400, "bad_code", "That code is wrong or has expired. Ask for a new one.")
    set_password(db, user["id"], password)
    db.execute("DELETE FROM attempts WHERE key=?", (email,))
    audit.log(db, user["org_id"], user["id"], "password_reset")


def set_password(db, user_id, password, keep_token=None):
    salt = secrets.token_bytes(16)
    db.execute("UPDATE users SET pw=?, salt=? WHERE id=?", (hash_password(password, salt), salt, user_id))
    db.execute("DELETE FROM sessions WHERE user_id=? AND token_hash!=?", (user_id, _digest(keep_token or "")))


def change_password(db, cfg, sess, token, current, new):
    if not check_password(db, sess["user_id"], current):
        raise Refused(403, "bad_credentials", "The current password is wrong.")
    set_password(db, sess["user_id"], check_new_password(cfg, sess["email"], new), keep_token=token)
    audit.log(db, sess["org_id"], sess["user_id"], "password_changed")


# ---- two-step sign-in: time-based codes from an authenticator app (RFC 6238), plus one-use recovery codes
def totp(secret, counter):
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1000000:06d}"


def totp_now(secret, at=None):
    return totp(secret, int((at or time.time()) // 30))


def _check_second_step(db, user, code):
    code = re.sub(r"[\s-]", "", str(code or "")).upper()
    now = int(time.time() // 30)
    for counter in (now - 1, now, now + 1):
        if counter > user["totp_last"] and hmac.compare_digest(totp(user["totp_secret"], counter), code):
            db.execute("UPDATE users SET totp_last=? WHERE id=?", (counter, user["id"]))
            return True
    done = db.execute("UPDATE recovery SET used=1 WHERE user_id=? AND code_hash=? AND used=0", (user["id"], _digest(code))).rowcount
    return bool(done)


def two_step_setup(db, sess):
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    db.execute("UPDATE users SET totp_secret=?, totp_on=0 WHERE id=?", (secret, sess["user_id"]))
    return {"secret": secret, "uri": f"otpauth://totp/{sess['org_name']}:{sess['email']}?secret={secret}&issuer={sess['org_name']}".replace(" ", "%20")}


def two_step_enable(db, sess, code):
    user = db.execute("SELECT * FROM users WHERE id=?", (sess["user_id"],)).fetchone()
    if not user["totp_secret"] or not _check_second_step(db, user, code):
        raise Refused(400, "bad_code", "That code is wrong. Check the time on your phone and try the next code.")
    codes = ["".join(secrets.choice(ALPHABET) for _ in range(10)) for _ in range(8)]
    db.execute("DELETE FROM recovery WHERE user_id=?", (user["id"],))
    db.executemany("INSERT INTO recovery(user_id, code_hash) VALUES(?,?)", [(user["id"], _digest(c)) for c in codes])
    db.execute("UPDATE users SET totp_on=1 WHERE id=?", (user["id"],))
    audit.log(db, sess["org_id"], sess["user_id"], "two_step_on")
    return codes


def two_step_disable(db, sess, password, code):
    user = db.execute("SELECT * FROM users WHERE id=?", (sess["user_id"],)).fetchone()
    if not check_password(db, user["id"], password) or not (user["totp_on"] and _check_second_step(db, user, code)):
        raise Refused(403, "bad_credentials", "The password or the code is wrong.")
    db.execute("UPDATE users SET totp_on=0, totp_secret=NULL WHERE id=?", (user["id"],))
    db.execute("DELETE FROM recovery WHERE user_id=?", (user["id"],))
    audit.log(db, sess["org_id"], sess["user_id"], "two_step_off")


def _clean(text, limit, what):
    text = " ".join(str(text or "").split())
    if not text or len(text) > limit:
        raise Refused(400, "bad_" + what, f"Give a {what.replace('_', ' ')} of 1 to {limit} characters.")
    return text


def sign_up(db, cfg, email, password, name, practice=None, invite=None):
    email = str(email or "").strip().lower()
    if not EMAIL.fullmatch(email) or len(email) > 254:
        raise Refused(400, "bad_email", "Give a valid email address.")
    password = check_new_password(cfg, email, password)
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
            org_id, role, scope_id = row["org_id"], row["role"], row["scope_id"]
        else:
            scope_id = None
            days = cfg.get("plans", {}).get("trial", {}).get("days")
            org_id = db.execute("INSERT INTO orgs(name, created, trial_ends) VALUES(?,?,?)", (_clean(practice, 120, "practice_name"), now, now + days * 86400 if days else None)).lastrowid
            role = "owner"
        must_verify = mail.on(cfg) and cfg.get("email", {}).get("verify", True)
        user_id = db.execute("INSERT INTO users(email, name, pw, salt, org_id, role, created, verified, scope_id) VALUES(?,?,?,?,?,?,?,?,?)",
                             (email, name, pw, salt, org_id, role, now, 0 if must_verify else 1, scope_id)).lastrowid
        if invite:
            db.execute("UPDATE invites SET used_by=? WHERE code_hash=?", (user_id, _digest(str(invite))))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    audit.log(db, org_id, user_id, "account_created", {"role": role, "invited": bool(invite)})
    if role == "client":
        mail.send(db, cfg, email, "Your account is ready", f"Hello {name},\n\nYou can now sign in to see what your accountant needs from you, send documents from your phone or computer, "
                  "and approve your accounts when they are ready.\n\nTurn on two-step sign-in on the Account screen to keep your records safe.")
    if not invite:
        mail.send(db, cfg, email, "Welcome", f"Hello {name},\n\nYour practice account is ready. Three things to do first:\n1. Add a client, or load the sample company.\n2. Upload their documents.\n"
                  "3. Read the checks and approve the pack.\n\nThe Account screen has help, and a form that reaches us.")
    if must_verify:
        send_verification(db, cfg, user_id, email)
    return user_id


def sign_in(db, cfg, email, password, code=None):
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
    if user["totp_on"]:
        if not str(code or "").strip():
            raise Refused(401, "second_step", "Enter the 6-digit code from your authenticator app.")
        if not _check_second_step(db, user, code):
            db.execute("INSERT INTO attempts(key, at) VALUES(?,?)", (email, now))
            audit.log(db, user["org_id"], user["id"], "sign_in_failed", {"step": 2})
            raise Refused(401, "bad_code", "That code is wrong. Try the next one, or use a recovery code.")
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
    row = db.execute("SELECT s.csrf, s.expires, u.id AS user_id, u.email, u.name, u.role, u.org_id, u.verified, u.totp_on, u.scope_id, u.operator, o.name AS org_name, o.plan, o.accent, o.trial_ends "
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


def rename_org(db, sess, name):
    name = _clean(name, 120, "practice_name")
    db.execute("UPDATE orgs SET name=? WHERE id=?", (name, sess["org_id"]))
    audit.log(db, sess["org_id"], sess["user_id"], "practice_renamed", {"name": name})
    return name


def _luminance(hex_colour):
    channel = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(int(hex_colour[i:i + 2], 16) / 255) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def set_accent(db, sess, colour):
    """The practice's own colour for buttons and links. Refused unless white text on it stays easy to read."""
    colour = str(colour or "").strip().lower()
    if colour == "":
        db.execute("UPDATE orgs SET accent=NULL WHERE id=?", (sess["org_id"],))
        return None
    if not re.fullmatch(r"#[0-9a-f]{6}", colour):
        raise Refused(400, "bad_colour", "Give the colour as # and six letters or digits, like #0b6b57.")
    contrast = 1.05 / (_luminance(colour) + 0.05)
    if contrast < 5.5:
        raise Refused(400, "bad_colour", f"That colour is too light: white text on it would be hard to read (contrast {contrast:.1f}, 5.5 needed). Pick a darker one.")
    db.execute("UPDATE orgs SET accent=? WHERE id=?", (colour, sess["org_id"]))
    audit.log(db, sess["org_id"], sess["user_id"], "practice_colour_changed", {"colour": colour})
    return colour


def create_invite(db, sess, role="staff", days=7, scope_id=None):
    if role not in ROLES or (role == "client") != (scope_id is not None):
        raise Refused(400, "bad_role", "Choose owner or staff.")
    code = secrets.token_urlsafe(9)
    db.execute("INSERT INTO invites(code_hash, org_id, role, expires, scope_id) VALUES(?,?,?,?,?)",
               (_digest(code), sess["org_id"], role, time.time() + days * 86400, scope_id))
    audit.log(db, sess["org_id"], sess["user_id"], "invite_created", {"role": role})
    return code


def invite_details(db, code):
    """What an invite is for, shown to whoever holds the code before they sign up."""
    row = db.execute("SELECT i.role, i.scope_id, o.name FROM invites i JOIN orgs o ON o.id=i.org_id WHERE i.code_hash=? AND i.used_by IS NULL AND i.expires>?", (_digest(str(code)), time.time())).fetchone()
    if not row:
        raise Refused(404, "bad_invite", "This invite is not valid or has expired. Ask for a new one.")
    return dict(row)


def members(db, org_id):
    return [dict(r) for r in db.execute("SELECT id, email, name, role FROM users WHERE org_id=? AND role!='client' ORDER BY id", (org_id,))]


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
