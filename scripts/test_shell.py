#!/usr/bin/env python3
"""Checks on the product shell that the cases cannot reach from the outside: what is stored, headers, cookies, expiry, limits, tampering."""
import json
import pathlib
import sqlite3
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "apps" / "accountant"))
from lib.shell import Refused, audit, store, uploads  # noqa: E402
import server  # noqa: E402

bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"shell check={name} status={'pass' if ok else 'fail'} {detail}".rstrip())


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "t.db"
        app = server.make_app(path, cfg={**server.CFG, "requests_per_minute": 40, "session_hours": 1})
        post = lambda p, body, h=None, ip="1.1.1.1": app.handle("POST", p, {"Content-Type": "application/json", **(h or {})}, json.dumps(body).encode(), ip)
        status, headers, data = post("/api/signup", {"email": "kim@example.com", "password": "kim long passphrase", "name": "Kim", "practice": "Kim & Co"})
        me, cookie = json.loads(data), headers["Set-Cookie"]
        sid = cookie.split(";")[0]
        auth = {"Cookie": sid, "X-CSRF": me["csrf"]}
        check("cookie_is_http_only_and_same_site", "HttpOnly" in cookie and "SameSite=Strict" in cookie and "Secure" not in cookie)
        secure = server.make_app(pathlib.Path(tmp) / "s.db", secure_cookies=True)
        _, h2, _ = secure.handle("POST", "/api/signup", {"Content-Type": "application/json"}, json.dumps({"email": "a@example.com", "password": "a long passphrase", "name": "A", "practice": "A"}).encode(), "x")
        check("secure_cookie_when_asked", "; Secure" in h2["Set-Cookie"])
        raw = sqlite3.connect(path)
        dump = "\n".join(str(r) for t in ("users", "sessions", "invites") for r in raw.execute(f"SELECT * FROM {t}"))
        check("password_not_stored", "kim long passphrase" not in dump)
        check("session_token_not_stored", sid[4:] not in dump)
        status, page_headers, page = app.handle("GET", "/", {}, b"", "1.1.1.1")
        csp = page_headers.get("Content-Security-Policy", "")
        check("page_policy_blocks_other_scripts", "script-src 'nonce-" in csp and "unsafe-eval" not in csp and "default-src 'none'" in csp and "frame-ancestors 'none'" in csp)
        check("page_nonce_matches", csp.split("'nonce-")[1].split("'")[0] in page.decode() and "__NONCE__" not in page.decode())
        check("safe_headers", page_headers["X-Content-Type-Options"] == "nosniff" and page_headers["X-Frame-Options"] == "DENY" and page_headers["Cache-Control"] == "no-store")
        cid = json.loads(post("/api/sample", {}, auth)[2])["id"]
        db = store.connect(path)
        org = db.execute("SELECT org_id FROM users").fetchone()[0]
        check("audit_chain_intact", audit.verify(db, org) and db.execute("SELECT COUNT(*) FROM audit").fetchone()[0] >= 4)
        db.execute("UPDATE audit SET detail='{\"client\":999}' WHERE action='client_added'")
        check("audit_edit_detected", not audit.verify(db, org))
        db.execute("DELETE FROM audit WHERE action='client_added'")
        check("audit_removal_detected", not audit.verify(db, org))
        status, dl, body = app.handle("GET", f"/api/companies/{cid}/ledger.csv", {"Cookie": sid}, b"", "1.1.1.1")
        check("downloads_are_attachments", status == 200 and "attachment" in dl.get("Content-Disposition", "") and body.startswith(b"Date,Account"))
        db.execute("UPDATE sessions SET expires=?", (time.time() - 1,))
        status, _, _ = app.handle("GET", "/api/companies", {"Cookie": sid}, b"", "1.1.1.1")
        check("expired_session_refused", status == 401)
        db.close()
        codes = [app.handle("GET", "/api/health", {}, b"", "9.9.9.9")[0] for _ in range(45)]
        check("request_limit_per_address", codes.count(200) == 40 and codes[-1] == 429 and app.handle("GET", "/api/health", {}, b"", "8.8.8.8")[0] == 200)
    cfg = {**server.CFG["uploads"], "max_zip_entries": 3}
    import io, zipfile
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for n in range(5):
            z.writestr(f"f{n}.csv", "a,b\n1,2\n")
    try:
        list(uploads.expand("many.zip", buffer.getvalue(), cfg)); many = False
    except Refused as why:
        many = why.code == "too_many_files"
    check("zip_with_too_many_files_refused", many)
    check("file_names_cleaned", uploads.clean_name("..\\..\\C:\\x<y>.xml") == "x_y_.xml" and uploads.clean_name("") == "file" and "/" not in uploads.clean_name("a/b/../c.csv"))
    check("type_by_content_not_by_name", uploads.sniff(b"MZ\x90\x00\x03\x00") is None and uploads.sniff(b"  <Invoice/>") == "xml" and uploads.sniff(b"PK\x03\x04zzz") == "zip")
    print(f"shell status={'pass' if not bad else 'fail'} failed={bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
