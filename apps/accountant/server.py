#!/usr/bin/env python3
"""The accountant product: sign in, add a client company, upload its documents, read the checks, review and sign off the year-end pack.

  python3 apps/accountant/server.py                      # http://127.0.0.1:8300
  python3 apps/accountant/server.py --host 0.0.0.0       # reachable from a phone on the same network

Standard library only. Accounts, sessions, limits and the audit trail come from
lib/shell; the figures come from lib/books. Put it behind HTTPS and pass
--secure-cookies before anyone outside your own network uses it.
"""
import argparse
import csv
import datetime as dt
import re
import hashlib
import html
import io
import json
import pathlib
import sys
import threading
import time
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from lib import accounting as acc, books, scans  # noqa: E402
from lib.shell import Refused, store, uploads, web  # noqa: E402
import make_company  # noqa: E402
sys.path.insert(0, str(HERE))
import website  # noqa: E402

PRODUCT = json.loads((ROOT / "products" / "ai-accountant" / "product.json").read_text())
CFG = PRODUCT["shell"]
RULES = json.loads((ROOT / "catalog" / "bookkeeping_rules.json").read_text())
RATES = json.loads((ROOT / "catalog" / "uk_rates.json").read_text())
SCHEMA = """
CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL REFERENCES orgs(id) ON DELETE CASCADE, name TEXT NOT NULL,
  period_from TEXT NOT NULL, period_to TEXT NOT NULL, settings TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE, name TEXT NOT NULL,
  sha256 TEXT NOT NULL, size INTEGER NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL, issues TEXT NOT NULL, parsed TEXT, data BLOB,
  uploaded_by INTEGER, at REAL NOT NULL, from_client INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS documents_company ON documents(company_id, status);
CREATE TABLE IF NOT EXISTS onboarding(company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE, details TEXT, details_by TEXT, details_at REAL,
  letter_text TEXT, letter_sha TEXT, letter_by TEXT, letter_at REAL, accepted_name TEXT, accepted_sha TEXT, accepted_at REAL, accepted_email TEXT,
  id_check TEXT, authorisation TEXT, clearance TEXT);
CREATE TABLE IF NOT EXISTS decisions(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE, step TEXT NOT NULL, state TEXT NOT NULL,
  note TEXT NOT NULL, fingerprint TEXT NOT NULL, by_name TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(company_id, step));
"""
KIND_LABEL = {"sales_invoice": "Sales invoice", "bill": "Bill", "bank_statement": "Bank statement", "payroll": "Payroll summary",
              "opening_balances": "Opening balances", "scan": "Scanned invoice", "unknown": "Not recognised"}
SCHEMA += """
CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE, title TEXT NOT NULL, detail TEXT NOT NULL,
  due TEXT, status TEXT NOT NULL DEFAULT 'open', created_by TEXT NOT NULL, at REAL NOT NULL, answer TEXT NOT NULL DEFAULT '', answered_by TEXT NOT NULL DEFAULT '', answered_at REAL,
  reminders INTEGER NOT NULL DEFAULT 0, last_reminder REAL);
CREATE TABLE IF NOT EXISTS request_documents(request_id INTEGER NOT NULL REFERENCES requests(id) ON DELETE CASCADE, document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS client_approvals(company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE, by_name TEXT NOT NULL, at REAL NOT NULL, fingerprint TEXT NOT NULL);
"""
SCHEMA += """
CREATE TABLE IF NOT EXISTS request_messages(id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES requests(id) ON DELETE CASCADE, by_name TEXT NOT NULL, side TEXT NOT NULL, text TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS request_links(token_hash TEXT PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES requests(id) ON DELETE CASCADE, expires REAL NOT NULL);
"""
TEMPLATES = json.loads((ROOT / "catalog" / "request_templates.json").read_text())["templates"]
MANIFEST = json.dumps({"name": "Year-end pack", "short_name": "Year-end", "start_url": "/app", "scope": "/", "display": "standalone", "background_color": "#f2f5f4", "theme_color": "#0b6b57",
                       "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}]})
ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="96" fill="#0b6b57"/><path d="M136 150h240v40H136zm0 86h240v40H136zm0 86h150v40H136z" fill="#fff"/><path d="M330 326l36 36 66-74" fill="none" stroke="#fff" stroke-width="36" stroke-linecap="round" stroke-linejoin="round"/></svg>'
WORKER = """const SHELL = "shell-v1";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (e) => {
  if (e.request.mode !== "navigate" || new URL(e.request.url).pathname !== "/app") return;   // only the app's own page; data and the website always come fresh
  e.respondWith(fetch(e.request).then((res) => { const copy = res.clone(); caches.open(SHELL).then((c) => c.put("/app", copy)); return res; })
    .catch(() => caches.match("/app").then((hit) => hit || new Response("You are offline. Open the app again when you have a connection.", { headers: { "Content-Type": "text/plain" } }))));
});
"""
SCHEMA += """
CREATE TABLE IF NOT EXISTS support_tickets(id INTEGER PRIMARY KEY, org_id INTEGER, user_id INTEGER, email TEXT NOT NULL, name TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open', at REAL NOT NULL, reply TEXT NOT NULL DEFAULT '', replied_at REAL);
CREATE TABLE IF NOT EXISTS plan_requests(id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL REFERENCES orgs(id) ON DELETE CASCADE, plan TEXT NOT NULL, note TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending', by_name TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS client_errors(id INTEGER PRIMARY KEY, at REAL NOT NULL, org_id INTEGER, message TEXT NOT NULL, place TEXT NOT NULL);
"""
SITE = PRODUCT["site"]
PLAN_NAMES = {"trial": "Free trial", "practice": "Practice"}


def open_for_changes(db, org_id):
    """A trial that has run out can still be read and exported, but not added to."""
    row = db.execute("SELECT plan, trial_ends FROM orgs WHERE id=?", (org_id,)).fetchone()
    if row and row["plan"] == "trial" and row["trial_ends"] and time.time() > row["trial_ends"]:
        raise Refused(402, "trial_ended", "The free trial has ended. Everything is still here to read and export. The practice owner can ask to move to a paid plan on the Account screen.")


def add_ticket(db, cfg, org_id, user_id, email, name, subject, body):
    subject, body = " ".join(str(subject or "").split())[:120], str(body or "").strip()[:4000]
    if not subject or not body:
        raise Refused(400, "bad_ticket", "Give a subject and a message.")
    tid = db.execute("INSERT INTO support_tickets(org_id, user_id, email, name, subject, body, at) VALUES(?,?,?,?,?,?,?)", (org_id, user_id, email, name, subject, body, time.time())).lastrowid
    if SITE.get("support_email"):
        from lib.shell import mail
        mail.send(db, cfg, SITE["support_email"], f"Support request {tid}: {subject}", f"From {name} <{email}>\n\n{body}")
    return tid


SCHEMA += """
CREATE TABLE IF NOT EXISTS work(company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE, assignee_id INTEGER, target_date TEXT, by_name TEXT, at REAL);
CREATE TABLE IF NOT EXISTS work_done(company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE, key TEXT NOT NULL, by_name TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(company_id, key));
CREATE TABLE IF NOT EXISTS pack_cache(company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE, version INTEGER NOT NULL, stamp TEXT NOT NULL, summary TEXT NOT NULL);
"""
CLIENT_WORDS = {"accepted": "Received", "held": "With your accountant to check", "rejected": "Could not be used"}
_cache, _cache_lock, _progress = {}, threading.Lock(), {}
# What a kept pack summary depends on besides the documents: the rules, the rates and the code that applies them.
STAMP = hashlib.sha256(json.dumps([RULES, RATES], sort_keys=True).encode() + (ROOT / "lib" / "books.py").read_bytes() + (ROOT / "lib" / "accounting.py").read_bytes()).hexdigest()[:12]
CHASE = {"on": True, "every_days": 3, "limit": 5, "tell_staff": True}
FILING = (("accounts_filed", "companies_house_accounts_due", "File the accounts at Companies House"), ("tax_paid", "corporation_tax_payment_due", "Pay Corporation Tax"),
          ("return_filed", "company_tax_return_due", "File the Company Tax Return"))
SOON_DAYS = 14


def request_rows(db, company_id):
    out = []
    for r in db.execute("SELECT * FROM requests WHERE company_id=? ORDER BY (status='closed'), id DESC", (company_id,)):
        docs = [d[0] for d in db.execute("SELECT d.name FROM request_documents x JOIN documents d ON d.id=x.document_id WHERE x.request_id=?", (r["id"],))]
        said = [{"by": m["by_name"], "side": m["side"], "text": m["text"], "at": m["at"]} for m in db.execute("SELECT * FROM request_messages WHERE request_id=? ORDER BY id", (r["id"],))]
        out.append({"id": r["id"], "title": r["title"], "detail": r["detail"], "due": r["due"], "status": r["status"], "asked_by": r["created_by"], "at": r["at"], "messages": said,
                    "answer": r["answer"], "answered_by": r["answered_by"], "answered_at": r["answered_at"], "documents": docs, "reminders": r["reminders"]})
    return out


def record_answer(db, request_id, name, text):
    if text:
        db.execute("INSERT INTO request_messages(request_id, by_name, side, text, at) VALUES(?,?,?,?,?)", (request_id, name, "client", text, time.time()))
    db.execute("UPDATE requests SET status='answered', answer=CASE WHEN ?='' THEN answer ELSE ? END, answered_by=?, answered_at=? WHERE id=?", (text, text, name, time.time(), request_id))


FORM = json.loads((ROOT / "catalog" / "onboarding_form.json").read_text())["fields"]
RISK = ("low", "normal", "high")
PROGRESS = ("not_started", "requested", "received", "not_needed")


def onboarding_of(db, company_id):
    """Where one client stands. The product records these steps; it performs none of the checks itself."""
    row = db.execute("SELECT * FROM onboarding WHERE company_id=?", (company_id,)).fetchone()
    r = dict(row) if row else {}
    details = json.loads(r.get("details") or "null")
    missing = [f["label"] for f in FORM if f.get("required") and not (details or {}).get(f["id"])]
    letter = None
    if r.get("letter_text"):
        current = r.get("accepted_sha") == r["letter_sha"]
        letter = {"text": r["letter_text"], "issued_by": r["letter_by"], "issued_at": r["letter_at"],
                  "accepted": {"name": r["accepted_name"], "at": r["accepted_at"]} if current else None, "changed_since_accepted": bool(r.get("accepted_sha")) and not current}
    id_check = json.loads(r.get("id_check") or "null")
    authorisation = json.loads(r.get("authorisation") or "null") or {"state": "not_started", "note": ""}
    clearance = json.loads(r.get("clearance") or "null") or {"state": "not_started", "note": ""}
    steps = [{"id": "details", "title": "Company details", "who": "client", "done": details is not None and not missing},
             {"id": "letter", "title": "Engagement letter", "who": "client", "done": bool(letter and letter["accepted"])},
             {"id": "id_check", "title": "Identity check", "who": "practice", "done": bool(id_check)},
             {"id": "authorisation", "title": "HMRC authorisation", "who": "practice", "done": authorisation["state"] in ("received", "not_needed")},
             {"id": "clearance", "title": "Clearance letter", "who": "practice", "done": clearance["state"] in ("received", "not_needed")}]
    return {"details": details, "details_by": r.get("details_by"), "details_at": r.get("details_at"), "missing": missing, "letter": letter, "id_check": id_check,
            "authorisation": authorisation, "clearance": clearance, "steps": steps, "done": sum(s["done"] for s in steps), "of": len(steps)}


def onboarding_set(db, company_id, **columns):
    db.execute("INSERT OR IGNORE INTO onboarding(company_id) VALUES(?)", (company_id,))
    db.execute(f"UPDATE onboarding SET {', '.join(k + '=?' for k in columns)} WHERE company_id=?", (*columns.values(), company_id))


def letter_copy(company, state):
    letter = state["letter"]
    if not letter:
        raise Refused(404, "no_letter", "No engagement letter has been sent yet.")
    stamp = lambda t: time.strftime("%d %B %Y at %H:%M UTC", time.gmtime(t))
    foot = f"Accepted by {letter['accepted']['name']} on {stamp(letter['accepted']['at'])}." if letter["accepted"] else "Not yet accepted."
    text = f"Engagement letter for {company}\nSent by {letter['issued_by']} on {stamp(letter['issued_at'])}.\n{foot}\n\n{letter['text']}\n"
    return 200, text, {"Content-Type": "text/plain; charset=utf-8", "Content-Disposition": "attachment; filename=\"engagement-letter.txt\""}


def client_emails(db, company_id):
    return [r[0] for r in db.execute("SELECT email FROM users WHERE role='client' AND scope_id=?", (company_id,))]


def pack_print(pack):
    return hashlib.sha256("".join(s["fingerprint"] for s in pack["steps"]).encode()).hexdigest()[:16]


def approval_of(db, company_id, pack):
    row = db.execute("SELECT * FROM client_approvals WHERE company_id=?", (company_id,)).fetchone()
    return {"by": row["by_name"], "at": row["at"], "stale": row["fingerprint"] != pack_print(pack)} if row else None


def chase_of(db, org_id):
    """How this practice chases its clients. Anything not set falls back to CHASE."""
    raw = db.execute("SELECT chase FROM orgs WHERE id=?", (org_id,)).fetchone()
    try:
        saved = json.loads(raw[0]) if raw and raw[0] else {}
    except ValueError:
        saved = {}
    return {**CHASE, **{k: v for k, v in saved.items() if k in CHASE}}


def staff_emails(db, company_id):
    """Who at the practice hears about this client: whoever it is assigned to, otherwise every owner and staff member."""
    one = db.execute("SELECT u.email FROM work w JOIN companies c ON c.id=w.company_id JOIN users u ON u.id=w.assignee_id AND u.org_id=c.org_id AND u.role IN ('owner','staff') WHERE w.company_id=?",
                     (company_id,)).fetchone()
    if one:
        return [one[0]]
    return [r[0] for r in db.execute("SELECT u.email FROM users u JOIN companies c ON c.org_id=u.org_id WHERE c.id=? AND u.role IN ('owner','staff') ORDER BY u.id", (company_id,))]


def tell_staff_of_answer(db, cfg, request, who):
    """One short email to the practice when a client answers. The answer itself stays in the app."""
    from lib.shell import mail
    company = db.execute("SELECT name, org_id FROM companies WHERE id=?", (request["company_id"],)).fetchone()
    if not chase_of(db, company["org_id"])["tell_staff"]:
        return 0
    return sum(bool(mail.send(db, cfg, email, f"{company['name']}: answered {request['title']}", f"{who} has answered this for {company['name']}:\n\n{request['title']}\n\nSign in to read it."))
               for email in staff_emails(db, request["company_id"]))


def chase(db, cfg, now=None, every_days=None, limit=None):
    """Email clients about requests still open, by each practice's own settings; answering stops it. When the reminders run out and
    one more interval passes with no answer, the practice is told once. Nothing is sent, and nothing is counted, while email is off
    or the client has nobody signed up."""
    from lib.shell import mail
    now, out = now or time.time(), {"reminders": 0, "escalations": 0}
    if cfg.get("email", {}).get("backend", "off") == "off":
        return out
    settings = {}
    for r in db.execute("SELECT r.*, c.name AS company, c.org_id FROM requests r JOIN companies c ON c.id=r.company_id WHERE r.status='open' AND r.escalated IS NULL").fetchall():
        own = settings.setdefault(r["org_id"], chase_of(db, r["org_id"]))
        if not own["on"]:
            continue
        gap, most = (every_days or own["every_days"]) * 86400, limit or own["limit"]
        if now - (r["last_reminder"] or r["at"]) < gap:
            continue
        if r["reminders"] >= most:                         # the reminders have run out: tell the practice, once
            told = [mail.send(db, cfg, email, f"No answer after {r['reminders']} reminders: {r['title']}",
                              f"{r['company']} has not answered this after {r['reminders']} reminders:\n\n{r['title']}\n{r['detail']}\n\nNo more reminders will be sent. Sign in to see it.")
                    for email in staff_emails(db, r["company_id"])]
            db.execute("UPDATE requests SET escalated=? WHERE id=?", (now, r["id"]))
            out["escalations"] += sum(bool(t) for t in told)
            continue
        late = ""
        if r["due"] and r["due"] < time.strftime("%Y-%m-%d", time.gmtime(now)):
            late = f"It was wanted by {acc.day(r['due']).strftime('%d %B %Y').lstrip('0')}.\n\n"
        sent = [mail.send(db, cfg, email, f"Reminder: {r['title']}", f"Your accountant is still waiting for this for {r['company']}:\n\n{r['title']}\n{r['detail']}\n\n{late}Sign in to answer.")
                for email in client_emails(db, r["company_id"])]
        if any(sent):
            db.execute("UPDATE requests SET reminders=reminders+1, last_reminder=? WHERE id=?", (now, r["id"]))
            out["reminders"] += sum(bool(x) for x in sent)
    return out


def remind_due(db, cfg, now=None, every_days=None, limit=None):
    """The number of reminder emails sent to clients by one chasing run. Kept for the operator's commands."""
    return chase(db, cfg, now, every_days, limit)["reminders"]


def chase_forever(db_path, cfg, minutes, stop):
    """The built-in run: every `minutes`, on its own database connection. A failure is logged and the next run still happens."""
    while not stop.wait(minutes * 60):
        db = store.connect(db_path)
        try:
            done = chase(db, cfg)
            if done["reminders"] or done["escalations"]:
                print(f"step=chase status=done reminders={done['reminders']} escalations={done['escalations']}", flush=True)
        except Exception as error:
            print(f"step=chase status=fail error={type(error).__name__}", flush=True)
        finally:
            db.close()


def company_row(req, company_id):
    row = req.db.execute("SELECT * FROM companies WHERE id=? AND org_id=?", (int(company_id), req.session["org_id"])).fetchone()
    if not row:
        raise Refused(404, "not_found", "No such client.")
    return row


def as_company(row):
    return {"id": row["id"], "name": row["name"], "period_from": row["period_from"], "period_to": row["period_to"], **json.loads(row["settings"])}


def plan(req):
    return CFG["plans"].get(req.session["plan"], CFG["plans"]["trial"])


def create_company(req, b):
    open_for_changes(req.db, req.session["org_id"])
    name = " ".join(str(b.get("name") or "").split())
    if not 1 <= len(name) <= 120:
        raise Refused(400, "bad_name", "Give the company's name, up to 120 characters.")
    try:
        start, end = acc.day(str(b.get("period_from"))), acc.day(str(b.get("period_to")))
    except ValueError:
        raise Refused(400, "bad_period", "Give the first and last day of the accounting year.")
    if end <= start or end >= acc.add_months(start, 12) or start.year < 2000 or end.year > 2100:
        raise Refused(400, "bad_period", "The accounting period must end after it starts and be no longer than 12 months.")
    if start.isoformat() < RATES["corporation_tax"]["valid_for_periods_starting_on_or_after"]:
        raise Refused(400, "bad_period", "Periods starting before 1 April 2023 are not supported: the tax rates held here do not cover them.")
    try:
        employees, associated = int(b.get("employees") or 0), int(b.get("associated_companies") or 0)
    except (TypeError, ValueError):
        raise Refused(400, "bad_number", "Employees and associated companies must be whole numbers.")
    if not 0 <= employees <= 10000 or not 0 <= associated <= 100:
        raise Refused(400, "bad_number", "Employees and associated companies must be whole numbers.")
    if req.db.execute("SELECT COUNT(*) FROM companies WHERE org_id=?", (req.session["org_id"],)).fetchone()[0] >= plan(req)["clients"]:
        raise Refused(402, "plan_limit", f"This plan allows {plan(req)['clients']} clients. Remove one or change plan.")
    settings = {"employees": employees, "associated_companies": associated, "vat_registered": bool(b.get("vat_registered")), "first_accounts": bool(b.get("first_accounts"))}
    cid = req.db.execute("INSERT INTO companies(org_id, name, period_from, period_to, settings, created) VALUES(?,?,?,?,?,?)",
                         (req.session["org_id"], name, start.isoformat(), end.isoformat(), json.dumps(settings), time.time())).lastrowid
    req.log("client_added", {"client": cid, "name": name})
    return cid


def ingest(req, row, name, data):
    """Check and store one upload (a zip gives many). Returns one result per file."""
    open_for_changes(req.db, req.session["org_id"])
    company, cid, now, results = as_company(row), row["id"], time.time(), []
    try:
        items = list(uploads.expand(name, data, CFG["uploads"]))
    except Refused as why:
        items = [(uploads.clean_name(name), why)]
    db = req.db
    have = db.execute("SELECT COUNT(*) FROM documents WHERE company_id=? AND status!='rejected'", (cid,)).fetchone()[0]
    known = {r[0] for r in db.execute("SELECT sha256 FROM documents WHERE company_id=? AND status!='rejected'", (cid,))}
    # read every file before taking the write lock: OCR can take seconds and must not hold up other practices
    read = {n: books.read_document(inner, item, company) for n, (inner, item) in enumerate(items)
            if not isinstance(item, Refused) and hashlib.sha256(item).hexdigest() not in known}
    db.execute("BEGIN IMMEDIATE")
    try:
        seen = {r[0] for r in db.execute("SELECT sha256 FROM documents WHERE company_id=? AND status!='rejected'", (cid,))}
        for n, (inner, item) in enumerate(items):
            if isinstance(item, Refused):
                result, item = {"kind": "unknown", "status": "rejected", "issues": [item.message], "parsed": None}, b""
            else:
                digest = hashlib.sha256(item).hexdigest()
                if digest in seen:
                    result = {"kind": "unknown", "status": "rejected", "issues": ["This exact file was already uploaded."], "parsed": None}
                elif have >= plan(req)["documents_per_client"]:
                    result = {"kind": "unknown", "status": "rejected", "issues": ["This client has reached the plan's document limit."], "parsed": None}
                else:
                    result = read.get(n) or books.read_document(inner, item, company)
            keep = result["status"] != "rejected"
            if keep:
                seen.add(hashlib.sha256(item).hexdigest())
                have += 1
            db.execute("INSERT INTO documents(company_id, name, sha256, size, kind, status, issues, parsed, data, uploaded_by, at, from_client) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                       (cid, inner, hashlib.sha256(item).hexdigest() if item else "", len(item), result["kind"], result["status"], json.dumps(result["issues"]),
                        json.dumps(result["parsed"]) if keep else None, item if keep else None, req.session["user_id"], now, int(req.session["role"] in ("client", "link"))))
            results.append({"name": inner, "kind": KIND_LABEL[result["kind"]], "status": result["status"], "issues": result["issues"]})
        db.execute("UPDATE companies SET version=version+1 WHERE id=?", (cid,))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise
    tally = {s: sum(r["status"] == s for r in results) for s in ("accepted", "held", "rejected")}
    req.log("documents_uploaded", {"client": cid, "file": uploads.clean_name(name), **tally})
    return {"results": results[:500], "counts": tally}


def built_pack(db, row):
    key = (db.execute("PRAGMA database_list").fetchone()[2], row["id"], row["version"])
    with _cache_lock:
        pack = _cache.get(key)
    if pack is None:
        docs = [{"name": d["name"], "kind": d["kind"], "status": d["status"], "issues": json.loads(d["issues"]), "parsed": json.loads(d["parsed"]) if d["parsed"] else None}
                for d in db.execute("SELECT name, kind, status, issues, parsed FROM documents WHERE company_id=? ORDER BY id", (row["id"],))]
        pack = books.build(as_company(row), docs, RULES, RATES)
        with _cache_lock:
            if len(_cache) > 64:
                _cache.clear()
            _cache[key] = pack
    return pack


def pack_progress(db, row):
    """Where the pack stands, for lists of many clients, without rebuilding the books each time. The steps' fingerprints are kept
    per (company, version of its documents, rules and code), in memory and in the database; decisions are read fresh."""
    key = (db.execute("PRAGMA database_list").fetchone()[2], row["id"], row["version"])
    with _cache_lock:
        kept = _progress.get(key)
    if kept is None:
        saved = db.execute("SELECT version, stamp, summary FROM pack_cache WHERE company_id=?", (row["id"],)).fetchone()
        if saved and saved["version"] == row["version"] and saved["stamp"] == STAMP:
            kept = json.loads(saved["summary"])
        else:
            pack = built_pack(db, row)
            kept = {"steps": [[s["id"], s["fingerprint"]] for s in pack["steps"]], "blocked": bool(pack["blockers"])}
            db.execute("INSERT OR REPLACE INTO pack_cache(company_id, version, stamp, summary) VALUES(?,?,?,?)", (row["id"], row["version"], STAMP, json.dumps(kept)))
        with _cache_lock:
            if len(_progress) > 5000:
                _progress.clear()
            _progress[key] = kept
    decisions = {d["step"]: d for d in db.execute("SELECT step, state, fingerprint FROM decisions WHERE company_id=?", (row["id"],))}
    approved = sum(1 for step, print_ in kept["steps"] if step in decisions and decisions[step]["state"] == "approved" and decisions[step]["fingerprint"] == print_)
    queried = sum(1 for step, _ in kept["steps"] if step in decisions and decisions[step]["state"] == "queried")
    status = "blocked" if kept["blocked"] else "signed_off" if approved == len(kept["steps"]) else "queries_open" if queried else "in_review" if approved else "ready_for_review"
    given = db.execute("SELECT fingerprint FROM client_approvals WHERE company_id=?", (row["id"],)).fetchone()
    current = hashlib.sha256("".join(print_ for _, print_ in kept["steps"]).encode()).hexdigest()[:16]
    return {"status": status, "approved": approved, "queried": queried, "total": len(kept["steps"]),
            "client_approval": None if not given else "stale" if given["fingerprint"] != current else "given"}


def work_for(db, org_id, today, me, email_on=False):
    """Everything open across a practice's clients, as tasks derived from what is already recorded. Nothing here is typed in by hand.
    Sorted so the most pressing is first: overdue (longest overdue first), then by date, then tasks with no date."""
    staff = [dict(r) for r in db.execute("SELECT id, name, role FROM users WHERE org_id=? AND role IN ('owner','staff') ORDER BY id", (org_id,))]
    names = {u["id"]: u["name"] for u in staff}
    tasks, clients = [], []
    for row in db.execute("SELECT * FROM companies WHERE org_id=? ORDER BY id", (org_id,)).fetchall():
        cid, mine = row["id"], []
        w = db.execute("SELECT assignee_id, target_date FROM work WHERE company_id=?", (cid,)).fetchone()
        who = w["assignee_id"] if w and w["assignee_id"] in names else None        # someone who has left the practice no longer holds the work
        target = w["target_date"] if w else None

        def add(kind, suffix, title, waiting_on, go, detail="", due=None, pressing=False, done_key=None):
            left = (acc.day(due) - today).days if due else None
            urgency = "overdue" if pressing or (left is not None and left < 0) else "none" if left is None else "soon" if left <= SOON_DAYS else "later"
            mine.append({"key": f"c{cid}:{kind}:{suffix}", "client_id": cid, "client": row["name"], "kind": kind, "title": title, "detail": detail, "waiting_on": waiting_on,
                         "due": due, "days_left": left, "urgency": urgency, "assignee_id": who, "assignee": names.get(who), "go": go, "done_key": done_key})

        for step in onboarding_of(db, cid)["steps"]:
            if not step["done"]:
                add("onboarding", step["id"], "Onboarding: " + step["title"], "client" if step["who"] == "client" else "practice", "checks")
        for r in db.execute("SELECT id, title, due, status, reminders, escalated, answered_by FROM requests WHERE company_id=? AND status IN ('open','answered') ORDER BY id", (cid,)):
            if r["status"] == "open":
                n = r["reminders"]
                said = f"No answer after {n} reminder{'' if n == 1 else 's'}" if r["escalated"] else "No reminders sent yet" if not n else f"{n} reminder{'' if n == 1 else 's'} sent"
                add("question", r["id"], r["title"], "client", "checks", said, r["due"], pressing=bool(r["escalated"]))
            else:
                add("answer", r["id"], "Read the answer: " + r["title"], "practice", "checks", "Answered by " + r["answered_by"] if r["answered_by"] else "")
        counts = dict(db.execute("SELECT status, COUNT(*) FROM documents WHERE company_id=? GROUP BY status", (cid,)).fetchall())
        if counts.get("held"):
            add("documents", "held", f"Check {counts['held']} document{'' if counts['held'] == 1 else 's'} held back", "practice", "upload")
        progress = pack_progress(db, row) if counts.get("accepted") else None
        signed_off = bool(progress and progress["status"] == "signed_off")
        if progress and not signed_off:
            add("review", "pack", f"Review the pack: {progress['approved']} of {progress['total']} steps approved", "practice", "report",
                "Blocked: documents are missing or do not agree" if progress["status"] == "blocked" else f"{progress['queried']} quer{'y' if progress['queried'] == 1 else 'ies'} open" if progress["queried"] else "")
        if signed_off and progress["client_approval"] != "given":
            add("approval", "client", "Client to approve the accounts", "client", "report", "The figures changed after they approved" if progress["client_approval"] == "stale" else "")
        settings = json.loads(row["settings"])
        dates = acc.filing_deadlines({"year_end": row["period_to"], "first_accounts": settings.get("first_accounts")}, {})      # the same calculation the pack shows
        done = {r[0] for r in db.execute("SELECT key FROM work_done WHERE company_id=?", (cid,))}
        for key, field, title in FILING if dates else ():
            if key not in done:
                add("filing", key, title, "practice", "report", due=dates[field], done_key=key)
        if target and not signed_off:
            add("target", "pack", "Finish the year-end pack", "practice", "report", due=target)

        dated = sorted(t["due"] for t in mine if t["due"])
        blocked = bool(progress and progress["status"] == "blocked")
        ours = any(t["waiting_on"] == "practice" and (t["kind"] in ("answer", "documents", "onboarding") or (t["kind"] == "review" and not blocked)) for t in mine)
        theirs = any(t["waiting_on"] == "client" for t in mine)
        clients.append({"id": cid, "name": row["name"], "period_to": row["period_to"], "open_tasks": len(mine), "overdue": sum(t["urgency"] == "overdue" for t in mine),
                        "next_due": dated[0] if dated else None, "waiting_on": "practice" if ours else "client" if theirs else "nobody",
                        "assignee_id": who, "assignee": names.get(who), "target_date": target})
        tasks += mine
    rank = {"overdue": 0, "soon": 1, "later": 1, "none": 2}
    tasks.sort(key=lambda t: (rank[t["urgency"]], t["due"] is None, t["due"] or "", t["client"].lower(), t["title"].lower()))
    people = [{"id": u["id"], "name": u["name"]} for u in staff] + ([{"id": None, "name": "Nobody yet"}] if any(t["assignee_id"] is None for t in tasks) else [])
    for p in people:
        own = [t for t in tasks if t["assignee_id"] == p["id"]]
        p.update(open=len(own), overdue=sum(t["urgency"] == "overdue" for t in own), soon=sum(t["urgency"] == "soon" for t in own))
    months = []
    for n in range(6):
        first = acc.add_months(today.replace(day=1), n)
        month = first.strftime("%Y-%m")
        months.append({"month": month, "label": first.strftime("%b"), "count": sum(1 for t in tasks if t["due"] and t["due"][:7] == month)})
    return {"today": today.isoformat(), "email_on": bool(email_on), "me": {"id": me["id"], "role": me["role"]}, "staff": staff, "tasks": tasks, "clients": clients,
            "summary": {"by_urgency": {k: sum(t["urgency"] == k for t in tasks) for k in ("overdue", "soon", "later", "none")},
                        "by_waiting": {k: sum(t["waiting_on"] == k for t in tasks) for k in ("client", "practice")}, "by_person": people, "by_month": months}}


def pack_for(req, row):
    pack = built_pack(req.db, row)
    decisions = {d["step"]: d for d in req.db.execute("SELECT * FROM decisions WHERE company_id=?", (row["id"],))}
    steps = []
    for s in pack["steps"]:
        d = decisions.get(s["id"])
        steps.append({**s, "decision": {"state": d["state"], "note": d["note"], "by": d["by_name"], "at": d["at"], "stale": d["fingerprint"] != s["fingerprint"]} if d else None})
    approved = sum(1 for s in steps if s["decision"] and s["decision"]["state"] == "approved" and not s["decision"]["stale"])
    queried = sum(1 for s in steps if s["decision"] and s["decision"]["state"] == "queried")
    status = "blocked" if pack["blockers"] else "signed_off" if approved == len(steps) else "queries_open" if queried else "in_review" if approved else "ready_for_review"
    out = {**{k: v for k, v in pack.items() if k != "ledger"}, "steps": steps, "status": status, "approved": approved, "queried": queried}
    out["client_approval"] = approval_of(req.db, row["id"], out)
    return out, pack["ledger"]


def money(v):
    return f"{v:,.2f}" if v >= 0 else f"({-v:,.2f})"


def report_html(pack, practice):
    e, c, b = html.escape, pack["company"], pack["balance"]
    table = lambda rows: "<table>" + "".join(f"<tr class='{e(k)}'><td>{e(str(l))}</td><td class='n'>{e(v)}</td></tr>" for l, v, k in rows) + "</table>"
    label = {"blocked": "Blocked: documents are missing or do not agree", "signed_off": "Every step approved", "queries_open": "Queries open",
             "in_review": "Review in progress", "ready_for_review": "Ready for review"}[pack["status"]]
    parts = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'><title>Year-end pack: {e(c['name'])}</title>",
             "<style>body{font:15px/1.5 system-ui,sans-serif;color:#15221e;max-width:720px;margin:24px auto;padding:0 16px}h1{font-size:22px;margin:0}h2{font-size:17px;margin:28px 0 8px;border-bottom:1px solid #d6dedb;padding-bottom:4px}"
             "table{width:100%;border-collapse:collapse}td{padding:4px 0;vertical-align:top}.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}.total td{font-weight:600;border-top:1px solid #d6dedb}"
             ".note{background:#fbeed3;padding:8px 12px;border-radius:6px}.muted{color:#55645f}li{margin-bottom:6px}</style></head><body>",
             f"<h1>{e(c['name'])}</h1><p class='muted'>Year-end pack for {e(c['period_from'])} to {e(c['period_to'])}. Prepared for {e(practice)}.</p>",
             f"<p class='note'><strong>{e(label)}.</strong> {pack['approved']} of {len(pack['steps'])} steps approved, {len(pack['queries'])} questions raised. "
             "Prepared by software from the documents uploaded, using fixed rules. Not reviewed by a qualified accountant unless signed below. Nothing has been filed.</p>",
             "<p class='muted'>Client approval: " + (lambda ca: "not given." if not ca else e(f"given by {ca['by']}" + time.strftime(" on %d %b %Y", time.gmtime(ca["at"])))
                                                     + (", but the figures have changed since." if ca["stale"] else "."))(pack.get("client_approval")) + "</p>",
             "<h2>Profit and loss</h2>", table([(r["label"], money(r["value"]), "total" if r["kind"] == "total" else "") for r in pack["pnl"]]),
             "<h2>Balance sheet (micro-entity layout)</h2>",
             table([("Fixed assets", money(b["fixed_assets"]), ""), ("Current assets", money(b["current_assets"]), ""),
                    ("Creditors: amounts falling due within one year", money(-b["creditors"]), ""), ("Net current assets", money(b["current_assets"] - b["creditors"]), "total"),
                    ("Total net assets", money(b["net_assets"]), "total"), ("Capital and reserves", money(b["capital_and_reserves"]), "total")]),
             "<p class='muted'>" + ("The two sides agree." if b["balances"] else "The two sides do not agree.") + "</p>",
             "<h2>Corporation Tax</h2>", table([(r["label"], money(r["value"]), "total" if r["kind"] in ("total", "tax") else "") for r in pack["bridge"]]),
             "<h2>Dates</h2>", table([(t["label"], t["date"], "") for t in pack["timeline"]]),
             "<h2>Questions for a person</h2>", "<ul>" + "".join(f"<li><strong>{e(q['title'])}.</strong> {e(q['detail'])}</li>" for q in pack["queries"]) + "</ul>" if pack["queries"] else "<p>None.</p>",
             "<h2>Sign-off</h2>",
             table([(s["title"], ("Approved by " + s["decision"]["by"] + time.strftime(" on %d %b %Y", time.gmtime(s["decision"]["at"])) if s["decision"] and s["decision"]["state"] == "approved" and not s["decision"]["stale"]
                                  else "Query: " + s["decision"]["note"] if s["decision"] and s["decision"]["state"] == "queried" else "Figures changed since approval" if s["decision"] else "Not reviewed"), "") for s in pack["steps"]]),
             "<h2>What this does not cover</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in pack["limits"]) + "</ul></body></html>"]
    return "".join(parts)


def business_routes(app):
    """The parts around the product: website, membership, onboarding, support and the operator's screen."""
    cfg = app.cfg
    plans = cfg["plans"]
    html_page = lambda body, status=200: (status, body, {"Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": website.CSP, "Cache-Control": "no-cache"})

    for path, make in (("/", lambda: website.home(SITE, plans)), ("/pricing", lambda: website.pricing(SITE, plans)), ("/help", lambda: website.help_page(SITE)),
                       ("/privacy", lambda: website.legal(SITE, "Privacy notice", "PRIVACY-NOTICE")), ("/terms", lambda: website.legal(SITE, "Terms of service", "TERMS")),
                       ("/data-processing", lambda: website.legal(SITE, "Data processing terms", "DATA-PROCESSING")), ("/contact", lambda: website.contact(SITE))):
        app.route("GET", re.escape(path), auth=False)(lambda req, make=make: html_page(make()))

    @app.route("POST", "/contact", auth=False, form=True)
    def contact(req):
        from lib.shell import identity
        v = {k: x[0] for k, x in urllib.parse.parse_qs(req.body.decode("utf-8", "replace")).items()}
        if v.get("website"):                                   # a field people cannot see; only a script fills it
            return html_page(website.contact(SITE, sent=True))
        email, name = v.get("email", "").strip().lower(), " ".join(v.get("name", "").split())[:80]
        try:
            if not identity.EMAIL.fullmatch(email) or not name:
                raise Refused(400, "bad_ticket", "Give your name and a valid email address.")
            identity._throttle(req.db, cfg, "contact:" + req.ip, 5)
            add_ticket(req.db, cfg, None, None, email, name, v.get("subject"), v.get("body"))
        except Refused as why:
            return html_page(website.contact(SITE, error=why.message, values=v), why.status)
        return html_page(website.contact(SITE, sent=True))

    # ---- membership
    def membership(req):
        org = req.session["org_id"]
        row = req.db.execute("SELECT plan, trial_ends, client_welcome, letter_template FROM orgs WHERE id=?", (org,)).fetchone()
        asked = req.db.execute("SELECT plan, status, at FROM plan_requests WHERE org_id=? ORDER BY id DESC LIMIT 1", (org,)).fetchone()
        left = None if row["plan"] != "trial" or not row["trial_ends"] else max(0, int((row["trial_ends"] - time.time() + 86399) // 86400))
        return {"plan": row["plan"], "plan_name": PLAN_NAMES.get(row["plan"], row["plan"]), "days_left": left, "ended": left == 0,
                "usage": {"clients": req.db.execute("SELECT COUNT(*) FROM companies WHERE org_id=?", (org,)).fetchone()[0],
                          "documents": req.db.execute("SELECT COUNT(*) FROM documents d JOIN companies c ON c.id=d.company_id WHERE c.org_id=? AND d.status!='rejected'", (org,)).fetchone()[0]},
                "limits": plans[row["plan"]], "request": dict(asked) if asked else None, "welcome_note": row["client_welcome"] or "", "letter_template": row["letter_template"] or "",
                "plans": [{"id": k, "name": PLAN_NAMES.get(k, k), "clients": p["clients"], "documents_per_client": p["documents_per_client"], "price": (SITE.get("prices") or {}).get(k)} for k, p in plans.items() if k != "trial"]}

    app.route("GET", "/api/membership")(membership)

    @app.route("POST", "/api/membership/request", owner=True)
    def membership_request(req):
        b = req.json()
        if b.get("plan") not in plans or b["plan"] in ("trial", req.session["plan"]):
            raise Refused(400, "bad_plan", "Choose a plan you are not already on.")
        if req.db.execute("SELECT 1 FROM plan_requests WHERE org_id=? AND status='pending'", (req.session["org_id"],)).fetchone():
            raise Refused(409, "already_asked", "A request is already waiting for us to answer.")
        req.db.execute("INSERT INTO plan_requests(org_id, plan, note, by_name, at) VALUES(?,?,?,?,?)", (req.session["org_id"], b["plan"], str(b.get("note") or "").strip()[:500], req.session["name"], time.time()))
        req.log("plan_change_asked", {"plan": b["plan"]})
        return 201, membership(req)

    # ---- first steps for a new practice
    @app.route("GET", "/api/onboarding")
    def onboarding(req):
        db, org = req.db, req.session["org_id"]
        one = lambda sql, *a: db.execute(sql, a).fetchone()[0]
        steps = [("client", "Add your first client", "Or load the sample company to look around.", "clients", one("SELECT COUNT(*) FROM companies WHERE org_id=?", org) > 0),
                 ("documents", "Upload a client's documents", "Invoices, bills, bank statements. One zip is fine.", "upload", one("SELECT COUNT(*) FROM documents d JOIN companies c ON c.id=d.company_id WHERE c.org_id=? AND d.status='accepted'", org) > 0),
                 ("review", "Read the checks and approve a step", "The Report screen has fourteen steps to approve or query.", "report", one("SELECT COUNT(*) FROM decisions d JOIN companies c ON c.id=d.company_id WHERE c.org_id=?", org) > 0),
                 ("ask", "Ask the client for something", "Send a checklist or one question from the Checks screen.", "checks", one("SELECT COUNT(*) FROM requests r JOIN companies c ON c.id=r.company_id WHERE c.org_id=?", org) > 0),
                 ("colleague", "Invite a colleague", "Create an invite code on the Account screen.", "account", one("SELECT COUNT(*) FROM users WHERE org_id=? AND role!='client'", org) > 1),
                 ("two_step", "Turn on two-step sign-in", "It protects your clients' records if your password leaks.", "account", bool(req.session["totp_on"]))]
        if not req.session["verified"]:
            steps.insert(0, ("email", "Confirm your email address", "Type the code we emailed you.", "verify", False))
        done = sum(s[4] for s in steps)
        return {"hidden": bool(one("SELECT onboarding_hidden FROM orgs WHERE id=?", org)) or done == len(steps), "done": done, "total": len(steps),
                "steps": [{"id": i, "title": t, "detail": d, "go": go, "done": bool(ok)} for i, t, d, go, ok in steps]}

    @app.route("POST", "/api/onboarding/hide", owner=True)
    def onboarding_hide(req):
        req.db.execute("UPDATE orgs SET onboarding_hidden=1 WHERE id=?", (req.session["org_id"],))
        return {"ok": True}

    # ---- support
    @app.route("GET", "/api/help", auth=False)
    def help_items(req):
        return {"items": website.HELP}

    @app.route("POST", "/api/support", client=True)
    def support_add(req):
        b, s = req.json(), req.session
        tid = add_ticket(req.db, cfg, s["org_id"], s["user_id"], s["email"], s["name"], b.get("subject"), b.get("body"))
        req.log("support_asked", {"ticket": tid})
        return 201, {"id": tid}

    @app.route("GET", "/api/support", client=True)
    def support_mine(req):
        return {"tickets": [dict(r) for r in req.db.execute("SELECT id, subject, body, status, at, reply, replied_at FROM support_tickets WHERE user_id=? ORDER BY id DESC LIMIT 50", (req.session["user_id"],))]}

    @app.route("POST", "/api/client-error", auth=False)
    def client_error(req):
        b = req.json()
        req.db.execute("INSERT INTO client_errors(at, org_id, message, place) VALUES(?,?,?,?)", (time.time(), req.session["org_id"] if req.session else None, str(b.get("message") or "")[:300], str(b.get("place") or "")[:120]))
        req.db.execute("DELETE FROM client_errors WHERE id <= (SELECT MAX(id) FROM client_errors) - 500")
        return {"ok": True}

    # ---- the operator's screen: counts and requests, never a practice's documents or figures
    @app.route("GET", "/api/admin/overview", operator=True)
    def overview(req):
        db, now = req.db, time.time()
        practices = [{"id": o["id"], "name": o["name"], "plan": PLAN_NAMES.get(o["plan"], o["plan"]),
                      "trial_days_left": None if o["plan"] != "trial" or not o["trial_ends"] else max(0, int((o["trial_ends"] - now + 86399) // 86400)),
                      "people": o["people"], "clients": o["clients"], "documents": o["documents"], "last_activity": o["last"]}
                     for o in db.execute("SELECT o.*, (SELECT COUNT(*) FROM users u WHERE u.org_id=o.id AND u.role!='client') AS people, (SELECT COUNT(*) FROM companies c WHERE c.org_id=o.id) AS clients, "
                                         "(SELECT COUNT(*) FROM documents d JOIN companies c ON c.id=d.company_id WHERE c.org_id=o.id) AS documents, (SELECT MAX(at) FROM audit a WHERE a.org_id=o.id) AS last FROM orgs o ORDER BY o.id DESC LIMIT 500")]
        asks = [dict(r) for r in db.execute("SELECT p.id, o.name AS practice, p.plan, p.note, p.by_name, p.at FROM plan_requests p JOIN orgs o ON o.id=p.org_id WHERE p.status='pending' ORDER BY p.id")]
        tickets = [dict(r) for r in db.execute("SELECT t.id, COALESCE(o.name, 'Website visitor') AS practice, t.email, t.name, t.subject, t.body, t.status, t.at, t.reply FROM support_tickets t LEFT JOIN orgs o ON o.id=t.org_id "
                                               "ORDER BY (t.status!='open'), t.id DESC LIMIT 100")]
        errors = [dict(r) for r in db.execute("SELECT at, message, place FROM client_errors ORDER BY id DESC LIMIT 20")]
        return {"totals": {"practices": len(practices), "on_trial": sum(p["plan"] == "Free trial" for p in practices), "open_tickets": sum(t["status"] == "open" for t in tickets), "plan_requests": len(asks)},
                "practices": practices, "plan_requests": asks, "tickets": tickets, "errors": errors}

    @app.route("POST", r"/api/admin/plan-requests/(\d+)/(approve|decline)", operator=True)
    def plan_decide(req):
        from lib.shell import audit, mail
        p = req.db.execute("SELECT * FROM plan_requests WHERE id=? AND status='pending'", (int(req.params[0]),)).fetchone()
        if not p:
            raise Refused(404, "not_found", "No such request waiting.")
        approve = req.params[1] == "approve"
        req.db.execute("UPDATE plan_requests SET status=? WHERE id=?", ("approved" if approve else "declined", p["id"]))
        if approve:
            req.db.execute("UPDATE orgs SET plan=?, trial_ends=NULL WHERE id=?", (p["plan"], p["org_id"]))
        audit.log(req.db, p["org_id"], None, "plan_changed" if approve else "plan_change_declined", {"to": p["plan"], "by": "operator"})
        for (email,) in req.db.execute("SELECT email FROM users WHERE org_id=? AND role='owner'", (p["org_id"],)).fetchall():
            mail.send(req.db, cfg, email, "Your plan request", "Your practice is now on the " + PLAN_NAMES.get(p["plan"], p["plan"]) + " plan." if approve else "We could not change your plan. Reply to this email and we will explain.")
        return {"ok": True}

    @app.route("POST", r"/api/admin/tickets/(\d+)/(reply|close)", operator=True)
    def ticket_act(req):
        from lib.shell import mail
        t = req.db.execute("SELECT * FROM support_tickets WHERE id=?", (int(req.params[0]),)).fetchone()
        if not t:
            raise Refused(404, "not_found", "No such support request.")
        if req.params[1] == "close":
            req.db.execute("UPDATE support_tickets SET status='closed' WHERE id=?", (t["id"],))
            return {"ok": True}
        text = str(req.json().get("text") or "").strip()[:4000]
        if not text:
            raise Refused(400, "bad_ticket", "Write the reply first.")
        req.db.execute("UPDATE support_tickets SET reply=?, replied_at=?, status='answered' WHERE id=?", (text, time.time(), t["id"]))
        mail.send(req.db, cfg, t["email"], "Re: " + t["subject"], text)
        return {"ok": True}


def make_app(db_path, secure_cookies=False, cfg=None, proxy_hops=0):
    template = (HERE / "template.html").read_text()
    app = web.App(db_path, cfg or CFG, SCHEMA, page=lambda nonce: template.replace("__NONCE__", nonce), secure_cookies=secure_cookies, page_path="/app",
                  added={"documents": {"from_client": "INTEGER NOT NULL DEFAULT 0"}, "orgs": {"letter_template": "TEXT", "chase": "TEXT"}, "requests": {"escalated": "REAL"}}, proxy_hops=proxy_hops)
    if ("documents", "from_client") in app.new_columns:       # an older database: mark what its clients had already sent
        db = store.connect(db_path)
        db.execute("UPDATE documents SET from_client=1 WHERE uploaded_by IN (SELECT id FROM users WHERE role='client')")
        db.close()
    business_routes(app)

    def listing(req):
        rows = req.db.execute("SELECT c.*, (SELECT COUNT(*) FROM documents d WHERE d.company_id=c.id AND d.status='accepted') AS accepted, "
                              "(SELECT COUNT(*) FROM documents d WHERE d.company_id=c.id AND d.status IN ('held','rejected')) AS attention "
                              "FROM companies c WHERE c.org_id=? ORDER BY c.id", (req.session["org_id"],)).fetchall()
        work = {c["id"]: c for c in work_for(req.db, req.session["org_id"], dt.date.today(), {"id": req.session["user_id"], "role": req.session["role"]})["clients"]}
        carried = ("assignee_id", "assignee", "target_date", "open_tasks", "overdue", "next_due", "waiting_on")
        return {"companies": [{**as_company(r), "accepted": r["accepted"], "attention": r["attention"], **{k: work[r["id"]][k] for k in carried},
                               "onboarding": {k: v for k, v in onboarding_of(req.db, r["id"]).items() if k in ("done", "of")}} for r in rows], "limit": plan(req)["clients"]}

    app.route("GET", "/api/companies")(listing)

    # ---- work across all clients: who is waiting on whom, what is due, who has it
    @app.route("GET", "/api/work")
    def work(req):
        return work_for(req.db, req.session["org_id"], dt.date.today(), {"id": req.session["user_id"], "role": req.session["role"]},
                        email_on=req.app.cfg.get("email", {}).get("backend", "off") != "off")

    @app.route("POST", r"/api/companies/(\d+)/work")
    def work_assign(req):
        row = company_row(req, req.params[0])
        open_for_changes(req.db, req.session["org_id"])
        b = req.json()
        now = req.db.execute("SELECT assignee_id, target_date FROM work WHERE company_id=?", (row["id"],)).fetchone()
        who, target = (now["assignee_id"], now["target_date"]) if now else (None, None)
        if "assignee_id" in b:
            who = b["assignee_id"]
            if who is not None and (isinstance(who, bool) or not isinstance(who, int) or not req.db.execute(
                    "SELECT 1 FROM users WHERE id=? AND org_id=? AND role IN ('owner','staff')", (who, req.session["org_id"])).fetchone()):
                raise Refused(400, "bad_assignee", "Choose someone who works at this practice.")
        if "target_date" in b:
            target = b["target_date"]
            if target is not None:
                try:
                    if not isinstance(target, str) or not 2000 <= acc.day(target).year <= 2100 or acc.day(target).isoformat() != target:
                        raise ValueError
                except ValueError:
                    raise Refused(400, "bad_date", "Give the target date as a real day.")
        req.db.execute("INSERT OR REPLACE INTO work(company_id, assignee_id, target_date, by_name, at) VALUES(?,?,?,?,?)", (row["id"], who, target, req.session["name"], time.time()))
        req.log("work_assigned", {"client": row["id"], "assignee": who, "target": target})
        return {"ok": True}

    @app.route("POST", r"/api/companies/(\d+)/work/done")
    def work_done(req):
        row = company_row(req, req.params[0])
        open_for_changes(req.db, req.session["org_id"])
        b = req.json()
        if b.get("key") not in [k for k, _, _ in FILING] or not isinstance(b.get("done"), bool):
            raise Refused(400, "bad_key", "Say which filing, and whether it is done.")
        if b["done"]:
            req.db.execute("INSERT OR REPLACE INTO work_done(company_id, key, by_name, at) VALUES(?,?,?,?)", (row["id"], b["key"], req.session["name"], time.time()))
        else:
            req.db.execute("DELETE FROM work_done WHERE company_id=? AND key=?", (row["id"], b["key"]))
        req.log("filing_marked_done" if b["done"] else "filing_marked_not_done", {"client": row["id"], "key": b["key"]})
        return {"ok": True}

    @app.route("GET", "/api/practice/chasing")
    def chasing_get(req):
        return {**chase_of(req.db, req.session["org_id"]), "email_on": req.app.cfg.get("email", {}).get("backend", "off") != "off"}

    @app.route("POST", "/api/practice/chasing", owner=True)
    def chasing_set(req):
        b, new = req.json(), chase_of(req.db, req.session["org_id"])
        for key, low, high in (("every_days", 1, 30), ("limit", 1, 10)):
            if key in b:
                if isinstance(b[key], bool) or not isinstance(b[key], int) or not low <= b[key] <= high:
                    raise Refused(400, "bad_setting", f"Give a whole number from {low} to {high}.")
                new[key] = b[key]
        for key in ("on", "tell_staff"):
            if key in b:
                if not isinstance(b[key], bool):
                    raise Refused(400, "bad_setting", "Say yes or no.")
                new[key] = b[key]
        req.db.execute("UPDATE orgs SET chase=? WHERE id=?", (json.dumps(new), req.session["org_id"]))
        req.log("chasing_settings_changed", new)
        return {**new, "email_on": req.app.cfg.get("email", {}).get("backend", "off") != "off"}

    @app.route("POST", "/api/companies")
    def add(req):
        return 201, {"id": create_company(req, req.json())}

    @app.route("POST", "/api/sample")
    def sample(req):
        files, expected = make_company.generate(7, bool(req.json().get("vat")))
        cid = create_company(req, expected["company"])
        out = ingest(req, company_row(req, cid), "sample-documents.zip", make_company.bundle(files))
        return 201, {"id": cid, "counts": out["counts"]}

    @app.route("DELETE", r"/api/companies/(\d+)", owner=True)
    def remove(req):
        row = company_row(req, req.params[0])
        req.db.execute("DELETE FROM companies WHERE id=?", (row["id"],))
        req.log("client_deleted", {"client": row["id"], "name": row["name"]})
        return {"ok": True}

    @app.route("POST", r"/api/companies/(\d+)/documents")
    def upload(req):
        row = company_row(req, req.params[0])
        name = urllib.parse.unquote(req.headers.get("X-Filename", ""))[:200]
        if not name:
            raise Refused(400, "no_file_name", "Send the file name in X-Filename.")
        return 201, ingest(req, row, name, req.body)

    @app.route("GET", r"/api/companies/(\d+)/documents")
    def documents(req):
        row = company_row(req, req.params[0])
        out = []
        for d in req.db.execute("SELECT id, name, kind, status, issues, parsed, size FROM documents WHERE company_id=? ORDER BY (status='accepted'), id LIMIT 5000", (row["id"],)):
            p = json.loads(d["parsed"]) if d["parsed"] else {}
            about = (f"{p.get('id')} · {p.get('issue_date')} · {p.get('customer') if d['kind'] == 'sales_invoice' else p.get('supplier')}" if "issue_date" in p
                     else f"{p['from']} to {p['to']} · {len(p['lines'])} lines" if "lines" in p else f"{len(p['rows'])} rows" if "rows" in p else "")
            out.append({"id": d["id"], "name": d["name"], "kind": KIND_LABEL[d["kind"]], "status": d["status"], "issues": json.loads(d["issues"]), "about": about,
                        "amount": p.get("payable") if "issue_date" in p else None, "scan": p.get("scan") if d["status"] == "held" else None})
        return {"documents": out}

    @app.route("DELETE", r"/api/companies/(\d+)/documents")
    def clear_rejected(req):
        row = company_row(req, req.params[0])
        n = req.db.execute("DELETE FROM documents WHERE company_id=? AND status='rejected'", (row["id"],)).rowcount
        req.db.execute("UPDATE companies SET version=version+1 WHERE id=?", (row["id"],))
        req.log("rejected_files_cleared", {"client": row["id"], "files": n})
        return {"removed": n}

    def document(req):
        d = req.db.execute("SELECT d.* FROM documents d JOIN companies c ON c.id=d.company_id WHERE d.id=? AND c.org_id=?", (int(req.params[0]), req.session["org_id"])).fetchone()
        if not d:
            raise Refused(404, "not_found", "No such document.")
        return d

    @app.route("DELETE", r"/api/documents/(\d+)")
    def remove_document(req):
        d = document(req)
        req.db.execute("DELETE FROM documents WHERE id=?", (d["id"],))
        req.db.execute("UPDATE companies SET version=version+1 WHERE id=?", (d["company_id"],))
        req.log("document_deleted", {"client": d["company_id"], "name": d["name"]})
        return {"ok": True}

    @app.route("POST", r"/api/documents/(\d+)/confirm")
    def confirm(req):
        d = document(req)
        if d["status"] != "held" or "scan" not in json.loads(d["parsed"] or "{}"):
            raise Refused(409, "nothing_to_confirm", "Only a scanned invoice that is waiting can be confirmed.")
        row = company_row(req, d["company_id"])
        try:
            kind, parsed = scans.confirmed(req.json(), as_company(row))
        except ValueError as why:
            raise Refused(400, "bad_fields", str(why))
        parsed["confirmed_by"] = req.session["name"]
        req.db.execute("UPDATE documents SET kind=?, status='accepted', issues='[]', parsed=? WHERE id=?", (kind, json.dumps(parsed), d["id"]))
        req.db.execute("UPDATE companies SET version=version+1 WHERE id=?", (row["id"],))
        req.log("scanned_invoice_confirmed", {"client": row["id"], "name": d["name"], "number": parsed["id"]})
        return {"ok": True, "kind": KIND_LABEL[kind]}

    @app.route("GET", r"/api/documents/(\d+)/file")
    def download(req):
        d = document(req)
        if d["data"] is None:
            raise Refused(404, "not_kept", "Rejected files are not kept.")
        return 200, bytes(d["data"]), {"Content-Disposition": f"attachment; filename=\"{uploads.clean_name(d['name'])}\""}

    @app.route("GET", r"/api/companies/(\d+)/pack")
    def pack(req):
        return pack_for(req, company_row(req, req.params[0]))[0]

    @app.route("POST", r"/api/companies/(\d+)/steps/([a-z_]+)/decision")
    def decide(req):
        row = company_row(req, req.params[0])
        pack, _ = pack_for(req, row)
        step = next((s for s in pack["steps"] if s["id"] == req.params[1]), None)
        if not step:
            raise Refused(404, "not_found", "No such step.")
        b = req.json()
        state, note = b.get("state"), " ".join(str(b.get("note") or "").split())[:500]
        if state == "clear":
            req.db.execute("DELETE FROM decisions WHERE company_id=? AND step=?", (row["id"], step["id"]))
        elif state in ("approved", "queried"):
            if state == "approved" and pack["blockers"]:
                raise Refused(409, "blocked", "Nothing can be approved while the pack is blocked. Fix the blocking checks first.")
            if state == "queried" and not note:
                raise Refused(400, "note_needed", "Write the question first.")
            req.db.execute("INSERT OR REPLACE INTO decisions(company_id, step, state, note, fingerprint, by_name, at) VALUES(?,?,?,?,?,?,?)",
                           (row["id"], step["id"], state, note, step["fingerprint"], req.session["name"], time.time()))
        else:
            raise Refused(400, "bad_state", "Choose approved, queried or clear.")
        req.log("step_" + state, {"client": row["id"], "step": step["id"]})
        return pack_for(req, row)[0]

    @app.route("GET", r"/api/companies/(\d+)/report\.html")
    def report(req):
        row = company_row(req, req.params[0])
        req.log("report_downloaded", {"client": row["id"]})
        return 200, report_html(pack_for(req, row)[0], req.session["org_name"]), {"Content-Type": "text/html; charset=utf-8",
                                                                                 "Content-Disposition": f"attachment; filename=\"year-end-pack-{row['id']}.html\""}

    @app.route("GET", r"/api/companies/(\d+)/ledger\.csv")
    def ledger(req):
        row = company_row(req, req.params[0])
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["Date", "Account", "Debit", "Credit", "Document", "Memo"])
        safe = lambda s: "'" + s if s[:1] in "=+-@\t\r" else s
        for l in pack_for(req, row)[1]:
            writer.writerow([l["date"], safe(l["account"]), f"{l['debit']:.2f}", f"{l['credit']:.2f}", safe(l["document"]), safe(l["memo"])])
        req.log("ledger_downloaded", {"client": row["id"]})
        return 200, out.getvalue(), {"Content-Type": "text/csv; charset=utf-8", "Content-Disposition": f"attachment; filename=\"ledger-{row['id']}.csv\""}

    # ---- the practice's side of working with its client
    @app.route("POST", r"/api/companies/(\d+)/client-invites")
    def client_invite(req):
        row = company_row(req, req.params[0])
        from lib.shell import identity, mail
        b = req.json()
        email, name = str(b.get("email") or "").strip().lower(), " ".join(str(b.get("name") or "").split())[:80]
        if email and not identity.EMAIL.fullmatch(email):
            raise Refused(400, "bad_email", "Give a valid email address, or leave it empty and pass the link on yourself.")
        if b.get("template"):
            chosen = next((t for t in TEMPLATES if t["id"] == b["template"]), None)
            if not chosen:
                raise Refused(400, "bad_request", "Choose a checklist.")
            open_for_changes(req.db, req.session["org_id"])
            if not req.db.execute("SELECT 1 FROM requests WHERE company_id=?", (row["id"],)).fetchone():       # waiting for them at their first sign-in
                for item in chosen["items"]:
                    req.db.execute("INSERT INTO requests(company_id, title, detail, created_by, at) VALUES(?,?,?,?,?)", (row["id"], item["title"], item["detail"], req.session["name"], time.time()))
        code = identity.create_invite(req.db, req.session, "client", scope_id=row["id"])
        base = SITE.get("base_url") or (("https" if req.app.secure else "http") + "://" + req.headers.get("Host", "localhost"))
        link = base.rstrip("/") + "/app#join-" + code
        emailed = bool(email) and mail.send(req.db, req.app.cfg, email, f"{req.session['org_name']} has invited you", (f"Hello {name},\n\n" if name else "") +
            f"{req.session['org_name']} is preparing the accounts for {row['name']} and would like you to send documents and answer questions online.\n\n"
            f"Open this link to create your account: {link}\n\nYour invite code is: {code}\n\nIt works once, for seven days.")
        return 201, {"code": code, "link": link, "emailed": emailed}

    @app.route("GET", r"/api/invite/([A-Za-z0-9_-]{8,24})", auth=False)
    def invite_open(req):
        from lib.shell import identity
        d = identity.invite_details(req.db, req.params[0])
        company = req.db.execute("SELECT name FROM companies WHERE id=?", (d["scope_id"],)).fetchone() if d["scope_id"] else None
        return {"practice": d["name"], "role": d["role"], "company": company["name"] if company else None}

    @app.route("DELETE", r"/api/companies/(\d+)/clients/(\d+)")
    def client_remove(req):
        row = company_row(req, req.params[0])
        gone = req.db.execute("DELETE FROM users WHERE id=? AND role='client' AND scope_id=? AND org_id=?", (int(req.params[1]), row["id"], req.session["org_id"])).rowcount
        if not gone:
            raise Refused(404, "not_found", "No such client sign-in.")
        req.log("client_access_removed", {"client": row["id"], "user": int(req.params[1])})
        return {"ok": True}

    @app.route("GET", r"/api/companies/(\d+)/onboarding")
    def onboarding_get(req):
        row = company_row(req, req.params[0])
        template = req.db.execute("SELECT letter_template FROM orgs WHERE id=?", (req.session["org_id"],)).fetchone()[0]
        return {**onboarding_of(req.db, row["id"]), "form": FORM, "letter_template": template or ""}

    @app.route("POST", r"/api/companies/(\d+)/onboarding/letter")
    def onboarding_letter(req):
        row = company_row(req, req.params[0])
        open_for_changes(req.db, req.session["org_id"])
        text = str(req.json().get("text") or "").strip()
        if not 200 <= len(text) <= 20000:
            raise Refused(400, "bad_letter", "Paste the whole engagement letter: between 200 and 20,000 characters.")
        sha = hashlib.sha256(text.encode()).hexdigest()
        before = req.db.execute("SELECT letter_sha FROM onboarding WHERE company_id=?", (row["id"],)).fetchone()
        if before and before["letter_sha"] == sha:
            return {"changed": False, **onboarding_of(req.db, row["id"])}
        onboarding_set(req.db, row["id"], letter_text=text, letter_sha=sha, letter_by=req.session["name"], letter_at=time.time())
        req.log("engagement_letter_sent", {"client": row["id"], "letter": sha[:12]})
        from lib.shell import mail
        for email in client_emails(req.db, row["id"]):
            mail.send(req.db, req.app.cfg, email, "Your engagement letter is ready", f"{req.session['org_name']} has sent the engagement letter for {row['name']}.\n\nSign in to read and accept it.")
        return {"changed": True, **onboarding_of(req.db, row["id"])}

    @app.route("GET", r"/api/companies/(\d+)/onboarding/letter.txt")
    def onboarding_letter_copy(req):
        row = company_row(req, req.params[0])
        return letter_copy(row["name"], onboarding_of(req.db, row["id"]))

    @app.route("POST", r"/api/companies/(\d+)/onboarding/record")
    def onboarding_record(req):
        row = company_row(req, req.params[0])
        open_for_changes(req.db, req.session["org_id"])
        b, now = req.json(), time.time()
        clean = lambda v, n: " ".join(str(v or "").split())[:n]
        if "id_check" in b:
            if b["id_check"] is None:
                onboarding_set(req.db, row["id"], id_check=None)
                req.log("identity_check_record_cleared", {"client": row["id"]})
            else:
                c = b["id_check"] if isinstance(b["id_check"], dict) else {}
                method, risk = clean(c.get("method"), 160), c.get("risk")
                if len(method) < 3 or risk not in RISK:
                    raise Refused(400, "bad_record", "Say how identity was checked, and choose a risk level.")
                onboarding_set(req.db, row["id"], id_check=json.dumps({"method": method, "risk": risk, "note": clean(c.get("note"), 400), "by": req.session["name"], "at": now}))
                req.log("identity_check_recorded", {"client": row["id"], "risk": risk})
        for key in ("authorisation", "clearance"):
            if key in b:
                c = b[key] if isinstance(b[key], dict) else {}
                if c.get("state") not in PROGRESS:
                    raise Refused(400, "bad_record", "Choose where this stands.")
                onboarding_set(req.db, row["id"], **{key: json.dumps({"state": c["state"], "note": clean(c.get("note"), 400), "by": req.session["name"], "at": now})})
                req.log(key + "_recorded", {"client": row["id"], "state": c["state"]})
        return onboarding_of(req.db, row["id"])

    @app.route("POST", "/api/practice/letter", owner=True)
    def letter_template(req):
        text = str(req.json().get("text") or "").strip()
        if len(text) > 20000:
            raise Refused(400, "bad_letter", "The letter is too long: 20,000 characters at most.")
        req.db.execute("UPDATE orgs SET letter_template=? WHERE id=?", (text or None, req.session["org_id"]))
        req.log("letter_template_changed")
        return {"ok": True}

    @app.route("POST", "/api/portal/details", client=True)
    def portal_details(req):
        row = portal_company(req)
        open_for_changes(req.db, req.session["org_id"])
        given = req.json().get("values")
        if not isinstance(given, dict):
            raise Refused(400, "bad_details", "Send the answers.")
        out = {}
        for f in FORM:
            value = str(given.get(f["id"]) or "").strip()[:500]
            if f.get("required") and not value:
                raise Refused(400, "bad_details", f"Fill in: {f['label']}.")
            if value and f.get("pattern") and not re.fullmatch(f["pattern"], value):
                raise Refused(400, "bad_details", f"{f['label']}: {f['hint'][0].lower() + f['hint'][1:]}.")
            if value and f.get("choices") and value not in f["choices"]:
                raise Refused(400, "bad_details", f"{f['label']}: choose one of the answers.")
            out[f["id"]] = value
        onboarding_set(req.db, row["id"], details=json.dumps(out), details_by=req.session["name"], details_at=time.time())
        req.log("client_details_given", {"client": row["id"]})
        return {"ok": True}

    @app.route("POST", "/api/portal/letter/accept", client=True)
    def portal_letter_accept(req):
        row = portal_company(req)
        open_for_changes(req.db, req.session["org_id"])
        current = req.db.execute("SELECT letter_sha FROM onboarding WHERE company_id=?", (row["id"],)).fetchone()
        if not current or not current["letter_sha"]:
            raise Refused(404, "no_letter", "No engagement letter has been sent yet.")
        b = req.json()
        if b.get("letter") != current["letter_sha"][:12]:      # the practice changed the letter while this screen was open
            raise Refused(409, "letter_changed", "The letter has changed. Reload and read it again.")
        if b.get("agree") is not True or " ".join(str(b.get("name") or "").split()).lower() != req.session["name"].lower():
            raise Refused(400, "not_confirmed", "Tick the box and type your full name exactly as on your account.")
        onboarding_set(req.db, row["id"], accepted_name=req.session["name"], accepted_sha=current["letter_sha"], accepted_at=time.time(), accepted_email=req.session["email"])
        req.log("engagement_letter_accepted", {"client": row["id"], "letter": current["letter_sha"][:12]})
        return {"ok": True}

    @app.route("GET", "/api/portal/letter.txt", client=True)
    def portal_letter_copy(req):
        row = portal_company(req)
        return letter_copy(row["name"], onboarding_of(req.db, row["id"]))

    @app.route("POST", "/api/practice/welcome", owner=True)
    def welcome_note(req):
        note = str(req.json().get("note") or "").strip()[:600]
        req.db.execute("UPDATE orgs SET client_welcome=? WHERE id=?", (note or None, req.session["org_id"]))
        req.log("client_welcome_note_changed")
        return {"note": note}

    @app.route("POST", "/api/portal/welcome/hide", client=True)
    def welcome_hide(req):
        req.db.execute("UPDATE users SET welcome_hidden=1 WHERE id=?", (req.session["user_id"],))
        return {"ok": True}

    @app.route("GET", r"/api/companies/(\d+)/requests")
    def requests_list(req):
        row = company_row(req, req.params[0])
        people = [dict(r) for r in req.db.execute("SELECT id, name, email, created AS joined, totp_on AS two_step FROM users WHERE role='client' AND scope_id=? ORDER BY id", (row["id"],))]
        note = req.db.execute("SELECT client_welcome FROM orgs WHERE id=?", (req.session["org_id"],)).fetchone()[0]
        return {"requests": request_rows(req.db, row["id"]), "client_users": len(people), "clients": people, "welcome_note": note or ""}

    @app.route("POST", r"/api/companies/(\d+)/requests")
    def request_add(req):
        row = company_row(req, req.params[0])
        b = req.json()
        open_for_changes(req.db, req.session["org_id"])
        title, detail, due = " ".join(str(b.get("title") or "").split())[:120], str(b.get("detail") or "").strip()[:1000], str(b.get("due") or "")[:10] or None
        if not title:
            raise Refused(400, "bad_request", "Give the request a short title.")
        if due:
            try:
                acc.day(due)
            except ValueError:
                raise Refused(400, "bad_request", "The due date cannot be read.")
        rid = req.db.execute("INSERT INTO requests(company_id, title, detail, due, created_by, at) VALUES(?,?,?,?,?,?)", (row["id"], title, detail, due, req.session["name"], time.time())).lastrowid
        from lib.shell import mail
        for email in client_emails(req.db, row["id"]):
            mail.send(req.db, req.app.cfg, email, f"{req.session['org_name']} needs something from you", f"{title}\n\n{detail}\n\nSign in to answer.")
        req.log("client_request_sent", {"client": row["id"], "request": rid})
        return 201, {"id": rid}

    @app.route("GET", "/api/request-templates")
    def templates(req):
        return {"templates": [{"id": t["id"], "name": t["name"], "items": len(t["items"])} for t in TEMPLATES]}

    @app.route("POST", r"/api/companies/(\d+)/requests/from-template")
    def request_template(req):
        row = company_row(req, req.params[0])
        b = req.json()
        open_for_changes(req.db, req.session["org_id"])
        chosen = next((t for t in TEMPLATES if t["id"] == b.get("template")), None)
        due = str(b.get("due") or "")[:10] or None
        if not chosen:
            raise Refused(400, "bad_request", "Choose a checklist.")
        if due:
            try:
                acc.day(due)
            except ValueError:
                raise Refused(400, "bad_request", "The due date cannot be read.")
        for item in chosen["items"]:
            req.db.execute("INSERT INTO requests(company_id, title, detail, due, created_by, at) VALUES(?,?,?,?,?,?)", (row["id"], item["title"], item["detail"], due, req.session["name"], time.time()))
        from lib.shell import mail
        for email in client_emails(req.db, row["id"]):
            mail.send(req.db, req.app.cfg, email, f"{req.session['org_name']} needs {len(chosen['items'])} things from you", "\n".join("- " + i["title"] for i in chosen["items"]) + "\n\nSign in to answer.")
        req.log("client_checklist_sent", {"client": row["id"], "checklist": chosen["id"], "requests": len(chosen["items"])})
        return 201, {"sent": len(chosen["items"])}

    @app.route("POST", r"/api/requests/(\d+)/reply")
    def request_reply(req):
        r = one_request(req)
        text = str(req.json().get("text") or "").strip()[:2000]
        if not text:
            raise Refused(400, "empty_answer", "Write the reply first.")
        req.db.execute("INSERT INTO request_messages(request_id, by_name, side, text, at) VALUES(?,?,?,?,?)", (r["id"], req.session["name"], "practice", text, time.time()))
        req.db.execute("UPDATE requests SET status='open', reminders=0, last_reminder=NULL WHERE id=?", (r["id"],))
        from lib.shell import mail
        for email in client_emails(req.db, r["company_id"]):
            mail.send(req.db, req.app.cfg, email, f"{req.session['org_name']} replied: {r['title']}", text + "\n\nSign in to answer.")
        req.log("client_request_replied", {"client": r["company_id"], "request": r["id"]})
        return {"ok": True}

    def one_request(req):
        r = req.db.execute("SELECT r.* FROM requests r JOIN companies c ON c.id=r.company_id WHERE r.id=? AND c.org_id=?", (int(req.params[0]), req.session["org_id"])).fetchone()
        if not r or (req.session["role"] == "client" and r["company_id"] != req.session["scope_id"]):
            raise Refused(404, "not_found", "No such request.")
        return r

    @app.route("POST", r"/api/requests/(\d+)/(close|reopen)")
    def request_state(req):
        r = one_request(req)
        req.db.execute("UPDATE requests SET status=? WHERE id=?", ("closed" if req.params[1] == "close" else "open", r["id"]))
        req.log("client_request_" + ("closed" if req.params[1] == "close" else "reopened"), {"client": r["company_id"], "request": r["id"]})
        return {"ok": True}

    # ---- the client's side: one company, plain words, nothing internal
    def portal_company(req):
        if req.session["role"] != "client":
            raise Refused(403, "clients_only", "This page is for the practice's clients.")
        row = req.db.execute("SELECT * FROM companies WHERE id=? AND org_id=?", (req.session["scope_id"], req.session["org_id"])).fetchone()
        if not row:
            raise Refused(404, "not_found", "Your accountant has removed this company.")
        return row

    @app.route("GET", "/api/portal", client=True)
    def portal(req):
        row = portal_company(req)
        pack, _ = pack_for(req, row)
        ready = pack["status"] == "signed_off"
        uploads = [{"name": d["name"], "status": CLIENT_WORDS[d["status"]], "why": json.loads(d["issues"])[:1] if d["status"] == "rejected" else []}
                   for d in req.db.execute("SELECT name, status, issues FROM documents d WHERE company_id=? AND from_client=1 ORDER BY id DESC LIMIT 200", (row["id"],))]
        mine = req.db.execute("SELECT u.welcome_hidden, o.client_welcome FROM users u JOIN orgs o ON o.id=u.org_id WHERE u.id=?", (req.session["user_id"],)).fetchone()
        asked = request_rows(req.db, row["id"])
        state = onboarding_of(req.db, row["id"])
        sha = req.db.execute("SELECT letter_sha FROM onboarding WHERE company_id=?", (row["id"],)).fetchone()
        ob = {"form": FORM, "details": state["details"], "missing": state["missing"], "letter": {**state["letter"], "id": sha["letter_sha"][:12]} if state["letter"] else None}
        first = [{"title": "Create your account", "detail": "Done.", "done": True},
                 {"title": "Tell us about the company", "detail": "A short form below. It saves your accountant asking by email.", "done": state["steps"][0]["done"]},
                 *([{"title": "Accept the engagement letter", "detail": "Read it below, then type your name to accept.", "done": state["steps"][1]["done"]}] if state["letter"] else []),
                 {"title": "Answer the questions", "detail": "Each question is listed below. Answer in words, attach a document, or both." if asked else "Nothing yet. Questions will appear here.",
                  "done": any(r["answered_by"] == req.session["name"] for r in asked)},
                 {"title": "Send your first document", "detail": "Use Take a photo or Choose files. Send things as you get them, not all at the year end.", "done": bool(req.db.execute("SELECT 1 FROM documents WHERE company_id=? AND uploaded_by=? AND status!='rejected' LIMIT 1", (row["id"], req.session["user_id"])).fetchone())},
                 {"title": "Turn on two-step sign-in", "detail": "On the Account screen. It keeps your company's records safe if your password leaks.", "done": bool(req.session["totp_on"])}]
        welcome = {"note": mine["client_welcome"] or "", "steps": first, "done": sum(s["done"] for s in first), "hidden": bool(mine["welcome_hidden"]) or all(s["done"] for s in first)}
        return {"practice": req.session["org_name"], "welcome": welcome, "onboarding": ob, "company": {"name": row["name"], "period_from": row["period_from"], "period_to": row["period_to"]},
                "requests": [{k: r[k] for k in ("id", "title", "detail", "due", "status", "asked_by", "answer", "answered_at", "documents", "messages")} for r in request_rows(req.db, row["id"])],
                "uploads": uploads, "dates": pack["timeline"],
                "approval": {"ready": ready, "given": pack["client_approval"],
                             "figures": {k: pack["kpis"][k] for k in ("turnover", "profit_before_tax", "corporation_tax", "net_assets")} if ready else None}}

    @app.route("POST", "/api/portal/documents", client=True)
    def portal_upload(req):
        row = portal_company(req)
        name = urllib.parse.unquote(req.headers.get("X-Filename", ""))[:200]
        if not name:
            raise Refused(400, "no_file_name", "Send the file name in X-Filename.")
        linked = None
        if req.headers.get("X-Request"):
            linked = req.db.execute("SELECT id FROM requests WHERE id=? AND company_id=?", (int(req.headers["X-Request"]) if req.headers["X-Request"].isdigit() else -1, row["id"])).fetchone()
            if not linked:
                raise Refused(404, "not_found", "No such request.")
        before = req.db.execute("SELECT COALESCE(MAX(id), 0) FROM documents WHERE company_id=?", (row["id"],)).fetchone()[0]
        out = ingest(req, row, name, req.body)
        if linked:
            for d in req.db.execute("SELECT id FROM documents WHERE company_id=? AND id>? AND status!='rejected'", (row["id"], before)).fetchall():
                req.db.execute("INSERT INTO request_documents(request_id, document_id) VALUES(?,?)", (linked["id"], d["id"]))
        return 201, {"results": [{"name": r["name"], "status": CLIENT_WORDS[r["status"]], "why": r["issues"][:1] if r["status"] == "rejected" else []} for r in out["results"][:50]]}

    @app.route("POST", r"/api/portal/requests/(\d+)/answer", client=True)
    def portal_answer(req):
        portal_company(req)
        r = one_request(req)
        text = str(req.json().get("text") or "").strip()[:2000]
        attached = req.db.execute("SELECT COUNT(*) FROM request_documents WHERE request_id=?", (r["id"],)).fetchone()[0]
        if r["status"] == "closed":
            raise Refused(409, "closed", "Your accountant has closed this request.")
        if not text and not attached:
            raise Refused(400, "empty_answer", "Write an answer or attach a document first.")
        record_answer(req.db, r["id"], req.session["name"], text)
        tell_staff_of_answer(req.db, req.app.cfg, r, req.session["name"])
        req.log("client_request_answered", {"client": r["company_id"], "request": r["id"]})
        return {"ok": True}

    # ---- a link that needs no sign-in: it opens one request and nothing else
    def by_link(req):
        r = req.db.execute("SELECT r.*, c.org_id, c.name AS company, o.name AS practice, o.plan, o.accent FROM request_links l JOIN requests r ON r.id=l.request_id JOIN companies c ON c.id=r.company_id "
                           "JOIN orgs o ON o.id=c.org_id WHERE l.token_hash=? AND l.expires>?", (hashlib.sha256(req.params[0].encode()).hexdigest(), time.time())).fetchone()
        if not r or r["status"] == "closed":
            raise Refused(404, "not_found", "This link has expired or the request is closed. Ask your accountant for a new one.")
        req.session = {"user_id": None, "org_id": r["org_id"], "plan": r["plan"], "name": "Link", "role": "link", "org_name": r["practice"]}
        return r

    @app.route("POST", r"/api/requests/(\d+)/link")
    def link_make(req):
        r = one_request(req)
        token = __import__("secrets").token_urlsafe(32)
        req.db.execute("INSERT INTO request_links(token_hash, request_id, expires) VALUES(?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), r["id"], time.time() + 7 * 86400))
        req.log("client_link_made", {"client": r["company_id"], "request": r["id"]})
        return 201, {"token": token, "days": 7}

    @app.route("GET", r"/api/link/([A-Za-z0-9_-]{30,80})", auth=False)
    def link_open(req):
        r = by_link(req)
        row = next(x for x in request_rows(req.db, r["company_id"]) if x["id"] == r["id"])
        return {"practice": r["practice"], "company": r["company"], "accent": r["accent"], "request": {k: row[k] for k in ("title", "detail", "due", "status", "asked_by", "documents", "messages")}}

    @app.route("POST", r"/api/link/([A-Za-z0-9_-]{30,80})/answer", auth=False)
    def link_answer(req):
        r = by_link(req)
        b = req.json()
        text, name = str(b.get("text") or "").strip()[:2000], " ".join(str(b.get("name") or "").split())[:80]
        attached = req.db.execute("SELECT COUNT(*) FROM request_documents WHERE request_id=?", (r["id"],)).fetchone()[0]
        if not name or (not text and not attached):
            raise Refused(400, "empty_answer", "Give your name, and write an answer or attach a document.")
        record_answer(req.db, r["id"], name + " (by link)", text)
        tell_staff_of_answer(req.db, req.app.cfg, r, name + " (by link)")
        req.log("client_request_answered", {"client": r["company_id"], "request": r["id"], "by": "link"})
        return {"ok": True}

    @app.route("POST", r"/api/link/([A-Za-z0-9_-]{30,80})/documents", auth=False)
    def link_upload(req):
        r = by_link(req)
        name = urllib.parse.unquote(req.headers.get("X-Filename", ""))[:200]
        if not name:
            raise Refused(400, "no_file_name", "Send the file name in X-Filename.")
        row = req.db.execute("SELECT * FROM companies WHERE id=?", (r["company_id"],)).fetchone()
        before = req.db.execute("SELECT COALESCE(MAX(id), 0) FROM documents WHERE company_id=?", (row["id"],)).fetchone()[0]
        out = ingest(req, row, name, req.body)
        for d in req.db.execute("SELECT id FROM documents WHERE company_id=? AND id>? AND status!='rejected'", (row["id"], before)).fetchall():
            req.db.execute("INSERT INTO request_documents(request_id, document_id) VALUES(?,?)", (r["id"], d["id"]))
        return 201, {"results": [{"name": x["name"], "status": CLIENT_WORDS[x["status"]], "why": x["issues"][:1] if x["status"] == "rejected" else []} for x in out["results"][:50]]}

    # ---- the app on a phone's home screen
    @app.route("GET", "/manifest.webmanifest", auth=False)
    def manifest(req):
        return 200, MANIFEST, {"Content-Type": "application/manifest+json"}

    @app.route("GET", "/icon.svg", auth=False)
    def icon(req):
        return 200, ICON, {"Content-Type": "image/svg+xml", "Cache-Control": "max-age=86400"}

    @app.route("GET", "/sw.js", auth=False)
    def worker(req):
        # a worker lives under the policy sent with its own script: it must be allowed to fetch the page from this server, and nothing else
        return 200, WORKER, {"Content-Type": "text/javascript", "Content-Security-Policy": "default-src 'none'; connect-src 'self'"}

    @app.route("POST", "/api/portal/approve", client=True)
    def portal_approve(req):
        row = portal_company(req)
        pack, _ = pack_for(req, row)
        b = req.json()
        if pack["status"] != "signed_off":
            raise Refused(409, "not_ready", "Your accountant has not finished the accounts yet.")
        if b.get("agree") is not True or " ".join(str(b.get("name") or "").split()).lower() != req.session["name"].lower():
            raise Refused(400, "not_confirmed", "Tick the box and type your full name exactly as on your account.")
        req.db.execute("INSERT OR REPLACE INTO client_approvals(company_id, by_name, at, fingerprint) VALUES(?,?,?,?)", (row["id"], req.session["name"], time.time(), pack_print(pack)))
        req.log("client_approved_accounts", {"client": row["id"]})
        return {"ok": True}

    @app.route("GET", "/api/export", owner=True)
    def export(req):
        org = req.session["org_id"]
        companies = [as_company(r) for r in req.db.execute("SELECT * FROM companies WHERE org_id=?", (org,))]
        for c in companies:
            c["documents"] = [dict(r) for r in req.db.execute("SELECT name, kind, status, size, sha256 FROM documents WHERE company_id=?", (c["id"],))]
            c["decisions"] = [dict(r) for r in req.db.execute("SELECT step, state, note, by_name, at FROM decisions WHERE company_id=?", (c["id"],))]
            c["onboarding"] = {k: v for k, v in onboarding_of(req.db, c["id"]).items() if k != "steps"}
            w = req.db.execute("SELECT w.assignee_id, u.name AS assignee, w.target_date FROM work w LEFT JOIN users u ON u.id=w.assignee_id WHERE w.company_id=?", (c["id"],)).fetchone()
            c["work"] = dict(w) if w else {"assignee_id": None, "assignee": None, "target_date": None}
            c["work_done"] = [dict(r) for r in req.db.execute("SELECT key, by_name, at FROM work_done WHERE company_id=? ORDER BY key", (c["id"],))]
        from lib.shell import audit, identity
        req.log("data_exported")
        body = {"practice": req.session["org_name"], "members": identity.members(req.db, org), "clients": companies, "audit": audit.recent(req.db, org, 5000)}
        return 200, json.dumps(body, indent=1), {"Content-Type": "application/json", "Content-Disposition": "attachment; filename=\"practice-export.json\""}

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8300)
    parser.add_argument("--db", default=str(HERE / "data" / "app.db"))
    parser.add_argument("--secure-cookies", action="store_true")
    parser.add_argument("--requests-per-minute", type=int)
    parser.add_argument("--email", choices=["off", "outbox", "smtp"], help="override the email setting in product.json")
    parser.add_argument("--proxy-hops", type=int, default=0, help="how many proxies you run in front of this server (0 when served directly); see deploy/README.md")
    parser.add_argument("--chase-minutes", type=float, default=15, help="how often the server itself sends reminders that are due and tells staff when they run out (0 turns this off)")
    parser.add_argument("--cert", help="certificate file: the server then speaks HTTPS itself")
    parser.add_argument("--key", help="private key file for --cert")
    args = parser.parse_args()
    pathlib.Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    cfg = {**CFG, **({"requests_per_minute": args.requests_per_minute} if args.requests_per_minute else {}),
           **({"email": {**CFG["email"], "backend": args.email}} if args.email else {})}
    print(f"step=serve app=accountant url={'https' if args.cert else 'http'}://{args.host}:{args.port} db={args.db} email={cfg['email']['backend']}", flush=True)
    app = make_app(args.db, args.secure_cookies or bool(args.cert), cfg, args.proxy_hops)
    if args.chase_minutes > 0:
        threading.Thread(target=chase_forever, args=(args.db, cfg, args.chase_minutes, threading.Event()), daemon=True).start()
    app.serve(args.host, args.port, args.cert, args.key)
