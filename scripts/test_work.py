#!/usr/bin/env python3
"""Work across clients: the derived task list, assignment, filing marks, and chasing that runs itself.

  test_work.py                  # the checks, against the real server code in-process, plus one real server for the built-in run
  test_work.py --timing 30      # also time GET /api/work for that many sample companies, cold and warm

Every date-dependent check passes a fixed `today` to work_for, so the result does not depend on the day it runs.
"""
import argparse
import datetime as dt
import json
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "accountant"))
from lib import accounting as acc, books  # noqa: E402
from lib.shell import store  # noqa: E402
import server  # noqa: E402

bad = 0
DAY = 86400


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"work check={name} status={'pass' if ok else 'fail'} {detail}".rstrip(), flush=True)


class Site:
    """One app on one database, with helpers that speak to it the way a browser would."""
    def __init__(self, path, email="outbox"):
        self.path = str(path)
        self.cfg = {**server.CFG, "email": {**server.CFG["email"], "backend": email}, "requests_per_minute": 100000}
        self.app = server.make_app(self.path, cfg=self.cfg)

    def call(self, method, path, body=None, who=None):
        status, out, raw = self.app.handle(method, path, {"Content-Type": "application/json", **(who or {})}, json.dumps(body or {}).encode(), "t")
        return status, out, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw)

    def join(self, name, email, practice=None, invite=None):
        status, out, me = self.call("POST", "/api/signup", {"email": email, "password": "a long enough passphrase", "name": name, **({"practice": practice} if practice else {"invite": invite})})
        assert status == 201, me
        db = self.db(); db.execute("UPDATE users SET verified=1 WHERE email=?", (email,)); db.close()
        return {"Cookie": out["Set-Cookie"].split(";")[0], "X-CSRF": me["csrf"]}, db_id(self.path, email)

    def db(self):
        return store.connect(self.path)

    def mail(self, to=None, like="%"):
        db = sqlite3.connect(self.path)
        rows = db.execute("SELECT to_addr, subject, body FROM outbox WHERE subject LIKE ?" + (" AND to_addr=?" if to else "") + " ORDER BY id", (like, to) if to else (like,)).fetchall()
        db.close()
        return rows

    def work(self, org, today, me=None):
        db = self.db()
        try:
            return server.work_for(db, org, today, me or {"id": 0, "role": "owner"})
        finally:
            db.close()


def db_id(path, email):
    db = sqlite3.connect(path)
    try:
        return db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()[0]
    finally:
        db.close()


def sorted_as_promised(tasks):
    """The order the list promises, worked out here separately from the server's own sort."""
    group = lambda t: 0 if t["urgency"] == "overdue" else 2 if t["due"] is None else 1
    for a, b in zip(tasks, tasks[1:]):
        if group(a) > group(b):
            return False, f"{a['key']} before {b['key']}"
        if group(a) == group(b) and a["due"] and b["due"] and a["due"] > b["due"]:
            return False, f"{a['key']} {a['due']} before {b['key']} {b['due']}"
        if group(a) == group(b) == 0 and a["due"] is None and b["due"] is not None:
            return False, f"undated overdue {a['key']} before dated {b['key']}"
    return True, ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--timing", type=int, default=0)
    parser.add_argument("--port", type=int, default=8611)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        site = Site(tmp / "work.db")
        call = site.call
        olive, olive_id = site.join("Olive Owner", "olive@example.com", practice="Work & Co")
        code = call("POST", "/api/invites", {"role": "staff"}, olive)[2]["code"]
        sam, sam_id = site.join("Sam Senior", "sam@example.com", invite=code)
        bob, bob_id = site.join("Bob Other", "bob@example.com", practice="Other & Co")
        org = sqlite3.connect(site.path).execute("SELECT org_id FROM users WHERE id=?", (olive_id,)).fetchone()[0]
        db = site.db(); db.execute("UPDATE orgs SET plan='practice'"); db.close()
        year = {"period_from": "2025-04-01", "period_to": "2026-03-31"}
        plain = call("POST", "/api/companies", {"name": "Plain Ltd", **year}, olive)[2]["id"]
        first = call("POST", "/api/companies", {"name": "First Year Ltd", **year, "first_accounts": True}, olive)[2]["id"]
        today = dt.date(2026, 6, 1)

        # ---- a new client with nothing in it: five onboarding steps and three filing dates
        w = site.work(org, today)
        mine = [t for t in w["tasks"] if t["client_id"] == plain]
        kinds = sorted(t["kind"] for t in mine)
        check("new_client_has_onboarding_and_filing_tasks_only", kinds == ["filing"] * 3 + ["onboarding"] * 5, f"kinds={kinds}")
        check("onboarding_tasks_say_who_they_wait_on", sorted(t["waiting_on"] for t in mine if t["kind"] == "onboarding") == ["client", "client", "practice", "practice", "practice"]
              and all(t["due"] is None and t["urgency"] == "none" and t["go"] == "checks" for t in mine if t["kind"] == "onboarding"))
        pack_dates = acc.filing_deadlines({"year_end": year["period_to"]}, {})
        filing = {t["done_key"]: t for t in mine if t["kind"] == "filing"}
        check("filing_dates_are_the_packs_own", {k: t["due"] for k, t in filing.items()} == {"accounts_filed": pack_dates["companies_house_accounts_due"], "tax_paid": pack_dates["corporation_tax_payment_due"],
                                                                                             "return_filed": pack_dates["company_tax_return_due"]} and filing["accounts_filed"]["due"] == "2026-12-31")
        check("first_accounts_get_no_filing_dates", not [t for t in w["tasks"] if t["client_id"] == first and t["kind"] == "filing"])
        check("keys_are_unique", len({t["key"] for t in w["tasks"]}) == len(w["tasks"]))
        shape = {"key", "client_id", "client", "kind", "title", "detail", "waiting_on", "due", "days_left", "urgency", "assignee_id", "assignee", "go", "done_key"}
        check("task_shape_is_the_agreed_one", all(set(t) == shape for t in w["tasks"]) and set(w) == {"today", "email_on", "me", "staff", "tasks", "clients", "summary"}
              and set(w["clients"][0]) == {"id", "name", "period_to", "open_tasks", "overdue", "next_due", "waiting_on", "assignee_id", "assignee", "target_date"})

        # ---- urgency turns on the date alone
        rid = call("POST", f"/api/companies/{plain}/requests", {"title": "Send the March statement", "detail": "", "due": "2026-06-20"}, olive)[2]["id"]
        got = {}
        for label, day in (("day_after", dt.date(2026, 6, 21)), ("on_the_day", dt.date(2026, 6, 20)), ("fourteen_before", dt.date(2026, 6, 6)), ("fifteen_before", dt.date(2026, 6, 5))):
            t = next(t for t in site.work(org, day)["tasks"] if t["kind"] == "question")
            got[label] = (t["urgency"], t["days_left"])
        check("urgency_boundaries", got == {"day_after": ("overdue", -1), "on_the_day": ("soon", 0), "fourteen_before": ("soon", 14), "fifteen_before": ("later", 15)}, f"got={got}")
        check("question_task_says_no_reminders_yet", next(t for t in site.work(org, today)["tasks"] if t["kind"] == "question")["detail"] == "No reminders sent yet")

        # ---- a client with a year of documents: held files, the pack to review, then the client's approval
        sample = call("POST", "/api/sample", {}, olive)[2]["id"]
        w = site.work(org, today)
        mine = {t["kind"]: t for t in w["tasks"] if t["client_id"] == sample and t["kind"] in ("documents", "review", "approval")}
        check("held_documents_and_review_tasks", mine.get("documents", {}).get("title") == "Check 2 documents held back" and mine["documents"]["go"] == "upload"
              and mine.get("review", {}).get("title") == "Review the pack: 0 of 14 steps approved" and "approval" not in mine, f"got={ {k: v['title'] for k, v in mine.items()} }")
        pack = call("GET", f"/api/companies/{sample}/pack", who=olive)[2]
        db = site.db(); row = db.execute("SELECT * FROM companies WHERE id=?", (sample,)).fetchone()
        check("progress_agrees_with_the_pack_before_review", server.pack_progress(db, row)["status"] == pack["status"] == "ready_for_review"); db.close()
        for n, step in enumerate(pack["steps"]):
            call("POST", f"/api/companies/{sample}/steps/{step['id']}/decision", {"state": "approved", "note": "", "fingerprint": step["fingerprint"]}, olive)
            if n == 3:
                t = next(t for t in site.work(org, today)["tasks"] if t["client_id"] == sample and t["kind"] == "review")
                check("review_task_counts_steps", t["title"] == "Review the pack: 4 of 14 steps approved")
        w = site.work(org, today)
        mine = {t["kind"]: t for t in w["tasks"] if t["client_id"] == sample}
        check("signed_off_pack_waits_for_the_client", "review" not in mine and mine.get("approval", {}).get("waiting_on") == "client" and mine["approval"]["title"] == "Client to approve the accounts")
        db = site.db(); row = db.execute("SELECT * FROM companies WHERE id=?", (sample,)).fetchone()
        check("progress_agrees_with_the_pack_when_signed_off", server.pack_progress(db, row)["status"] == call("GET", f"/api/companies/{sample}/pack", who=olive)[2]["status"] == "signed_off")
        # the kept summary: the books are not rebuilt when nothing changed, and are when the rules' stamp changes
        server._progress.clear(); server._cache.clear()
        real_build, built = books.build, []
        books.build = lambda *a, **k: (built.append(1), real_build(*a, **k))[1]
        server.pack_progress(db, row)
        check("kept_summary_saves_a_rebuild", built == [], f"rebuilds={len(built)}")
        server._progress.clear(); server._cache.clear(); old_stamp, server.STAMP = server.STAMP, "another-stamp"
        server.pack_progress(db, row)
        check("changed_rules_force_a_rebuild", built == [1], f"rebuilds={len(built)}")
        books.build, server.STAMP = real_build, old_stamp
        db.close()
        invite = call("POST", f"/api/companies/{sample}/client-invites", {}, olive)[2]["code"]
        cleo, cleo_id = site.join("Cleo Client", "cleo@example.com", invite=invite)
        check("client_approves", call("POST", "/api/portal/approve", {"name": "Cleo Client", "agree": True}, cleo)[0] == 200)
        check("approved_accounts_leave_the_list", not [t for t in site.work(org, today)["tasks"] if t["client_id"] == sample and t["kind"] in ("approval", "review")])
        doc = call("GET", f"/api/companies/{sample}/documents", who=olive)[2]["documents"]
        gone = next(d for d in doc if d["status"] == "accepted" and d["kind"] != "Opening balances")
        call("DELETE", f"/api/documents/{gone['id']}", who=olive)
        after = {t["kind"]: t for t in site.work(org, today)["tasks"] if t["client_id"] == sample}
        check("changed_figures_reopen_the_review", "review" in after, f"kinds={sorted(after)}")

        # ---- the order, and the totals agree with the list
        call("POST", f"/api/companies/{first}/requests", {"title": "Who is J Halloran?", "detail": "", "due": "2026-05-01"}, olive)
        w = site.work(org, dt.date(2026, 12, 20))
        ok, why = sorted_as_promised(w["tasks"])
        check("sorted_overdue_then_by_date_then_undated", ok and w["tasks"][0]["urgency"] == "overdue" and w["tasks"][0]["due"] == "2026-05-01" and w["tasks"][-1]["due"] is None, why)
        s = w["summary"]
        check("urgency_and_waiting_totals_agree_with_the_list", sum(s["by_urgency"].values()) == len(w["tasks"]) == sum(s["by_waiting"].values())
              and s["by_urgency"]["overdue"] == sum(t["urgency"] == "overdue" for t in w["tasks"]) and s["by_urgency"]["overdue"] >= 2)
        months = [m["month"] for m in s["by_month"]]
        check("six_months_from_this_one", months == ["2026-12", "2027-01", "2027-02", "2027-03", "2027-04", "2027-05"] and s["by_month"][0]["label"] == "Dec"
              and all(m["count"] == sum(1 for t in w["tasks"] if t["due"] and t["due"][:7] == m["month"]) for m in s["by_month"]) and s["by_month"][0]["count"] >= 1, f"months={s['by_month']}")
        check("clients_summary_agrees_with_the_list", all(c["open_tasks"] == sum(t["client_id"] == c["id"] for t in w["tasks"]) and c["overdue"] == sum(t["client_id"] == c["id"] and t["urgency"] == "overdue" for t in w["tasks"])
                                                         and c["next_due"] == min([t["due"] for t in w["tasks"] if t["client_id"] == c["id"] and t["due"]], default=None) for c in w["clients"]))

        # ---- assignment and target date
        A = f"/api/companies/{plain}/work"
        refused = [call("POST", A, {"assignee_id": x}, olive) for x in (bob_id, cleo_id, 99999, "2", True, 1.5)]
        check("assignee_must_work_at_the_practice", [r[0] for r in refused] == [400] * 6 and all(r[2]["error"] == "bad_assignee" for r in refused), f"got={[r[0] for r in refused]}")
        refused = [call("POST", A, {"target_date": x}, olive) for x in ("2026-02-30", "tomorrow", 20260701, "1999-01-01", "2026-7-1")]
        check("target_date_must_be_a_real_day", [r[0] for r in refused] == [400] * 5 and all(r[2]["error"] == "bad_date" for r in refused), f"got={[r[0] for r in refused]}")
        check("staff_can_assign", call("POST", A, {"assignee_id": sam_id, "target_date": "2026-07-15"}, sam)[0] == 200)
        w = site.work(org, today)
        mine = [t for t in w["tasks"] if t["client_id"] == plain]
        target = next((t for t in mine if t["kind"] == "target"), {})
        check("tasks_carry_the_assignee_and_the_target", all(t["assignee_id"] == sam_id and t["assignee"] == "Sam Senior" for t in mine) and target.get("due") == "2026-07-15" and target.get("title") == "Finish the year-end pack"
              and all(t["assignee_id"] is None for t in w["tasks"] if t["client_id"] == first))
        people = {p["name"]: p for p in w["summary"]["by_person"]}
        check("workload_by_person_agrees_with_the_list", set(people) == {"Olive Owner", "Sam Senior", "Nobody yet"} and people["Sam Senior"]["open"] == len(mine) and people["Olive Owner"]["open"] == 0
              and people["Nobody yet"]["open"] == len(w["tasks"]) - len(mine) and sum(p["open"] for p in people.values()) == len(w["tasks"])
              and all(p["overdue"] == sum(t["urgency"] == "overdue" and t["assignee_id"] == p["id"] for t in w["tasks"]) for p in people.values()))
        call("POST", A, {"target_date": None}, olive)
        kept = next(c for c in site.work(org, today)["clients"] if c["id"] == plain)
        check("clearing_one_field_keeps_the_other", kept["assignee_id"] == sam_id and kept["target_date"] is None)
        listed = {c["id"]: c for c in call("GET", "/api/companies", who=olive)[2]["companies"]}
        check("client_list_carries_the_work_fields", listed[plain]["assignee"] == "Sam Senior" and listed[plain]["open_tasks"] == kept["open_tasks"] and listed[plain]["waiting_on"] in ("client", "practice", "nobody")
              and {"assignee_id", "target_date", "overdue", "next_due"} <= set(listed[plain]))
        trail = {e["action"] for e in call("GET", "/api/audit", who=olive)[2]["events"]}
        check("assignment_is_in_the_activity_record", "work_assigned" in trail)

        # ---- marking a filing as done
        D = f"/api/companies/{plain}/work/done"
        check("bad_filing_marks_refused", [call("POST", D, b, olive)[0] for b in ({"key": "everything", "done": True}, {"key": "tax_paid", "done": "yes"}, {"key": "tax_paid"})] == [400, 400, 400])
        call("POST", D, {"key": "accounts_filed", "done": True}, sam)
        left = sorted(t["done_key"] for t in site.work(org, today)["tasks"] if t["client_id"] == plain and t["kind"] == "filing")
        call("POST", D, {"key": "accounts_filed", "done": False}, sam)
        back = sorted(t["done_key"] for t in site.work(org, today)["tasks"] if t["client_id"] == plain and t["kind"] == "filing")
        check("filing_marked_done_leaves_and_returns", left == ["return_filed", "tax_paid"] and back == ["accounts_filed", "return_filed", "tax_paid"])
        call("POST", D, {"key": "tax_paid", "done": True}, sam)
        export = call("GET", "/api/export", who=olive)[2]
        mine = next(c for c in export["clients"] if c["id"] == plain)
        check("export_carries_work_and_filing_marks", mine["work"]["assignee"] == "Sam Senior" and [d["key"] for d in mine["work_done"]] == ["tax_paid"])

        # ---- one practice never sees another's; clients and strangers see none of it
        theirs = call("GET", "/api/work", who=bob)[2]
        check("another_practice_sees_none_of_it", theirs["tasks"] == [] and theirs["clients"] == [] and [u["name"] for u in theirs["staff"]] == ["Bob Other"])
        check("another_practice_cannot_assign_or_mark", [call("POST", A, {"assignee_id": bob_id}, bob)[0], call("POST", D, {"key": "tax_paid", "done": True}, bob)[0]] == [404, 404])
        check("client_and_stranger_refused", [call("GET", "/api/work", who=cleo)[0], call("POST", A, {"assignee_id": None}, cleo)[0], call("GET", "/api/work")[0], call("GET", "/api/practice/chasing", who=cleo)[0]] == [403, 403, 401, 403])
        live = call("GET", "/api/work", who=sam)[2]
        check("route_serves_the_same_list", live["today"] == dt.date.today().isoformat() and live["me"] == {"id": sam_id, "role": "staff"} and live["email_on"] is True and len(live["tasks"]) == len(site.work(org, dt.date.today())["tasks"]))

        # ---- chasing settings
        check("chasing_defaults", call("GET", "/api/practice/chasing", who=sam)[2] == {"on": True, "every_days": 3, "limit": 5, "tell_staff": True, "email_on": True})
        bad_settings = [{"every_days": 0}, {"every_days": 31}, {"every_days": "3"}, {"every_days": True}, {"limit": 11}, {"limit": 0}, {"on": "yes"}, {"tell_staff": 1}]
        check("bad_chasing_settings_refused", [call("POST", "/api/practice/chasing", b, olive)[0] for b in bad_settings] == [400] * len(bad_settings)
              and call("GET", "/api/practice/chasing", who=olive)[2]["every_days"] == 3)
        check("only_the_owner_sets_chasing", call("POST", "/api/practice/chasing", {"every_days": 1}, sam)[2].get("error") == "owner_only")
        check("owner_sets_chasing", call("POST", "/api/practice/chasing", {"every_days": 1, "limit": 2}, olive)[2] == {"on": True, "every_days": 1, "limit": 2, "tell_staff": True, "email_on": True})

    # ---- chasing on its own practice's timing; staff told once when it runs out; staff told of answers
    with tempfile.TemporaryDirectory() as tmp:
        site = Site(pathlib.Path(tmp) / "chase.db")
        call = site.call
        olive, olive_id = site.join("Olive Owner", "olive@example.com", practice="Quick & Co")
        sam, sam_id = site.join("Sam Senior", "sam@example.com", invite=call("POST", "/api/invites", {"role": "staff"}, olive)[2]["code"])
        bob, _ = site.join("Bob Other", "bob@example.com", practice="Slow & Co")
        call("POST", "/api/practice/chasing", {"every_days": 1, "limit": 2}, olive)

        def client(owner, name, email):
            cid = call("POST", "/api/companies", {"name": name, "period_from": "2025-04-01", "period_to": "2026-03-31"}, owner)[2]["id"]
            who, _ = site.join(name.split()[0] + " Client", email, invite=call("POST", f"/api/companies/{cid}/client-invites", {}, owner)[2]["code"])
            return cid, who
        held, held_client = client(olive, "Held Ltd", "held@example.com")              # assigned to Sam
        loose, loose_client = client(olive, "Loose Ltd", "loose@example.com")          # assigned to nobody
        slow, _ = client(bob, "Slow Client Ltd", "slow@example.com")                    # another practice, default timing
        empty = call("POST", "/api/companies", {"name": "Nobody Signed Up Ltd", "period_from": "2025-04-01", "period_to": "2026-03-31"}, olive)[2]["id"]
        call("POST", f"/api/companies/{held}/work", {"assignee_id": sam_id}, olive)
        ask = lambda owner, cid, title, due=None: call("POST", f"/api/companies/{cid}/requests", {"title": title, "detail": "", **({"due": due} if due else {})}, owner)[2]["id"]
        r_held, r_loose, r_slow, r_empty = ask(olive, held, "Held question", "2020-01-01"), ask(olive, loose, "Loose question"), ask(bob, slow, "Slow question"), ask(olive, empty, "Empty question")
        now = time.time()
        run = lambda days: (lambda db: (server.chase(db, site.cfg, now + days * DAY + 60), db.close())[0])(site.db())
        count = lambda rid: sqlite3.connect(site.path).execute("SELECT reminders, escalated FROM requests WHERE id=?", (rid,)).fetchone()
        check("nothing_before_the_practices_own_interval", run(0.5) == {"reminders": 0, "escalations": 0})
        first = run(1)
        check("quick_practice_reminded_after_one_day_slow_one_not", first == {"reminders": 2, "escalations": 0} and count(r_slow)[0] == 0 and len(site.mail("slow@example.com", "Reminder:%")) == 0)
        check("no_client_signed_up_means_nothing_counted", count(r_empty) == (0, None))
        check("overdue_reminder_says_when_it_was_wanted", "It was wanted by 1 January 2020." in site.mail("held@example.com", "Reminder:%")[0][2] and "wanted by" not in site.mail("loose@example.com", "Reminder:%")[0][2])
        second = run(2)
        third = run(3)
        told = site.mail(like="No answer after%")
        check("limit_of_two_then_staff_told", second == {"reminders": 2, "escalations": 0} and third["reminders"] == 1 and count(r_held)[0] == 2 and count(r_held)[1] is not None, f"second={second} third={third}")
        check("told_the_assignee_alone_when_there_is_one", [m[0] for m in told if "Held question" in m[1]] == ["sam@example.com"] and told[0][1] == "No answer after 2 reminders: Held question")
        check("told_every_owner_and_staff_when_unassigned", sorted(m[0] for m in told if "Loose question" in m[1]) == ["olive@example.com", "sam@example.com"])
        again = [run(4), run(9)]
        check("told_once_only_and_no_more_reminders", len(site.mail(like="No answer after%")) == 3 and count(r_held)[0] == 2 and len(site.mail("held@example.com", "Reminder:%")) == 2
              and all(a["escalations"] == 0 for a in again), f"again={again}")
        check("slow_practice_keeps_default_timing", count(r_slow)[0] >= 1 and len(site.mail(like="No answer after 5%")) == 0 and count(r_slow)[0] <= 3, f"slow={count(r_slow)}")
        w = site.work(sqlite3.connect(site.path).execute("SELECT org_id FROM users WHERE id=?", (olive_id,)).fetchone()[0], dt.date.fromtimestamp(now))
        q = {t["title"]: t for t in w["tasks"] if t["kind"] == "question"}
        check("run_out_question_is_overdue_and_says_so", q["Loose question"]["urgency"] == "overdue" and q["Loose question"]["due"] is None and q["Loose question"]["detail"] == "No answer after 2 reminders"
              and q["Empty question"]["urgency"] == "none")
        ok, why = sorted_as_promised(w["tasks"])
        check("undated_overdue_sorts_after_dated_overdue", ok and [t["title"] for t in w["tasks"][:2]] == ["Held question", "Loose question"], why or str([t["title"] for t in w["tasks"][:3]]))

        before = len(site.mail(like="%: answered %"))
        call("POST", f"/api/portal/requests/{r_held}/answer", {"text": "The private answer text"}, held_client)
        mails = site.mail(like="%: answered %")
        check("assignee_told_of_an_answer_without_its_text", len(mails) == before + 1 and mails[-1][0] == "sam@example.com" and mails[-1][1] == "Held Ltd: answered Held question" and "private answer" not in mails[-1][2])
        token = call("POST", f"/api/requests/{r_loose}/link", {}, olive)[2]["token"]
        call("POST", f"/api/link/{token}/answer", {"name": "Bea Bookkeeper", "text": "By link"})
        mails = site.mail(like="%: answered %")
        check("everyone_told_of_an_answer_by_link", sorted(m[0] for m in mails[before + 1:]) == ["olive@example.com", "sam@example.com"] and "Bea Bookkeeper (by link)" in mails[-1][2])
        call("POST", "/api/practice/chasing", {"tell_staff": False, "on": False}, olive)
        r_more = ask(olive, held, "Another question")
        call("POST", f"/api/portal/requests/{r_more}/answer", {"text": "x"}, held_client)
        r_quiet = ask(olive, held, "Quiet question")
        check("switched_off_tells_nobody_and_chases_nothing", len(site.mail(like="%: answered %")) == len(mails) and run(30)["reminders"] <= 2 and count(r_quiet) == (0, None), f"quiet={count(r_quiet)}")
        tasks = {t["title"]: t for t in site.work(sqlite3.connect(site.path).execute("SELECT org_id FROM users WHERE id=?", (olive_id,)).fetchone()[0], dt.date.fromtimestamp(now))["tasks"]}
        check("answered_question_becomes_an_answer_to_read", tasks["Read the answer: Held question"]["waiting_on"] == "practice" and tasks["Read the answer: Held question"]["detail"] == "Answered by Held Client" and "Held question" not in tasks)
        call("POST", f"/api/requests/{r_held}/close", {}, olive)
        check("closed_question_leaves_the_list", not [t for t in site.work(1, dt.date.fromtimestamp(now))["tasks"] if "Held question" in t["title"]])

        # a colleague who leaves no longer holds the work; a deleted client takes its work with it
        call("POST", f"/api/companies/{held}/work/done", {"key": "tax_paid", "done": True}, olive)
        members = call("GET", "/api/members", who=olive)[2]["members"]
        call("DELETE", f"/api/members/{sam_id}", who=olive)
        w = site.work(1, dt.date.fromtimestamp(now))
        check("work_of_someone_who_left_is_unassigned", all(t["assignee_id"] is None for t in w["tasks"]) and [p["name"] for p in w["summary"]["by_person"]] == ["Olive Owner", "Nobody yet"] and len(members) == 2)
        call("DELETE", f"/api/companies/{held}", who=olive)
        raw = sqlite3.connect(site.path)
        check("deleting_a_client_removes_its_work", raw.execute("SELECT (SELECT COUNT(*) FROM work WHERE company_id=?), (SELECT COUNT(*) FROM work_done WHERE company_id=?), (SELECT COUNT(*) FROM pack_cache WHERE company_id=?)", (held,) * 3).fetchone() == (0, 0, 0))

        # email switched off: nothing is sent and nothing is counted
        off = Site(pathlib.Path(tmp) / "off.db", email="off")
        o, _ = off.join("O", "o@example.com", practice="Off & Co")
        cid = off.call("POST", "/api/companies", {"name": "Off Ltd", "period_from": "2025-04-01", "period_to": "2026-03-31"}, o)[2]["id"]
        off.join("C Client", "c@example.com", invite=off.call("POST", f"/api/companies/{cid}/client-invites", {}, o)[2]["code"])
        rid = off.call("POST", f"/api/companies/{cid}/requests", {"title": "Off question", "detail": ""}, o)[2]["id"]
        db = off.db(); done = server.chase(db, off.cfg, time.time() + 40 * DAY); db.close()
        # reminders that ran out while email was on must not be marked as "staff told" while it is off: nobody would have been told
        raw = sqlite3.connect(off.path); spent = raw.execute("INSERT INTO requests(company_id, title, detail, created_by, at, reminders, last_reminder) VALUES(?,?,?,?,?,?,?)",
                                                              (cid, "Spent question", "", "O", time.time() - 60 * DAY, 5, time.time() - 30 * DAY)).lastrowid; raw.commit(); raw.close()
        db = off.db(); server.chase(db, off.cfg, time.time()); db.close()
        check("email_off_marks_nobody_as_told", sqlite3.connect(off.path).execute("SELECT escalated FROM requests WHERE id=?", (spent,)).fetchone()[0] is None)
        check("email_off_sends_and_counts_nothing", done == {"reminders": 0, "escalations": 0} and sqlite3.connect(off.path).execute("SELECT reminders, escalated FROM requests WHERE id=?", (rid,)).fetchone() == (0, None)
              and off.call("GET", "/api/work", who=o)[2]["email_on"] is False and off.call("GET", "/api/practice/chasing", who=o)[2]["email_on"] is False)

        # ---- the built-in run: a real server sends a reminder that is due, with nothing prompting it
        live = Site(pathlib.Path(tmp) / "live.db")
        o, _ = live.join("O", "o@example.com", practice="Live & Co")
        cid = live.call("POST", "/api/companies", {"name": "Live Ltd", "period_from": "2025-04-01", "period_to": "2026-03-31"}, o)[2]["id"]
        live.join("L Client", "l@example.com", invite=live.call("POST", f"/api/companies/{cid}/client-invites", {}, o)[2]["code"])
        rid = live.call("POST", f"/api/companies/{cid}/requests", {"title": "Live question", "detail": ""}, o)[2]["id"]
        raw = sqlite3.connect(live.path); raw.execute("UPDATE requests SET at=? WHERE id=?", (time.time() - 4 * DAY, rid)); raw.commit(); raw.close()
        start = lambda minutes: subprocess.Popen([sys.executable, str(ROOT / "apps" / "accountant" / "server.py"), "--port", str(args.port), "--db", live.path, "--email", "outbox", "--chase-minutes", minutes],
                                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        sent = lambda: len(live.mail("l@example.com", "Reminder: Live question"))

        def up():
            for _ in range(80):
                try:
                    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{args.port}/api/health", timeout=2).read()
                    return True
                except OSError:
                    time.sleep(0.1)
            return False
        proc = start("0")
        try:
            alive = up(); time.sleep(2.5)
            check("run_switched_off_sends_nothing", alive and sent() == 0)
        finally:
            proc.terminate(); proc.wait(timeout=10)
        proc = start("0.02")
        try:
            alive, waited = up(), time.time()
            while sent() == 0 and time.time() - waited < 15:
                time.sleep(0.2)
            first = sent(); time.sleep(3)
            check("server_sends_a_due_reminder_by_itself", alive and first == 1, f"sent={first} after={time.time() - waited:.1f}s")
            check("and_not_again_until_the_next_interval", sent() == 1)
        finally:
            proc.terminate(); proc.wait(timeout=10)
        log = proc.stdout.read()
        check("built_in_run_is_logged_without_errors", "step=chase status=done reminders=1" in log and "Traceback" not in log and "status=fail" not in log, " | ".join(log.strip().splitlines())[-160:])

    if args.timing:
        with tempfile.TemporaryDirectory() as tmp:
            site = Site(pathlib.Path(tmp) / "time.db")
            o, _ = site.join("O", "o@example.com", practice="Many & Co")
            db = site.db(); db.execute("UPDATE orgs SET plan='practice'"); db.close()
            for n in range(args.timing):
                site.call("POST", "/api/sample", {}, o)
            t0 = time.time(); warm_from_uploads = site.call("GET", "/api/work", who=o)[2]; a = time.time() - t0
            server._progress.clear(); server._cache.clear()
            t0 = time.time(); site.call("GET", "/api/work", who=o); b = time.time() - t0
            raw = sqlite3.connect(site.path); raw.execute("DELETE FROM pack_cache"); raw.commit(); raw.close()
            server._progress.clear(); server._cache.clear()
            t0 = time.time(); site.call("GET", "/api/work", who=o); c = time.time() - t0
            t0 = time.time(); site.call("GET", "/api/work", who=o); d = time.time() - t0
            t0 = time.time(); site.call("GET", "/api/companies", who=o); e = time.time() - t0
            print(f"work timing companies={args.timing} tasks={len(warm_from_uploads['tasks'])} first_view_secs={a:.2f} after_restart_secs={b:.2f} nothing_kept_secs={c:.2f} warm_secs={d:.3f} client_list_warm_secs={e:.3f}", flush=True)
    print(f"work status={'fail' if bad else 'pass'} failed={bad}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
