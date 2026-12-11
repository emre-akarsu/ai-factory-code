#!/usr/bin/env python3
"""The operator's tool against a live database: plan change lifts the limit, a reset code works once, a backup is whole."""
import json
import pathlib
import sqlite3
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "accountant"))
sys.path.insert(0, str(ROOT / "scripts"))
import server  # noqa: E402

bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"admin check={name} status={'pass' if ok else 'fail'} {detail}".rstrip())


def main():
    with tempfile.TemporaryDirectory() as tmp:
        db = str(pathlib.Path(tmp) / "app.db")
        app = server.make_app(db)

        def call(method, path, body, headers=None):
            status, out, data = app.handle(method, path, {"Content-Type": "application/json", **(headers or {})}, json.dumps(body).encode(), "x")
            return status, out, json.loads(data)

        run = lambda *a: subprocess.run([sys.executable, str(ROOT / "scripts" / "admin.py"), "--db", db, *a], capture_output=True, text=True)
        _, out, me = call("POST", "/api/signup", {"email": "op@example.com", "password": "op long passphrase", "name": "Op", "practice": "Operated & Co"})
        auth = {"Cookie": out["Set-Cookie"].split(";")[0], "X-CSRF": me["csrf"]}
        client = {"name": "C Ltd", "period_from": "2025-04-01", "period_to": "2026-03-31"}
        check("trial_stops_at_three_clients", [call("POST", "/api/companies", client, auth)[0] for _ in range(4)] == [201, 201, 201, 402])
        done = run("set-plan", "--practice", "Operated & Co", "--plan", "practice")
        check("plan_changed_by_operator", done.returncode == 0 and "to=practice" in done.stdout)
        check("limit_lifted_after_plan_change", call("POST", "/api/companies", client, auth)[0] == 201 and call("GET", "/api/me", {}, auth)[2]["plan"] == "practice")
        trail = call("GET", "/api/audit", {}, auth)[2]
        check("plan_change_in_the_activity_record", trail["intact"] and any(e["action"] == "plan_changed" for e in trail["events"]))
        check("unknown_practice_refused", run("set-plan", "--practice", "Nobody", "--plan", "practice").returncode == 1)
        code = run("reset-code", "--email", "op@example.com").stdout.split("code=")[1].split()[0]
        body = {"email": "op@example.com", "code": code, "password": "brand new passphrase"}
        check("operator_reset_code_works_once", call("POST", "/api/reset/confirm", body)[0] == 200 and call("POST", "/api/reset/confirm", body)[0] == 400
              and call("POST", "/api/signin", {"email": "op@example.com", "password": "brand new passphrase"})[0] == 200)
        target = str(pathlib.Path(tmp) / "backup.db")
        done = run("backup", "--out", target)
        copy = sqlite3.connect(target)
        check("backup_is_whole", done.returncode == 0 and "integrity=ok" in done.stdout and copy.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 4
              and copy.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1)
        for old in range(16):
            (pathlib.Path(tmp) / "backups").mkdir(exist_ok=True); (pathlib.Path(tmp) / "backups" / f"app-2026-01-{old + 1:02d}.db").write_bytes(b"old")
        done = run("daily", "--backups", str(pathlib.Path(tmp) / "backups"))
        kept = sorted(p.name for p in (pathlib.Path(tmp) / "backups").glob("app-*.db"))
        check("daily_job_backs_up_and_keeps_fourteen", done.returncode == 0 and "integrity=ok" in done.stdout and len(kept) == 14 and "app-2026-01-01.db" not in kept, done.stdout.strip()[:120])
        made = run("make-operator", "--email", "op@example.com")
        check("operator_made_by_command_only", made.returncode == 0 and sqlite3.connect(db).execute("SELECT operator FROM users").fetchone()[0] == 1 and run("make-operator", "--email", "nobody@example.com").returncode == 1)
        restored = server.make_app(target)
        check("backup_opens_as_a_working_database", restored.handle("POST", "/api/signin", {"Content-Type": "application/json"}, json.dumps({"email": "op@example.com", "password": "brand new passphrase"}).encode(), "x")[0] == 200)
    # -- reminders: every three days, five at most, and none once the client has answered
    with tempfile.TemporaryDirectory() as tmp:
        from lib.shell import store
        import time
        path = pathlib.Path(tmp) / "r.db"
        cfg = {**server.CFG, "email": {**server.CFG["email"], "backend": "outbox", "verify": False}}
        app = server.make_app(path, cfg=cfg)

        def call(method, url, body, headers=None):
            status, out, data = app.handle(method, url, {"Content-Type": "application/json", **(headers or {})}, json.dumps(body).encode(), "x")
            return status, out, json.loads(data)

        _, out, me = call("POST", "/api/signup", {"email": "o@example.com", "password": "o long passphrase", "name": "O", "practice": "P"})
        owner = {"Cookie": out["Set-Cookie"].split(";")[0], "X-CSRF": me["csrf"]}
        cid = call("POST", "/api/companies", {"name": "C Ltd", "period_from": "2025-04-01", "period_to": "2026-03-31"}, owner)[2]["id"]
        code = call("POST", f"/api/companies/{cid}/client-invites", {}, owner)[2]["code"]
        _, out, cme = call("POST", "/api/signup", {"email": "c@example.com", "password": "c long passphrase", "name": "C", "invite": code})
        client = {"Cookie": out["Set-Cookie"].split(";")[0], "X-CSRF": cme["csrf"]}
        rid = call("POST", f"/api/companies/{cid}/requests", {"title": "Send the March statement", "detail": ""}, owner)[2]["id"]
        db = store.connect(path)
        mails = lambda: db.execute("SELECT COUNT(*) FROM outbox WHERE to_addr='c@example.com'").fetchone()[0]
        now = time.time()
        welcomed = db.execute("SELECT COUNT(*) FROM outbox WHERE to_addr='c@example.com' AND subject='Your account is ready'").fetchone()[0]
        check("client_welcomed_by_email_once", welcomed == 1)
        check("client_emailed_when_asked", mails() == 2)
        check("no_reminder_before_three_days", server.remind_due(db, cfg, now + 2 * 86400) == 0)
        sent = [server.remind_due(db, cfg, now + (3 + 3 * n) * 86400 + 60) for n in range(7)]
        check("five_reminders_then_stop", sent == [1, 1, 1, 1, 1, 0, 0] and mails() == 7)
        rid2 = call("POST", f"/api/companies/{cid}/requests", {"title": "Second thing", "detail": ""}, owner)[2]["id"]
        call("POST", f"/api/portal/requests/{rid2}/answer", {"text": "Here you are"}, client)
        check("answering_stops_reminders", server.remind_due(db, cfg, now + 40 * 86400) == 0)
        db.close()
    print(f"admin status={'pass' if not bad else 'fail'} failed={bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
