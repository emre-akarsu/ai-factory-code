#!/usr/bin/env python3
"""Walk the product in a phone-sized browser, the way a practice would use it, and check what it shows.

  test_workflow_ui.py --url http://127.0.0.1:8300/ --scheme light --full --shots /tmp/shots
  test_workflow_ui.py --url http://127.0.0.1:8300/ --scheme dark          # sample-data path and the UI rules only
  test_workflow_ui.py --demo apps/accountant/dist/index.html              # the read-only demo page

Full run: sign up, add a client, upload files one by one and as a zip, read the checks,
review and approve, download the report, invite a colleague, check another practice
sees nothing, and delete the practice. Needs Playwright and Chrome.
"""
import argparse
import json
import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from lib import uiux  # noqa: E402
import make_company  # noqa: E402

RULES = json.loads((ROOT / "catalog" / "uiux.json").read_text())
gbp0 = lambda v: f"£{int(v + 0.5):,}"
bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"flow check={name} status={'pass' if ok else 'fail'} {detail}".rstrip(), flush=True)


def ui_rules(page, label):
    results = page.evaluate(uiux.BROWSER_JS, RULES)
    for rule in RULES["browser_rules"]:
        if rule in results:
            check(f"ui_{label}_{rule}", results[rule]["ok"], "" if results[rule]["ok"] else results[rule]["detail"])


def wait(page, expression, timeout=10000):
    """Poll from outside the page: the page's own security policy forbids evaluating strings inside it."""
    end = time.time() + timeout / 1000
    while time.time() < end:
        if page.evaluate(expression):
            return
        time.sleep(0.05)
    raise TimeoutError(expression[:120])


def open_step(page, step):
    button = page.locator(f"#step-{step} > button")
    if button.get_attribute("aria-expanded") != "true":
        button.click()
    page.locator(f"#step-{step} .detail").wait_for(state="visible")


def view(page, name):
    page.locator(f"#view-{name}").wait_for(state="visible", timeout=8000)


def sign_up(page, name, email, password, practice=None, invite=None):
    page.goto(page.url.split("#")[0] + "#signup")
    view(page, "signup")
    page.fill("#su-name", name); page.fill("#su-email", email); page.fill("#su-password", password)
    if invite:
        page.check("#su-has-invite"); page.fill("#su-invite", invite)
    else:
        page.fill("#su-practice", practice)
    page.click("#f-signup button[type=submit]")


def full(pw, args, files, exp, tmp):
    browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = lambda: browser.new_context(viewport=RULES["viewport"], color_scheme=args.scheme, device_scale_factor=2, is_mobile=True, has_touch=True)
    one = ctx()
    page = one.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    stamp = str(int(time.time() * 1000))[-8:]
    owner = f"owner{stamp}@example.com"
    shot = lambda name: page.screenshot(path=str(pathlib.Path(args.shots) / f"{name}.png")) if args.shots else None

    # -- signed out
    page.goto(args.url)
    view(page, "signin")
    check("starts_at_sign_in", page.locator("#tabs").is_hidden())
    ui_rules(page, "signin")
    page.goto(args.url + "#report"); page.wait_for_timeout(300)
    check("report_needs_sign_in", page.locator("#view-signin").is_visible() and page.locator("#view-report").is_hidden())
    page.fill("#si-email", owner); page.fill("#si-password", "wrong password here"); page.click("#f-signin button[type=submit]")
    page.locator("#si-err").wait_for(state="visible")
    check("wrong_password_refused", "wrong" in page.locator("#si-err").text_content())

    # -- sign up
    sign_up(page, "Olive Owner", owner, "short", practice="Owner & Partners")
    page.locator("#su-err").wait_for(state="visible")
    check("weak_password_refused", "10 characters" in page.locator("#su-err").text_content())
    ui_rules(page, "signup")
    page.fill("#su-password", "a long enough passphrase"); page.click("#f-signup button[type=submit]")
    view(page, "clients")
    check("signed_up_and_in", page.locator("#title").text_content() == "Owner & Partners" and "No clients yet" in page.locator("#client-list").text_content())

    # -- add a client
    page.fill("#c-name", exp["company"]["name"]); page.fill("#c-from", "2025-04-01"); page.fill("#c-to", "2026-03-31"); page.fill("#c-employees", "2")
    page.check("#c-vat"); page.click("#f-client button[type=submit]")
    page.locator("#c-err").wait_for(state="visible")
    check("vat_registered_client_refused", "VAT" in page.locator("#c-err").text_content())
    ui_rules(page, "clients")
    page.uncheck("#c-vat"); page.click("#f-client button[type=submit]")
    view(page, "upload")
    wait(page, "document.getElementById('doc-total').textContent !== ''")
    check("client_added_and_opened", exp["company"]["name"] in page.locator("#sub").text_content() and "None yet" in page.locator("#doc-total").text_content())

    # -- upload three files one by one: not enough for a pack
    folder = pathlib.Path(tmp)
    for name, data in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    (folder / "all-documents.zip").write_bytes(make_company.bundle(files))
    first = ["opening-balances.csv", "payroll-2025-26.csv", "bank/statement-2025-04.csv"]
    page.set_input_files("#file", [str(folder / f) for f in first])
    page.locator("#up-result").wait_for(state="visible", timeout=15000)
    check("three_files_in_the_books", page.locator("#up-accepted").text_content() == "3" and page.locator("#up-problems").text_content() == "0")
    page.click("#up-result a")
    view(page, "checks")
    wait(page, "document.getElementById('chk-block').textContent !== '0'")
    check("missing_statements_block_the_pack", page.locator("#chk-status").text_content() == "Blocked" and "Months with no bank lines" in page.locator("#chk-list").text_content())
    page.click(".tabs a[data-view=report]"); view(page, "report")
    page.locator("#steps .step >> nth=0").locator("button >> nth=0").click()
    check("cannot_approve_while_blocked", page.locator("#steps .step >> nth=0").get_by_role("button", name="Blocked").is_disabled())

    # -- upload everything as one zip
    page.click(".tabs a[data-view=upload]"); view(page, "upload")
    t0 = time.time()
    page.set_input_files("#file", str(folder / "all-documents.zip"))
    wait(page, f"document.getElementById('up-accepted') && document.getElementById('up-accepted').textContent === '{exp['documents']['accepted'] - 3}'", timeout=30000)
    took = time.time() - t0
    rejected = exp["documents"]["rejected"] + 3          # the three uploaded first are refused as already uploaded
    check("zip_read_and_checked", page.locator("#up-problems").text_content() == str(exp["documents"]["held"] + rejected), f"secs={took:.1f}")
    wait(page, f"document.getElementById('doc-total').textContent === '{exp['documents']['accepted'] + exp['documents']['held'] + rejected} files'")
    listed = page.locator("#doc-list").text_content()
    for why in ["running balance breaks", "does not add up", "in EUR", "Only xml, csv", "Neither the seller", "already uploaded", "incomplete or cannot be read"]:
        check("reason_shown_" + why.lower().replace(" ", "_").replace(",", ""), why in listed)
    check("attention_list_length", page.locator("#doc-list > li").count() == exp["documents"]["held"] + rejected)
    ui_rules(page, "upload")
    shot("upload")
    page.click("#doc-clear")
    wait(page, f"document.querySelectorAll('#doc-list > li').length === {exp['documents']['held']}")
    check("rejected_cleared", page.locator("#doc-clear").is_hidden())
    page.click("[data-docs=all]")
    check("all_documents_listed_in_pages", page.locator("#doc-list > li").count() == 40 and page.locator("#doc-more").is_visible())

    # -- checks
    page.click(".tabs a[data-view=checks]"); view(page, "checks")
    wait(page, "document.getElementById('chk-status').textContent === 'Questions to answer'")
    want_checks = sum(exp["queries"].values()) + 2        # plus the suspense and VAT warnings
    check("checks_counted", page.locator("#chk-block").text_content() == "0" and page.locator("#chk-ask").text_content() == str(want_checks) and page.locator("#chk-list .card").count() == want_checks)
    text = page.locator("#chk-list").text_content()
    for needle in [exp["missing_invoice_number"], "Possible duplicate bill", "Looks like personal spending", "Money out with no document", "Close to the VAT threshold", "The director owes the company money"]:
        check("check_listed_" + needle.lower().replace(" ", "_")[:28], needle in text)
    ui_rules(page, "checks")
    shot("checks")
    page.click("[data-checks=blocker]")
    check("filter_blocking_empty", "None of this kind" in page.locator("#chk-list").text_content())

    # -- report
    page.click(".tabs a[data-view=report]"); view(page, "report")
    wait(page, "document.getElementById('kpis').children.length === 4")
    kpis = page.locator("#kpis").text_content()
    b = exp["balance_sheet"]
    for label, value in [("Turnover", exp["accounts"]["Sales"]), ("Profit before tax", exp["profit_before_tax"]), ("Corporation Tax", exp["corporation_tax"]), ("Net assets", b["net_assets"])]:
        check("report_" + label.lower().replace(" ", "_"), label + gbp0(value) in kpis, "" if label + gbp0(value) in kpis else f"want={gbp0(value)} page={kpis}")
    check("ring_starts_empty", page.locator("#ring-n").text_content() == "0" and page.locator("#ring-d").text_content() == "of 14" and page.locator("#tab-report").text_content() == "0/14")
    check("monthly_chart_drawn", page.locator("#months path").count() == 24 and "sales" in page.locator("#months-readout").text_content())
    page.locator("#months rect >> nth=2").click(force=True)
    check("chart_readout_follows_tap", "Jun 2025" in page.locator("#months-readout").text_content())
    check("balance_sheet_balances", page.locator("#sheet-ok").text_content() == "Balances" and gbp0(b["bank"]) in page.locator("#sheet").text_content())
    check("vat_chart_drawn", gbp0(exp["invoiced_in_year"]) in page.locator("#vat-readout").text_content() and "£90,000" in page.locator("#vat-readout").text_content())
    check("deadlines_shown", "31 Dec 2026" in page.locator("#line").text_content() and "1 Jan 2027" in page.locator("#line").text_content())
    shot("report")
    open_step(page, "sales")
    check("step_opens_with_figures", gbp0(b["trade_debtors"])[:-1] in page.locator("#step-sales .detail").text_content())
    page.locator("#step-sales").get_by_role("button", name="Approve", exact=True).click()
    wait(page, "document.getElementById('ring-n').textContent === '1'")
    check("approve_updates_the_pack", page.locator("#step-sales .pill").first.text_content() == "Approved" and page.locator("#tab-report").text_content() == "1/14")
    open_step(page, "bank")
    page.locator("#step-bank").get_by_role("button", name="Raise a query").click()
    ui_rules(page, "report")
    page.locator("#step-bank").get_by_role("button", name="Save query").click()
    page.locator("#err-bank").wait_for(state="visible")
    check("empty_query_refused", "first" in page.locator("#err-bank").text_content())
    page.fill("#note-bank", "Who is J Halloran and what was the 350 for?")
    page.locator("#step-bank").get_by_role("button", name="Save query").click()
    wait(page, "document.getElementById('n-queried').textContent === '1'")
    check("query_saved", page.locator("#pack-status").text_content() == "Queries open")
    page.reload(); view(page, "report")
    wait(page, "document.getElementById('ring-n').textContent === '1'")
    check("decisions_survive_reload", page.locator("#n-queried").text_content() == "1" and exp["company"]["name"] in page.locator("#sub").text_content())
    with page.expect_download() as got:
        page.click("#dl-report")
    report = pathlib.Path(got.value.path()).read_text()
    check("report_download", exp["company"]["name"] in report and "Approved by Olive Owner" in report and "Who is J Halloran" in report and f"{exp['corporation_tax']:,.2f}" in report)
    with page.expect_download() as got:
        page.click("#dl-ledger")
    ledger = pathlib.Path(got.value.path()).read_text().splitlines()
    check("ledger_download", ledger[0] == "Date,Account,Debit,Credit,Document,Memo" and len(ledger) > 1000, f"lines={len(ledger)}")

    # -- a late document changes approved figures
    page.click(".tabs a[data-view=upload]"); view(page, "upload")
    late, _ = make_company.ubl(exp["missing_invoice_number"], make_company.dt.date(2026, 3, 10), exp["company"]["name"], "Bluefin Catering Ltd", [("Menu design", 410)])
    (folder / "late-invoice.xml").write_bytes(late)
    page.set_input_files("#file", str(folder / "late-invoice.xml"))
    wait(page, "document.getElementById('up-accepted') && document.getElementById('up-accepted').textContent === '1'")
    page.click(".tabs a[data-view=report]"); view(page, "report")
    wait(page, "document.querySelector('#step-sales .pill').textContent === 'Changed since'")
    check("late_document_reopens_approved_step", page.locator("#ring-n").text_content() == "0" and gbp0(exp["accounts"]["Sales"] + 410) in page.locator("#kpis").text_content())
    page.click(".tabs a[data-view=checks]"); view(page, "checks")
    wait(page, f"document.getElementById('chk-ask').textContent === '{want_checks - 1}'")
    check("gap_check_closed_by_the_late_invoice", exp["missing_invoice_number"] not in page.locator("#chk-list").text_content())

    # -- account, invite, audit
    page.click(".tabs a[data-view=account]"); view(page, "account")
    page.locator("#audit li").first.wait_for()
    check("audit_record_shown", page.locator("#audit-ok").text_content() == "Unaltered" and "documents uploaded" in page.locator("#audit").text_content())
    page.click("#b-invite"); page.locator("#invite-code").wait_for(state="visible")
    code = page.locator("#invite-code").text_content()
    ui_rules(page, "account")
    shot("account")

    two = ctx(); staff = two.new_page(); staff.goto(args.url)
    sign_up(staff, "Sam Staff", f"staff{stamp}@example.com", "another long passphrase", invite=code)
    view(staff, "clients")
    staff.locator("#client-list .card h3").first.wait_for()
    check("invited_colleague_sees_the_client", exp["company"]["name"] in staff.locator("#client-list").text_content() and staff.locator("#title").text_content() == "Owner & Partners")
    check("staff_cannot_delete_clients", staff.locator("#client-list .btn.danger").count() == 0)
    staff.goto(args.url + "#account"); view(staff, "account"); staff.locator("#team li").first.wait_for()
    check("staff_has_no_owner_tools", staff.locator("#audit-card").is_hidden() and staff.locator("#danger-card").is_hidden() and staff.locator("#b-invite").is_hidden())
    staff.goto(args.url + "#report"); view(staff, "report")
    wait(staff, "document.getElementById('steps').children.length > 0")
    open_step(staff, "payroll")
    staff.locator("#step-payroll").get_by_role("button", name="Approve", exact=True).click()
    wait(staff, "document.getElementById('ring-n').textContent === '1'")
    page.click(".tabs a[data-view=report]"); view(page, "report")
    wait(page, "document.querySelector('#step-payroll .pill').textContent === 'Approved'")
    open_step(page, "payroll")
    check("owner_sees_who_approved", "Approved by Sam Staff" in page.locator("#step-payroll .detail").text_content())

    # -- another practice sees nothing, and hostile text stays text
    three = ctx(); other = three.new_page(); other.goto(args.url)
    sign_up(other, "Rival Reviewer", f"rival{stamp}@example.com", "a third long passphrase", practice="Rival Practice")
    view(other, "clients")
    check("other_practice_sees_no_clients", "No clients yet" in other.locator("#client-list").text_content())
    cid = page.evaluate("S.cid")
    status = other.evaluate(f"fetch('/api/companies/{cid}/pack').then(r => r.status)")
    posted = other.evaluate(f"fetch('/api/companies/{cid}/steps/sales/decision', {{method: 'POST', headers: {{'Content-Type': 'application/json', 'X-CSRF': S.me.csrf}}, body: '{{\"state\":\"approved\"}}'}}).then(r => r.status)")
    check("other_practice_cannot_read_or_change_the_pack", status == 404 and posted == 404, f"read={status} write={posted}")
    forged = page.evaluate(f"fetch('/api/companies/{cid}/steps/sales/decision', {{method: 'POST', headers: {{'Content-Type': 'application/json'}}, body: '{{\"state\":\"approved\"}}'}}).then(r => r.status)")
    check("change_without_the_app_token_refused", forged == 403, f"status={forged}")
    other.fill("#c-name", "<img src=x onerror=window.hacked=1> Ltd"); other.fill("#c-from", "2025-01-01"); other.fill("#c-to", "2025-12-31")
    other.click("#f-client button[type=submit]"); view(other, "upload")
    other.goto(args.url + "#clients"); view(other, "clients"); other.locator("#client-list .card h3").first.wait_for()
    check("hostile_name_shown_as_text", "<img src=x" in other.locator("#client-list h3").first.text_content() and other.evaluate("window.hacked") is None and other.locator("#client-list img").count() == 0)
    for _ in range(2):
        other.click("#b-sample"); other.wait_for_timeout(900); other.goto(args.url + "#clients"); view(other, "clients")
    other.click("#b-sample"); other.locator("#flash").wait_for(state="visible")
    check("plan_limit_enforced", "allows 3 clients" in other.locator("#flash").text_content())
    other.goto(args.url + "#account"); view(other, "account"); other.locator("#audit li").first.wait_for()
    other.fill("#del-password", "not my password"); other.click("#b-delete"); other.click("#b-delete")
    other.locator("#del-err").wait_for(state="visible")
    check("delete_needs_the_password", "wrong" in other.locator("#del-err").text_content())
    other.fill("#del-password", "a third long passphrase"); other.click("#b-delete"); other.wait_for_timeout(200)
    if other.locator("#view-account").is_visible():
        other.click("#b-delete")
    view(other, "signin")
    check("practice_deleted", "deleted" in other.locator("#flash").text_content())
    other.fill("#si-email", f"rival{stamp}@example.com"); other.fill("#si-password", "a third long passphrase"); other.click("#f-signin button[type=submit]")
    other.locator("#si-err").wait_for(state="visible")
    check("deleted_account_cannot_sign_in", other.locator("#view-signin").is_visible())

    # -- sign out
    page.click(".tabs a[data-view=account]"); view(page, "account")
    page.click("#b-signout"); view(page, "signin")
    page.go_back(); page.wait_for_timeout(300)
    check("signed_out_and_back_button_shows_nothing", page.locator("#view-signin").is_visible() and page.locator("#tabs").is_hidden())
    gone = page.evaluate(f"fetch('/api/companies/{cid}/pack').then(r => r.status)")
    check("session_ended_on_the_server", gone == 401, f"status={gone}")
    page.fill("#si-email", owner); page.fill("#si-password", "a long enough passphrase"); page.click("#f-signin button[type=submit]")
    view(page, "clients")
    check("signs_back_in", exp["company"]["name"] in page.locator("#client-list").text_content())
    check("no_script_errors", not errors, f"errors={len(errors)}" + (f" first={errors[0][:120]}" if errors else ""))
    browser.close()


def quick(pw, args):
    """Sample-data path, then the UI rules on every screen in this colour scheme."""
    browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    page = browser.new_context(viewport=RULES["viewport"], color_scheme=args.scheme, device_scale_factor=2, is_mobile=True, has_touch=True).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    stamp = str(int(time.time() * 1000))[-8:]
    page.goto(args.url); view(page, "signin"); ui_rules(page, "signin")
    sign_up(page, "Dana Dark", f"dana{stamp}@example.com", "a long enough passphrase", practice="Night Shift Accounts")
    view(page, "clients")
    page.click("#b-sample"); view(page, "upload")
    wait(page, "document.getElementById('doc-total').textContent.includes('files')")
    check("sample_data_loads", "340 files" in page.locator("#doc-total").text_content())
    ui_rules(page, "upload")
    for name in ("checks", "report", "clients", "account"):
        page.click(f".tabs a[data-view={name}]"); view(page, name); page.wait_for_timeout(400)
        if name == "report":
            open_step(page, "corporation_tax")
        ui_rules(page, name)
        if args.shots:
            page.screenshot(path=str(pathlib.Path(args.shots) / f"{args.scheme}-{name}.png"))
    check("no_script_errors", not errors, f"errors={len(errors)}" + (f" first={errors[0][:120]}" if errors else ""))
    browser.close()


def demo(pw, args):
    browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    page = browser.new_context(viewport=RULES["viewport"], device_scale_factor=2, is_mobile=True, has_touch=True).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(pathlib.Path(args.demo).resolve().as_uri())
    page.locator("#client-list .card h3").first.wait_for()
    check("demo_opens_signed_in_with_the_sample_client", "Harbour Lane Studio Ltd" in page.locator("#client-list").text_content() and page.locator("#notice").is_visible())
    page.evaluate("localStorage.clear()")
    page.click(".tabs a[data-view=report]"); view(page, "report")
    wait(page, "document.getElementById('kpis').children.length === 4")
    check("demo_report_has_figures", "£87,600" in page.locator("#kpis").text_content() and page.locator("#months path").count() == 24)
    open_step(page, "sales")
    page.locator("#step-sales").get_by_role("button", name="Approve", exact=True).click()
    check("demo_approval_kept_in_the_browser", page.locator("#ring-n").text_content() == "1")
    ui_rules(page, "demo_report")
    page.click(".tabs a[data-view=checks]"); view(page, "checks")
    check("demo_checks_listed", page.locator("#chk-list .card").count() == 18)
    page.click(".tabs a[data-view=upload]"); view(page, "upload")
    check("demo_documents_listed", "340 files" in page.locator("#doc-total").text_content())
    page.click(".tabs a[data-view=clients]"); view(page, "clients")
    page.click("#b-sample"); page.locator("#flash").wait_for(state="visible")
    check("demo_says_it_is_read_only", "read-only demo" in page.locator("#flash").text_content())
    if args.shots:
        page.click(".tabs a[data-view=report]"); view(page, "report"); page.screenshot(path=str(pathlib.Path(args.shots) / "demo-report.png"), full_page=False)
    check("no_script_errors", not errors, f"errors={len(errors)}" + (f" first={errors[0][:120]}" if errors else ""))
    browser.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url")
    parser.add_argument("--demo")
    parser.add_argument("--scheme", default="light", choices=["light", "dark"])
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--shots")
    args = parser.parse_args()
    if args.shots:
        pathlib.Path(args.shots).mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        if args.demo:
            demo(pw, args)
        elif args.full:
            files, exp = make_company.generate(7)
            with tempfile.TemporaryDirectory() as tmp:
                full(pw, args, files, exp, tmp)
        else:
            quick(pw, args)
    print(f"workflow_ui mode={'demo' if args.demo else 'full' if args.full else 'quick'} scheme={args.scheme} status={'pass' if not bad else 'fail'} failed={bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
