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


def https_and_mail():
    import socket, socketserver, ssl, subprocess, threading, urllib.request
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        # -- HTTPS with a certificate made for this test; the client checks it properly against that certificate
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(tmp / "key.pem"), "-out", str(tmp / "cert.pem"), "-days", "1",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"], check=True, capture_output=True)
        app = server.make_app(tmp / "tls.db")
        httpd = app.server("127.0.0.1", 0, str(tmp / "cert.pem"), str(tmp / "key.pem"))
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(tmp / "cert.pem"))))
        with opener.open(f"https://localhost:{port}/api/health", timeout=10) as r:
            check("https_served_and_certificate_checked", r.status == 200 and json.loads(r.read()) == {"ok": True})
            check("https_sets_strict_transport", "max-age" in (r.headers.get("Strict-Transport-Security") or ""))
        body = json.dumps({"email": "tls@example.com", "password": "tls long passphrase", "name": "T", "practice": "T"}).encode()
        with opener.open(urllib.request.Request(f"https://localhost:{port}/api/signup", data=body, headers={"Content-Type": "application/json"}), timeout=10) as r:
            check("https_cookie_is_secure", "; Secure" in r.headers["Set-Cookie"])
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://localhost:{port}/api/health", timeout=5); plain = True
        except Exception:
            plain = False
        check("plain_http_refused_on_the_https_port", not plain)
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ssl.create_default_context())).open(f"https://localhost:{port}/api/health", timeout=5); trusted = True
        except Exception:
            trusted = False
        check("unknown_certificate_not_trusted_by_default", not trusted)
        httpd.shutdown()

        # -- real SMTP conversation with a stand-in mail server on this machine
        got = []

        class Sink(socketserver.StreamRequestHandler):
            def handle(self):
                self.wfile.write(b"220 sink\r\n")
                data = False
                lines = []
                for raw in self.rfile:
                    line = raw.decode(errors="replace").rstrip("\r\n")
                    if data:
                        if line == ".":
                            data = False; got.append("\n".join(lines)); self.wfile.write(b"250 ok\r\n")
                        else:
                            lines.append(line)
                    elif line.upper().startswith("DATA"):
                        data = True; self.wfile.write(b"354 go\r\n")
                    elif line.upper().startswith("QUIT"):
                        self.wfile.write(b"221 bye\r\n"); return
                    else:
                        self.wfile.write(b"250 ok\r\n")

        sink = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Sink)
        threading.Thread(target=sink.serve_forever, daemon=True).start()
        cfg = {**server.CFG, "email": {"backend": "smtp", "verify": True, "from": "no-reply@example.com", "smtp": {"host": "127.0.0.1", "port": sink.server_address[1], "starttls": False}}}
        app = server.make_app(tmp / "mail.db", cfg=cfg)
        status, headers, data = app.handle("POST", "/api/signup", {"Content-Type": "application/json"}, json.dumps({"email": "pat@example.com", "password": "pat long passphrase", "name": "Pat", "practice": "Pat & Co"}).encode(), "x")
        me, sid = json.loads(data), headers["Set-Cookie"].split(";")[0]
        check("signup_waits_for_email_confirmation", status == 201 and me["verified"] is False)
        sent = next((g for g in got if "code is: " in g), "")
        code = sent.split("code is: ")[1].split()[0] if sent else ""
        check("confirmation_email_really_sent", len(code) == 8 and "To: pat@example.com" in sent and "From: no-reply@example.com" in sent)
        check("welcome_email_sent_to_a_new_practice", any("Your practice account is ready" in g for g in got))
        raw = sqlite3.connect(tmp / "mail.db")
        check("sent_codes_not_kept_in_the_outbox", raw.execute("SELECT sent, body FROM outbox").fetchall() == [(1, ""), (1, "")] and code not in str(raw.execute("SELECT * FROM codes").fetchall()))
        status, _, data = app.handle("POST", "/api/verify", {"Content-Type": "application/json", "Cookie": sid, "X-CSRF": me["csrf"]}, json.dumps({"code": code}).encode(), "x")
        check("code_from_the_email_confirms_the_address", status == 200 and json.loads(data)["verified"] is True)
        sink.shutdown()
        down = {**cfg, "email": {**cfg["email"], "smtp": {"host": "127.0.0.1", "port": 1, "starttls": False}}}
        app = server.make_app(tmp / "down.db", cfg=down)
        status, _, _ = app.handle("POST", "/api/signup", {"Content-Type": "application/json"}, json.dumps({"email": "q@example.com", "password": "q long passphrase", "name": "Q", "practice": "Q"}).encode(), "x")
        check("mail_server_down_does_not_break_signup", status == 201 and sqlite3.connect(tmp / "down.db").execute("SELECT sent FROM outbox").fetchall() == [(0,), (0,)])

        # -- a database made before these features gets the new columns
        old = sqlite3.connect(tmp / "old.db")
        old.executescript("CREATE TABLE orgs(id INTEGER PRIMARY KEY, name TEXT NOT NULL, plan TEXT NOT NULL DEFAULT 'trial', created REAL NOT NULL);"
                          "CREATE TABLE users(id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL, pw BLOB NOT NULL, salt BLOB NOT NULL, org_id INTEGER NOT NULL, role TEXT NOT NULL, created REAL NOT NULL);"
                          "INSERT INTO orgs VALUES(1,'Old',  'trial', 0); INSERT INTO users VALUES(1,'old@example.com','Old',x'00',x'00',1,'owner',0);")
        old.commit(); old.close()
        server.make_app(tmp / "old.db")
        row = sqlite3.connect(tmp / "old.db").execute("SELECT verified, totp_on FROM users").fetchone()
        check("older_database_upgraded_in_place", row == (1, 0))
        # -- an older database with documents in it: what clients had sent is marked as theirs, once
        older = sqlite3.connect(tmp / "older.db")
        older.executescript("CREATE TABLE orgs(id INTEGER PRIMARY KEY, name TEXT NOT NULL, plan TEXT NOT NULL DEFAULT 'trial', created REAL NOT NULL);"
                            "CREATE TABLE users(id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL, pw BLOB NOT NULL, salt BLOB NOT NULL, org_id INTEGER NOT NULL, role TEXT NOT NULL, created REAL NOT NULL);"
                            "CREATE TABLE companies(id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, name TEXT NOT NULL, period_from TEXT NOT NULL, period_to TEXT NOT NULL, settings TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);"
                            "CREATE TABLE documents(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL, name TEXT NOT NULL, sha256 TEXT NOT NULL, size INTEGER NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL, issues TEXT NOT NULL, parsed TEXT, data BLOB, uploaded_by INTEGER, at REAL NOT NULL);"
                            "INSERT INTO orgs VALUES(1,'Old','trial',0); INSERT INTO users VALUES(1,'staff@example.com','S',x'00',x'00',1,'owner',0); INSERT INTO users VALUES(2,'client@example.com','C',x'00',x'00',1,'client',0);"
                            "INSERT INTO companies VALUES(1,1,'C Ltd','2025-04-01','2026-03-31','{}',0,0);"
                            "INSERT INTO documents VALUES(1,1,'by-staff.csv','',1,'bank','accepted','[]',NULL,NULL,1,0); INSERT INTO documents VALUES(2,1,'by-client.csv','',1,'bank','accepted','[]',NULL,NULL,2,0);")
        older.commit(); older.close()
        server.make_app(tmp / "older.db")
        marks = sqlite3.connect(tmp / "older.db").execute("SELECT name, from_client FROM documents ORDER BY id").fetchall()
        check("older_documents_marked_as_sent_by_client", marks == [("by-staff.csv", 0), ("by-client.csv", 1)], f"got={marks}")
        again = sqlite3.connect(tmp / "older.db"); again.execute("UPDATE documents SET from_client=0 WHERE id=2"); again.commit(); again.close()
        server.make_app(tmp / "older.db")
        check("marking_runs_once_only", sqlite3.connect(tmp / "older.db").execute("SELECT from_client FROM documents WHERE id=2").fetchone()[0] == 0)

        # -- behind a proxy: limits follow the visitor, and a visitor cannot choose their own address
        import email.message
        def heads(*values):
            m = email.message.Message()
            for v in values:
                m["X-Forwarded-For"] = v
            return m
        direct, one, two = server.make_app(tmp / "p0.db"), server.make_app(tmp / "p1.db", proxy_hops=1), server.make_app(tmp / "p2.db", proxy_hops=2)
        check("served_directly_ignores_the_header", direct.visitor("10.0.0.1", heads("6.6.6.6")) == "10.0.0.1")
        check("one_proxy_takes_the_last_entry", one.visitor("10.0.0.1", heads("6.6.6.6, 7.7.7.7")) == "7.7.7.7" and one.visitor("10.0.0.1", heads("6.6.6.6", "7.7.7.7")) == "7.7.7.7")
        check("two_proxies_take_the_one_before_last", two.visitor("10.0.0.1", heads("6.6.6.6, 7.7.7.7, 10.0.0.9")) == "7.7.7.7")
        check("missing_short_or_nonsense_header_falls_back", one.visitor("10.0.0.1", heads()) == "10.0.0.1" and two.visitor("10.0.0.1", heads("7.7.7.7")) == "10.0.0.1"
              and one.visitor("10.0.0.1", heads("not an address")) == "10.0.0.1" and one.visitor("10.0.0.1", heads("7.7.7.7, " + "x" * 5000)) == "10.0.0.1")
        check("ipv6_is_read", one.visitor("10.0.0.1", heads("2001:db8::1")) == "2001:db8::1")
        limited = server.make_app(tmp / "wire.db", cfg={**server.CFG, "requests_per_minute": 5}, proxy_hops=1)
        httpd = limited.server("127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        plain = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def get(forwarded):
            req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}/api/health", headers={"X-Forwarded-For": forwarded})
            try:
                with plain.open(req, timeout=10) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code
        codes = [get("9.9.9.9") for _ in range(6)]
        check("over_the_wire_limit_follows_the_visitor", codes == [200] * 5 + [429] and get("8.8.8.8") == 200, f"got={codes}")
        check("typing_another_address_in_front_does_not_help", get("1.2.3.4, 9.9.9.9") == 429)
        httpd.shutdown()
        many = server.make_app(tmp / "many.db")
        for n in range(20500):
            many.hits[f"10.{n >> 16}.{(n >> 8) & 255}.{n & 255}"]
        many.limited("11.0.0.1")
        check("address_table_is_pruned", len(many.hits) < 100, f"size={len(many.hits)}")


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
        status, page_headers, page = app.handle("GET", "/app", {}, b"", "1.1.1.1")
        csp = page_headers.get("Content-Security-Policy", "")
        check("page_policy_blocks_other_scripts", "script-src 'nonce-" in csp and "unsafe-eval" not in csp and "default-src 'none'" in csp and "frame-ancestors 'none'" in csp)
        check("page_nonce_matches", csp.split("'nonce-")[1].split("'")[0] in page.decode() and "__NONCE__" not in page.decode())
        check("safe_headers", page_headers["X-Content-Type-Options"] == "nosniff" and page_headers["X-Frame-Options"] == "DENY" and page_headers["Cache-Control"] == "no-store")
        status, mh, body = app.handle("GET", "/manifest.webmanifest", {}, b"", "1.1.1.1")
        check("app_manifest_served", status == 200 and json.loads(body)["display"] == "standalone" and json.loads(body)["icons"][0]["src"] == "/icon.svg" and "worker-src 'self'" in csp)
        status, wh, body = app.handle("GET", "/sw.js", {}, b"", "1.1.1.1")
        check("offline_worker_served_as_script", status == 200 and wh["Content-Type"] == "text/javascript" and b"navigate" in body and app.handle("GET", "/icon.svg", {}, b"", "1.1.1.1")[0] == 200)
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
    https_and_mail()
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
