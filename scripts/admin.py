#!/usr/bin/env python3
"""Operator's tool for a running product's database. Everything it changes is written to the practice's activity record.

  admin.py --db apps/accountant/data/app.db list
  admin.py --db ... set-plan --practice "Owner & Partners" --plan practice     # after they have paid, however you take payment
  admin.py --db ... reset-code --email someone@example.com                     # a one-use code to give them when email is off
  admin.py --db ... backup --out /backups/app-2026-12-11.db                    # a consistent copy while the server runs
"""
import argparse
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lib.shell import audit, identity, store  # noqa: E402

PLANS = json.loads((ROOT / "products" / "ai-accountant" / "product.json").read_text())["shell"]["plans"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    p = sub.add_parser("set-plan"); p.add_argument("--practice", required=True); p.add_argument("--plan", required=True, choices=sorted(PLANS))
    p = sub.add_parser("reset-code"); p.add_argument("--email", required=True)
    p = sub.add_parser("backup"); p.add_argument("--out", required=True)
    p = sub.add_parser("make-operator"); p.add_argument("--email", required=True)
    p = sub.add_parser("daily"); p.add_argument("--backups", required=True, help="folder for dated backups; the newest 14 are kept"); p.add_argument("--email", choices=["outbox", "smtp"])
    p = sub.add_parser("send-reminders"); p.add_argument("--email", choices=["outbox", "smtp"], help="override the email setting in product.json")
    args = parser.parse_args()
    if not pathlib.Path(args.db).exists():
        print(f"step=admin status=fail reason=no_database path={args.db}"); return 1
    db = store.connect(args.db)
    if args.command == "list":
        for r in db.execute("SELECT o.id, o.name, o.plan, (SELECT COUNT(*) FROM users u WHERE u.org_id=o.id) AS people, "
                            "(SELECT COUNT(*) FROM companies c WHERE c.org_id=o.id) AS clients FROM orgs o ORDER BY o.id"):
            print(f"practice={r['name']!r} plan={r['plan']} people={r['people']} clients={r['clients']}")
    elif args.command == "set-plan":
        rows = db.execute("SELECT id, plan FROM orgs WHERE name=?", (args.practice,)).fetchall()
        if len(rows) != 1:
            print(f"step=set_plan status=fail reason={'no_such_practice' if not rows else 'name_not_unique'}"); return 1
        db.execute("UPDATE orgs SET plan=? WHERE id=?", (args.plan, rows[0]["id"]))
        audit.log(db, rows[0]["id"], None, "plan_changed", {"from": rows[0]["plan"], "to": args.plan, "by": "operator"})
        print(f"step=set_plan status=done practice={args.practice!r} from={rows[0]['plan']} to={args.plan} clients_allowed={PLANS[args.plan]['clients']}")
    elif args.command == "reset-code":
        user = db.execute("SELECT id, org_id FROM users WHERE email=?", (args.email.strip().lower(),)).fetchone()
        if not user:
            print("step=reset_code status=fail reason=no_such_account"); return 1
        code = identity.issue_code(db, "reset", user["id"], 30)
        audit.log(db, user["org_id"], user["id"], "password_reset_requested", {"by": "operator"})
        print(f"step=reset_code status=done code={code} valid_minutes=30 use=once")
    elif args.command == "send-reminders":            # the server does this by itself while it runs; this is the same run on demand
        sys.path.insert(0, str(ROOT / "apps" / "accountant"))
        import server
        cfg = {**server.CFG, **({"email": {**server.CFG["email"], "backend": args.email}} if args.email else {})}
        print(f"step=send_reminders status=done emails={server.remind_due(db, cfg)} email={cfg['email']['backend']}")
    elif args.command == "daily":                     # one command for a scheduler: the chasing run (harmless if the server already did it), then a dated backup
        import datetime
        sys.path.insert(0, str(ROOT / "apps" / "accountant"))
        import server
        cfg = {**server.CFG, **({"email": {**server.CFG["email"], "backend": args.email}} if args.email else {})}
        reminders = server.remind_due(db, cfg)
        folder = pathlib.Path(args.backups); folder.mkdir(parents=True, exist_ok=True)
        out = folder / f"app-{datetime.date.today().isoformat()}.db"
        target = sqlite3.connect(out)
        with target:
            db.backup(target)
        ok = target.execute("PRAGMA integrity_check").fetchone()[0]
        target.close()
        old = sorted(folder.glob("app-*.db"))[:-14]
        for path in old:
            path.unlink()
        print(f"step=daily status={'done' if ok == 'ok' else 'fail'} reminders={reminders} backup={out.name} integrity={ok} kept={len(list(folder.glob('app-*.db')))} removed={len(old)}")
        return 0 if ok == "ok" else 1
    elif args.command == "make-operator":             # the operator sees practices, plan requests and support, never a practice's documents
        user = db.execute("SELECT id, org_id, totp_on FROM users WHERE email=?", (args.email.strip().lower(),)).fetchone()
        if not user:
            print("step=make_operator status=fail reason=no_such_account"); return 1
        db.execute("UPDATE users SET operator=1 WHERE id=?", (user["id"],))
        audit.log(db, user["org_id"], user["id"], "made_operator", {"by": "command line"})
        print(f"step=make_operator status=done two_step_on={bool(user['totp_on'])} note=\"the operator screen opens only with two-step sign-in on\"")
    elif args.command == "backup":
        target = sqlite3.connect(args.out)
        with target:
            db.backup(target)
        ok = target.execute("PRAGMA integrity_check").fetchone()[0]
        print(f"step=backup status={'done' if ok == 'ok' else 'fail'} out={args.out} bytes={pathlib.Path(args.out).stat().st_size} integrity={ok}")
        return 0 if ok == "ok" else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
