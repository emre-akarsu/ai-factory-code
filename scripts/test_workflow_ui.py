#!/usr/bin/env python3
"""Walk the product in a phone-sized browser, the way a practice would use it, and check what it shows.

  test_workflow_ui.py --url http://127.0.0.1:8300/ --scheme light --full --shots /tmp/shots
  test_workflow_ui.py --url http://127.0.0.1:8300/ --scheme dark          # sample-data path and the UI rules only, at phone width
  test_workflow_ui.py --url http://127.0.0.1:8300/ --screen desktop       # the same short run on a desktop screen

The practice's own screens are designed for a desktop browser first and its clients' screens for a phone first (catalog/uiux.json, "surfaces").
So --full, --security, --business and --demo open the practice's screens at the desktop size unless --screen phone is given; the short default
run is the practice's screens at phone width unless --screen desktop is given; clients and no-sign-in links are always on a phone.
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
PHONE = {"viewport": RULES["viewport"], "device_scale_factor": 2, "is_mobile": True, "has_touch": True}
DESKTOP = {"viewport": RULES["desktop_viewport"]}


def screens(browser, args, practice_default="desktop"):
    """Two ways to open a page: as the practice and as its client.
    The practice's own screens (staff, owners, the operator, visitors to the website) are designed for a desktop browser first, so that is
    where these walk-throughs run them unless --screen phone is given. A practice's clients, and anyone opening a link that needs no sign-in,
    are on a phone, always. Returns (practice, client, size_name_for_the_practice)."""
    size = args.screen or practice_default
    practice = lambda: browser.new_context(**(DESKTOP if size == "desktop" else PHONE), color_scheme=args.scheme, locale="en-GB")
    client = lambda: browser.new_context(**PHONE, color_scheme=args.scheme, locale="en-GB")
    return practice, client, size


def screen_is(page, size, who="practice"):
    """The claim "this ran on a desktop screen" is only worth making if it is checked. Call it once a real page has loaded."""
    want = (RULES["desktop_viewport"] if size == "desktop" else RULES["viewport"])["width"]
    got = page.evaluate("window.innerWidth")
    check(f"{who}_screen_is_{size}", got == want, f"width={got}")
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


def wait(page, expression, timeout=30000):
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


SAMPLE_WAIT = 45000      # loading a sample company writes 340 documents; when the whole suite runs, other jobs are loading theirs on the same server


def view(page, name, timeout=30000):       # generous: with every job running at once on two cores, one request has taken 27 seconds
    page.locator(f"#view-{name}").wait_for(state="visible", timeout=timeout)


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
    ctx, _, size = screens(browser, args)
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
    screen_is(page, size)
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
    wait(page, "document.getElementById('client-list').children.length > 0")      # the screen shows before its list has loaded
    check("signed_up_and_in", page.locator("#title").text_content() == "Owner & Partners" and "No clients yet" in page.locator("#client-list").text_content(),
          "title=%r" % page.locator("#title").text_content())

    # -- add a client
    page.fill("#c-name", exp["company"]["name"]); page.fill("#c-from", "2025-04-01"); page.fill("#c-to", "2026-03-31"); page.fill("#c-employees", "2")
    page.fill("#c-to", "2026-06-30"); page.click("#f-client button[type=submit]")
    page.locator("#c-err").wait_for(state="visible")
    check("period_over_twelve_months_refused", "12 months" in page.locator("#c-err").text_content())
    ui_rules(page, "clients")
    page.fill("#c-to", "2026-03-31"); page.click("#f-client button[type=submit]")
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
    want_checks = sum(exp["queries"].values()) + 1        # plus the suspense warning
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
    row = page.locator("#line li").first.bounding_box()
    check("deadline_rows_are_one_line_each", row["height"] < 60, f"height={int(row['height'])}")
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
    other.goto(args.url + "#clients"); view(other, "clients")
    wait(other, "document.getElementById('client-list').textContent.includes('Ltd')")       # the list, not the empty-state card drawn before it loads
    shown = other.locator("#client-list h3").first.text_content()
    check("hostile_name_shown_as_text", "<img src=x" in shown and other.evaluate("window.hacked") is None and other.locator("#client-list img").count() == 0,
          "" if "<img src=x" in shown else f"heading={shown[:60]!r} hacked={other.evaluate('window.hacked')} images={other.locator('#client-list img').count()}")
    for _ in range(2):
        other.click("#b-sample"); other.wait_for_timeout(900); other.goto(args.url + "#clients"); view(other, "clients")
    other.click("#b-sample"); other.locator("#flash").wait_for(state="visible")
    check("plan_limit_enforced", "allows 3 clients" in other.locator("#flash").text_content())
    other.goto(args.url + "#account"); view(other, "account"); other.locator("#audit li").first.wait_for()
    other.fill("#del-password", "not my password"); other.click("#b-delete"); other.click("#b-delete")
    other.locator("#del-err").wait_for(state="visible")
    check("delete_needs_the_password", "wrong" in other.locator("#del-err").text_content())
    # The button stays armed for five seconds after the first tap. Wait for it to reset, so the two taps below are always "arm" then "confirm":
    # a fixed 200 ms pause here used to decide whether a second tap was needed, and on a busy machine it tapped a button that was already gone.
    wait(other, "document.getElementById('b-delete').textContent === 'Delete the practice'")
    other.fill("#del-password", "a third long passphrase"); other.click("#b-delete")
    wait(other, "document.getElementById('b-delete').textContent.startsWith('Tap again')")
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
    view(page, "clients"); page.locator("#client-list .card h3").first.wait_for()       # the screen shows before its list has loaded
    check("signs_back_in", exp["company"]["name"] in page.locator("#client-list").text_content())
    check("no_script_errors", not errors, f"errors={len(errors)}" + (f" first={errors[0][:120]}" if errors else ""))
    browser.close()


def quick(pw, args):
    """Sample-data path, then the UI rules on every screen in this colour scheme."""
    browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    practice, _, size = screens(browser, args, practice_default="phone")       # this short run is the practice's screens at phone width, unless --screen desktop
    page = practice().new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    stamp = str(int(time.time() * 1000))[-8:]
    page.goto(args.url); view(page, "signin"); ui_rules(page, "signin")
    sign_up(page, "Dana Dark", f"dana{stamp}{size[0]}{args.scheme[0]}@example.com", "a long enough passphrase", practice="Night Shift Accounts")
    screen_is(page, size)
    view(page, "clients")
    page.click("#b-sample"); view(page, "upload", timeout=SAMPLE_WAIT)
    wait(page, "document.getElementById('doc-total').textContent.includes('files')")
    check("sample_data_loads", "340 files" in page.locator("#doc-total").text_content())
    ui_rules(page, "upload")
    for name in ("work", "checks", "report", "clients", "account"):
        page.click(f".tabs a[data-view={name}]"); view(page, name); page.wait_for_timeout(400)
        if name == "report":
            open_step(page, "corporation_tax")
        ui_rules(page, name)
        if args.shots:
            page.screenshot(path=str(pathlib.Path(args.shots) / f"{args.scheme}-{name}.png"))
    # -- a PDF invoice: held, checked on screen, confirmed
    import test_scans
    with tempfile.TemporaryDirectory() as tmp:
        (pathlib.Path(tmp) / "paperbark-october.pdf").write_bytes(test_scans.pdf("A")[0])
        page.click(".tabs a[data-view=upload]"); view(page, "upload")
        page.set_input_files("#file", str(pathlib.Path(tmp) / "paperbark-october.pdf"))
        wait(page, "document.getElementById('up-problems') && document.getElementById('up-problems').textContent === '1'", timeout=20000)
    row = page.locator("#doc-list > li", has_text="paperbark-october.pdf")
    row.get_by_role("button", name="Check and confirm").click()
    row.locator("select").wait_for(state="visible")
    values = row.evaluate("li => [...li.querySelectorAll('input, select')].map(e => e.value)")
    check("pdf_fields_offered_for_checking", values == ["bill", "Paperbark Supplies Ltd", "PB-7001", "2025-10-14", "120.00", "24.00", "144.00", "Printer paper and toner"], "" if len(values) == 8 else f"got={values}")
    ui_rules(page, "scan_form")
    if args.shots:
        row.scroll_into_view_if_needed(); page.screenshot(path=str(pathlib.Path(args.shots) / f"{args.scheme}-scan-form.png"))
    row.locator("input[id$=-gross]").fill("150.00"); row.get_by_role("button", name="Confirm and add to the books").click()
    row.locator(".err").wait_for(state="visible")
    check("pdf_sums_must_add_up", "must equal" in row.locator(".err").text_content())
    row.locator("input[id$=-gross]").fill("144.00"); row.get_by_role("button", name="Confirm and add to the books").click()
    page.locator("#flash").wait_for(state="visible")
    check("pdf_confirmed_from_the_screen", "Confirmed" in page.locator("#flash").text_content())

    # -- the VAT-registered sample company
    page.click(".tabs a[data-view=clients]"); view(page, "clients")
    page.click("#b-sample-vat"); view(page, "upload", timeout=SAMPLE_WAIT)
    wait(page, "document.getElementById('sub').textContent.includes('Tannery Yard')")
    page.click(".tabs a[data-view=report]"); view(page, "report")
    page.locator("#vat-account").wait_for(state="visible")
    check("vat_account_shown", page.locator("#h-vat").text_content() == "VAT account" and "£3,971.10" in page.locator("#vat-account").text_content() and "£17,430.00" in page.locator("#vat-account").text_content())
    check("vat_company_balances", page.locator("#sheet-ok").text_content() == "Balances")
    ui_rules(page, "report_vat")
    check("no_script_errors", not errors, f"errors={len(errors)}" + (f" first={errors[0][:120]}" if errors else ""))
    browser.close()


def security(pw, args):
    """Email confirmation, two-step sign-in, recovery code, password change and reset, through the screens. Needs --db and a server started with --email outbox."""
    import sqlite3
    from lib.shell import identity

    def mailed(address):
        for _ in range(40):
            row = sqlite3.connect(args.db).execute("SELECT body FROM outbox WHERE to_addr=? ORDER BY id DESC LIMIT 1", (address,)).fetchone()
            if row and "code is: " in row[0]:
                return row[0].split("code is: ")[1].split()[0]
            time.sleep(0.1)

    browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    practice, _, size = screens(browser, args)
    page = practice().new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    email = f"sec{str(int(time.time() * 1000))[-8:]}@example.com"
    page.goto(args.url)
    screen_is(page, size)
    sign_up(page, "Vera Verify", email, "first long passphrase", practice="Careful & Co")
    view(page, "verify")
    check("new_account_must_confirm_email", email in page.locator("#v-note").text_content() and page.locator("#tabs").is_hidden())
    ui_rules(page, "verify")
    page.goto(args.url + "#report"); page.wait_for_timeout(300)
    check("nothing_else_opens_until_confirmed", page.locator("#view-verify").is_visible())
    page.fill("#v-code", "WRONGONE"); page.click("#f-verify button[type=submit]"); page.locator("#v-err").wait_for(state="visible")
    check("wrong_email_code_refused", "wrong" in page.locator("#v-err").text_content())
    page.fill("#v-code", mailed(email)); page.click("#f-verify button[type=submit]")
    view(page, "clients")
    check("email_confirmed_from_the_screen", page.locator("#tabs").is_visible())

    page.click(".tabs a[data-view=account]"); view(page, "account")
    wait(page, "document.getElementById('ts-status').textContent === 'Password only'")
    page.click("#b-ts-setup"); page.locator("#ts-secret").wait_for(state="visible")
    secret = page.locator("#ts-secret").text_content().replace(" ", "")
    ui_rules(page, "account_security")
    page.fill("#ts-code", "000000"); page.click("#b-ts-on"); page.locator("#ts-err").wait_for(state="visible")
    check("wrong_authenticator_code_refused", "wrong" in page.locator("#ts-err").text_content())
    page.fill("#ts-code", identity.totp_now(secret)); page.click("#b-ts-on"); page.locator("#ts-recovery").wait_for(state="visible")
    recovery = page.locator("#ts-recovery").text_content().split()
    check("two_step_on_with_recovery_codes", page.locator("#ts-status").text_content() == "Two-step on" and len(recovery) == 8)
    if args.shots:
        page.locator("#security-card").scroll_into_view_if_needed(); page.screenshot(path=str(pathlib.Path(args.shots) / "security.png"))
    page.fill("#pw-current", "first long passphrase"); page.fill("#pw-new", "second long passphrase"); page.click("#f-password button[type=submit]")
    page.locator("#flash").wait_for(state="visible")
    check("password_changed_from_the_screen", "Password changed" in page.locator("#flash").text_content())
    page.click("#b-signout"); view(page, "signin")

    page.fill("#si-email", email); page.fill("#si-password", "second long passphrase"); page.click("#f-signin button[type=submit]")
    page.locator("#si-code-field").wait_for(state="visible")
    check("sign_in_asks_for_the_second_step", page.locator("#view-signin").is_visible())
    page.fill("#si-code", "111111"); page.click("#f-signin button[type=submit]"); page.locator("#si-err").wait_for(state="visible")
    check("wrong_second_step_refused", "wrong" in page.locator("#si-err").text_content())
    page.fill("#si-code", recovery[0]); page.click("#f-signin button[type=submit]")
    view(page, "clients")
    check("recovery_code_signs_in", True)
    page.click(".tabs a[data-view=account]"); view(page, "account"); page.click("#b-signout"); view(page, "signin")
    page.fill("#si-email", email); page.fill("#si-password", "second long passphrase"); page.click("#f-signin button[type=submit]")
    page.locator("#si-code-field").wait_for(state="visible")
    page.fill("#si-code", recovery[0]); page.click("#f-signin button[type=submit]"); page.locator("#si-err").wait_for(state="visible")
    check("recovery_code_works_only_once", page.locator("#view-signin").is_visible())

    page.goto(args.url + "#reset"); view(page, "reset")
    ui_rules(page, "reset")
    page.fill("#r-email", email); page.click("#f-reset-ask button[type=submit]"); page.locator("#f-reset-set").wait_for(state="visible")
    page.fill("#r-code", mailed(email)); page.fill("#r-password", "short"); page.click("#f-reset-set button[type=submit]"); page.locator("#r2-err").wait_for(state="visible")
    check("reset_refuses_a_weak_password", "10 characters" in page.locator("#r2-err").text_content())
    page.fill("#r-password", "third long passphrase"); page.click("#f-reset-set button[type=submit]")
    view(page, "signin")
    check("password_reset_from_the_screen", "Password changed" in page.locator("#flash").text_content())
    page.fill("#si-password", "third long passphrase"); page.click("#f-signin button[type=submit]")
    page.locator("#si-code-field").wait_for(state="visible")
    page.fill("#si-code", recovery[1]); page.click("#f-signin button[type=submit]")
    view(page, "clients")
    check("signs_in_with_the_reset_password_and_second_step", page.locator("#title").text_content() == "Careful & Co")
    check("no_script_errors", not errors, f"errors={len(errors)}" + (f" first={errors[0][:120]}" if errors else ""))
    browser.close()


def client_flow(pw, args):
    """The practice on a wide screen and its client on a phone: ask, answer with a document, sign off, approve."""
    import test_scans
    browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    wide = lambda: browser.new_context(**DESKTOP, color_scheme=args.scheme, locale="en-GB")       # the practice, at the desktop size in catalog/uiux.json
    phone = lambda: browser.new_context(**PHONE, color_scheme=args.scheme, locale="en-GB")        # its client
    errors = []
    stamp = str(int(time.time() * 1000))[-8:]
    shot = lambda page, name: page.screenshot(path=str(pathlib.Path(args.shots) / f"{name}.png")) if args.shots else None
    staff = wide().new_page()
    staff.on("pageerror", lambda e: errors.append(str(e)))
    staff.goto(args.url)
    screen_is(staff, "desktop")
    sign_up(staff, "Petra Partner", f"partner{stamp}@example.com", "a long enough passphrase", practice="Wide Screen & Co")
    view(staff, "clients")
    box = staff.locator("#tabs").bounding_box()
    check("wide_screen_has_a_side_bar", box["x"] < 5 and box["width"] < 260 and box["height"] > 400, f"tabs={int(box['width'])}x{int(box['height'])}")
    staff.click("#b-sample"); view(staff, "upload", timeout=SAMPLE_WAIT)
    wait(staff, "document.getElementById('doc-total').textContent.includes('files')")
    staff.click(".tabs a[data-view=report]"); view(staff, "report")
    wait(staff, "document.getElementById('kpis').children.length === 4")
    cols = staff.evaluate("getComputedStyle(document.getElementById('view-report')).gridTemplateColumns.split(' ').length")
    check("wide_report_is_two_columns", cols == 2 and staff.evaluate("getComputedStyle(document.getElementById('kpis')).gridTemplateColumns.split(' ').length") == 4)
    ui_rules(staff, "wide_report")
    shot(staff, "wide-report")
    staff.click(".tabs a[data-view=checks]"); view(staff, "checks")
    wait(staff, "document.querySelectorAll('#chk-list .card').length > 0")
    staff.locator("#chk-list .card", has_text="Money out with no document").first.get_by_role("button", name="Ask the client about this").click()
    check("check_becomes_a_question_in_one_tap", staff.input_value("#rq-title") == "Money out with no document" and "send the paperwork" in staff.input_value("#rq-detail"))
    staff.fill("#rq-due", "2026-05-01"); staff.click("#f-request button[type=submit]")
    staff.locator("#rq-list li").first.wait_for()
    check("request_sent_to_the_client", "Waiting for the client" in staff.locator("#rq-list").text_content())
    ui_rules(staff, "wide_checks")
    staff.click("#b-client-invite"); staff.locator("#client-invite-code").wait_for(state="visible")
    code = staff.locator("#client-invite-code").text_content()

    client = phone().new_page()
    client.on("pageerror", lambda e: errors.append(str(e)))
    client.goto(args.url)
    sign_up(client, "Cleo Client", f"cleo{stamp}@example.com", "another long passphrase", invite=code)
    view(client, "portal")
    screen_is(client, "phone", who="client")
    wait(client, "document.querySelectorAll('#po-requests .card').length > 0")
    check("client_lands_on_their_own_home", "Hello, Cleo" in client.locator("#po-hello").text_content() and "Harbour Lane Studio Ltd" in client.locator("#sub").text_content() and client.locator("#po-open").text_content() == "1")
    tabs = client.evaluate("[...document.querySelectorAll('.tabs a')].filter(a => !a.hidden).map(a => a.dataset.view)")
    check("client_sees_only_home_and_account", tabs == ["portal", "account"], f"tabs={tabs}")
    client.goto(args.url + "#report"); client.wait_for_timeout(300)
    check("client_cannot_open_the_practice_screens", client.locator("#view-portal").is_visible() and client.locator("#view-report").is_hidden())
    denied = client.evaluate("Promise.all(['/api/companies', '/api/audit', '/api/members'].map(u => fetch(u).then(r => r.status)))")
    check("client_refused_by_the_server_too", denied == [403, 403, 403], f"statuses={denied}")
    ui_rules(client, "portal_phone")
    card = client.locator("#po-requests .card").first
    card.get_by_role("button", name="Send answer").click(); card.locator(".err").wait_for(state="visible")
    check("empty_answer_refused", "first" in card.locator(".err").text_content())
    with tempfile.TemporaryDirectory() as tmp:
        (pathlib.Path(tmp) / "halloran-invoice.pdf").write_bytes(test_scans.pdf("B")[0])
        (pathlib.Path(tmp) / "october-bill.pdf").write_bytes(test_scans.pdf("A")[0])
        card.locator("textarea").fill("He fixed the studio door.")
        card.locator("input[type=file]").set_input_files(str(pathlib.Path(tmp) / "halloran-invoice.pdf"))
        wait(client, "document.querySelector('#po-requests .card').textContent.includes('Attached: halloran-invoice.pdf')", timeout=20000)
        check("typed_answer_survives_attaching_a_document", client.locator("#po-requests .card textarea").first.input_value() == "He fixed the studio door.")
        client.locator("#po-requests .card textarea").first.fill("He fixed the studio door. Invoice attached.")
        client.locator("#po-requests .card").first.get_by_role("button", name="Send answer").click()
        wait(client, "document.querySelector('#po-requests .card .pill').textContent === 'Sent'")
        check("client_answers_with_a_document", client.locator("#po-open").text_content() == "0")
        client.set_input_files("#po-file", str(pathlib.Path(tmp) / "october-bill.pdf"))
        wait(client, "document.getElementById('po-sent').textContent === '2'", timeout=20000)
    check("client_sees_what_happened_to_each_file", client.locator("#po-uploads").text_content().count("With your accountant to check") == 2)
    shot(client, "portal-phone")

    staff.reload(); view(staff, "checks")
    wait(staff, "document.getElementById('rq-list').textContent.includes('Answered')")
    check("practice_sees_the_answer_and_the_document", "He fixed the studio door" in staff.locator("#rq-list").text_content() and "halloran-invoice.pdf" in staff.locator("#rq-list").text_content())
    # -- reply in a thread, send a checklist, and a link that needs no sign-in
    first = staff.locator("#rq-list li", has_text="He fixed the studio door")
    first.locator("textarea").fill("Thanks. Was it a one-off?"); first.get_by_role("button", name="Reply", exact=True).click()
    wait(staff, "document.getElementById('rq-list').textContent.includes('Was it a one-off?')")
    client.reload(); view(client, "portal")
    wait(client, "document.querySelectorAll('#po-requests .thread li').length === 2")
    check("thread_shows_both_sides", client.locator("#po-requests .thread li.mine").count() == 1 and "Was it a one-off?" in client.locator("#po-requests .thread").text_content() and client.locator("#po-open").text_content() == "1")
    client.locator("#po-requests .card textarea").first.fill("Yes, a one-off."); client.locator("#po-requests .card").first.get_by_role("button", name="Send answer").click()
    wait(client, "document.getElementById('po-open').textContent === '0'")
    staff.select_option("#rq-template", "year_end"); staff.click("#b-template")
    wait(staff, "document.querySelectorAll('#rq-list > li').length === 7")
    check("checklist_sends_six_requests", "6 requests sent" in staff.locator("#flash").text_content())
    payroll = staff.locator("#rq-list > li", has_text="Payroll summary")
    payroll.get_by_role("button", name="Make a link that needs no sign-in").click()
    payroll.locator(".code").wait_for(state="visible")
    url = payroll.locator(".code").text_content()
    check("link_made_for_one_request", "/app#link-" in url and "7 days" in staff.locator("#flash").text_content())
    guest = phone().new_page()
    guest.on("pageerror", lambda e: errors.append(str(e)))
    guest.goto(url); view(guest, "link")
    guest.locator("#link-body .card h3").wait_for()
    check("link_opens_one_request_without_sign_in", guest.locator("#link-body h3").text_content() == "Payroll summary" and guest.locator("#tabs").is_hidden() and guest.locator("#title").text_content() == "Wide Screen & Co")
    ui_rules(guest, "link_phone")
    leak = guest.evaluate("Promise.all(['/api/portal', '/api/companies', '/api/me'].map(u => fetch(u).then(r => r.status + ':' + r.headers.get('content-type'))))")
    check("link_holder_reaches_nothing_else", [x.split(":")[0] for x in leak] == ["401", "401", "200"] and guest.evaluate("fetch('/api/me').then(r => r.json()).then(j => j.signed_in)") is False)
    guest.fill("#lk-text", "We do not run payroll."); guest.get_by_role("button", name="Send answer").click()
    guest.locator("#link-body .err").wait_for(state="visible")
    check("link_answer_needs_a_name", "name" in guest.locator("#link-body .err").text_content())
    guest.fill("#lk-name", "Dan Director"); guest.get_by_role("button", name="Send answer").click()
    wait(guest, "document.querySelector('#link-body .pill').textContent === 'Sent'")
    staff.reload(); view(staff, "checks")
    wait(staff, "document.getElementById('rq-list').textContent.includes('Dan Director (by link)')")
    check("link_answer_reaches_the_practice", "We do not run payroll." in staff.locator("#rq-list").text_content())
    staff.locator("#rq-list > li", has_text="Payroll summary").get_by_role("button", name="Close").click()
    wait(staff, "document.getElementById('rq-list').textContent.includes('Closed')")
    guest.reload(); view(guest, "link"); guest.locator("#link-body .card h3").wait_for()
    check("closed_request_kills_the_link", "does not work" in guest.locator("#link-body h3").text_content())
    check("app_can_be_installed_and_has_an_offline_worker", staff.locator("link[rel=manifest]").count() == 1 and staff.evaluate("navigator.serviceWorker.getRegistration().then(r => !!r)")
          and staff.evaluate("!!navigator.serviceWorker.controller") and staff.locator("#rq-list").is_visible())      # this page was reloaded through the worker and still works

    # -- the practice's own colour, on its screens and its client's
    staff.click(".tabs a[data-view=account]"); view(staff, "account"); staff.locator("#audit li").first.wait_for()
    staff.fill("#br-colour", "#ffd400"); staff.click("#b-brand"); staff.locator("#br-err").wait_for(state="visible")
    check("pale_colour_refused", "too light" in staff.locator("#br-err").text_content())
    staff.fill("#br-colour", "#7a1f5c"); staff.click("#b-brand")
    wait(staff, "getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() === '#7a1f5c'")
    ui_rules(staff, "branded_account")
    client.reload(); view(client, "portal")
    wait(client, "getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() === '#7a1f5c'")
    check("client_sees_the_practice_colour", True)
    ui_rules(client, "branded_portal")
    staff.click(".tabs a[data-view=checks]"); view(staff, "checks")

    done = staff.evaluate("""(async () => { const p = await (await fetch('/api/companies/' + S.cid + '/pack')).json(); let last;
        for (const st of p.steps) last = await (await fetch('/api/companies/' + S.cid + '/steps/' + st.id + '/decision', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF': S.me.csrf}, body: JSON.stringify({state: 'approved'})})).json();
        return last.status; })()""")
    staff.click(".tabs a[data-view=report]"); view(staff, "report")
    wait(staff, "document.getElementById('pack-status').textContent === 'Signed off'")
    check("practice_signs_off_every_step", done == "signed_off" and staff.locator("#n-client").text_content() == "Not given")

    client.reload(); view(client, "portal")
    client.locator("#po-approve .card").wait_for()
    check("client_shown_the_figures_to_approve", "£3,741.23" in client.locator("#po-approve").text_content() and "Waiting for you" in client.locator("#po-approve").text_content())
    ui_rules(client, "portal_approve")
    client.fill("#ap-name", "Cleo Client"); client.locator("#po-approve").get_by_role("button", name="Approve").click(); client.locator("#ap-err").wait_for(state="visible")
    check("approval_needs_the_tick", "Tick the box" in client.locator("#ap-err").text_content())
    client.check("#ap-agree"); client.locator("#po-approve").get_by_role("button", name="Approve").click()
    wait(client, "document.querySelector('#po-approve .pill').textContent === 'Approved'")
    check("client_approves_the_accounts", "Approved by Cleo Client" in client.locator("#po-approve").text_content())
    staff.reload(); view(staff, "report")
    wait(staff, "document.getElementById('n-client').textContent.startsWith('By Cleo Client')")
    check("practice_sees_the_client_approval", True)
    staff.click(".tabs a[data-view=account]"); view(staff, "account"); staff.locator("#audit li").first.wait_for()
    check("client_actions_in_the_activity_record", "client approved accounts" in staff.locator("#audit").text_content() and "client request answered" in staff.locator("#audit").text_content())

    # -- a second client joins by an invite link and is welcomed
    staff.fill("#pr-welcome", "Thanks for joining. Bank statements first, please."); staff.click("#b-welcome")
    wait(staff, "document.getElementById('flash').textContent.includes('Welcome note saved')")
    staff.click(".tabs a[data-view=checks]"); view(staff, "checks")
    wait(staff, "document.querySelectorAll('#cl-people > li').length === 1")
    staff.fill("#ci-name", "Dan Director"); staff.fill("#ci-email", "not-an-address"); staff.click("#b-client-invite"); staff.locator("#ci-err").wait_for(state="visible")
    check("invite_refuses_a_bad_address", "valid email address" in staff.locator("#ci-err").text_content())
    staff.fill("#ci-email", ""); staff.click("#b-client-invite"); staff.locator("#client-invite-link").wait_for(state="visible")
    join_url = staff.locator("#client-invite-link").text_content()
    check("invite_link_made", "/app#join-" in join_url and staff.locator("#client-invite-code").text_content() in join_url)
    ui_rules(staff, "wide_invite")
    dan = phone().new_page()
    dan.on("pageerror", lambda e: errors.append(str(e)))
    dan.goto(join_url); view(dan, "signup")
    dan.locator("#su-invited").wait_for(state="visible")
    check("invite_link_says_who_and_what_for", "Wide Screen & Co has invited you" in dan.locator("#su-invited").text_content() and "Harbour Lane Studio Ltd" in dan.locator("#su-invited").text_content()
          and dan.input_value("#su-invite") in join_url and dan.locator("#su-practice-field").is_hidden())
    ui_rules(dan, "join_phone")
    dan.fill("#su-name", "Dan Director"); dan.fill("#su-email", f"dan{stamp}@example.com"); dan.fill("#su-password", "dan long passphrase"); dan.click("#f-signup button[type=submit]")
    view(dan, "portal"); dan.locator("#po-welcome").wait_for(state="visible")
    words = dan.locator("#po-welcome").text_content()
    check("new_client_is_welcomed", "Thanks for joining. Bank statements first, please." in words and "1 of 5 done" in words and "How this works" in words and "Add to Home Screen" in words)
    ui_rules(dan, "client_welcome")
    shot(dan, "client-welcome")
    dan.locator("#po-welcome").get_by_role("button", name="Hide this").click()
    dan.reload(); view(dan, "portal"); dan.locator("#po-hello").wait_for()
    wait(dan, "document.getElementById('po-hello').textContent !== ''")
    check("welcome_stays_hidden", dan.locator("#po-welcome").is_hidden())
    staff.reload(); view(staff, "checks")
    wait(staff, "document.querySelectorAll('#cl-people > li').length === 2")
    person = staff.locator("#cl-people > li", has_text="Dan Director")
    person.get_by_role("button", name="Remove access").click(); person.get_by_role("button", name="Tap again to remove").click()
    wait(staff, "document.querySelectorAll('#cl-people > li').length === 1")
    dan.reload(); view(dan, "signin")
    check("removed_client_is_signed_out", dan.locator("#tabs").is_hidden())
    staff.click(".tabs a[data-view=account]"); view(staff, "account"); staff.locator("#audit li").first.wait_for()

    staff.context.set_offline(True)
    staff.reload(); staff.wait_for_timeout(600)
    check("app_opens_with_no_connection_and_says_so", staff.locator("#title").count() == 1 and "Cannot reach the server" in (staff.locator("#flash").text_content() or ""))
    staff.context.set_offline(False)
    staff.reload(); view(staff, "account")                # back where it was, once the connection returns
    check("returns_to_the_same_screen_when_back_online", "Cannot reach" not in (staff.locator("#flash").text_content() or ""))

    big = wide().new_page()
    big.goto(args.url); view(big, "signin")
    big.fill("#si-email", f"cleo{stamp}@example.com"); big.fill("#si-password", "another long passphrase"); big.click("#f-signin button[type=submit]")
    view(big, "portal"); big.locator("#po-approve .card").wait_for()
    cols = big.evaluate("getComputedStyle(document.getElementById('view-portal')).gridTemplateColumns.split(' ').length")
    check("client_home_on_a_wide_screen", cols == 2)
    ui_rules(big, "portal_wide")
    shot(big, "portal-wide")
    check("no_script_errors", not errors, f"errors={len(errors)}" + (f" first={errors[0][:120]}" if errors else ""))
    browser.close()


def business(pw, args):
    """The parts around the product: website, sign-up from it, getting started, membership, support, and the operator's screen. Needs --db for the operator command."""
    import sqlite3
    import subprocess
    from lib.shell import identity
    browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    practice, _, size = screens(browser, args)
    other_size = "phone" if size == "desktop" else "desktop"
    other = lambda: browser.new_context(**(PHONE if size == "desktop" else DESKTOP), color_scheme=args.scheme, locale="en-GB")     # the website is also checked at the other size
    root, errors, stamp = args.url.rsplit("/app", 1)[0], [], str(int(time.time() * 1000))[-8:]
    shot = lambda page, name: page.screenshot(path=str(pathlib.Path(args.shots) / f"{name}.png")) if args.shots else None

    # -- the website: a visitor from a practice, at the practice's size; the home page at the other size too
    page = practice().new_page()
    page.on("pageerror", lambda e: errors.append(str(e)) if "boom for the test" not in str(e) else None)
    page.goto(root + "/")
    screen_is(page, size)
    check("website_home", "Draft year-end packs" in page.locator("h1").text_content() and page.get_by_role("link", name="Start a free trial").first.get_attribute("href") == "/app#signup")
    ui_rules(page, f"site_home_{size}")
    shot(page, f"site-home-{size}")
    page.goto(root + "/pricing")
    check("website_pricing_shows_limits_and_no_invented_price", "Price to be set" in page.locator("main").text_content() and "Up to 200 clients" in page.locator("main").text_content())
    ui_rules(page, f"site_pricing_{size}")
    page.goto(root + "/help"); page.locator("details").first.click()
    check("website_help", page.locator("details").count() >= 9 and page.locator("details p").first.is_visible())
    page.goto(root + "/privacy")
    check("legal_pages_marked_as_drafts", "Draft. Not yet reviewed by a solicitor" in page.locator("main").text_content())
    page.goto(root + "/contact")
    ui_rules(page, f"site_contact_{size}")
    page.fill("#name", "Vera Visitor"); page.fill("#email", "vera@nodot"); page.fill("#subject", "Before I sign up"); page.fill("#body", "Do you handle VAT?"); page.click("button[type=submit]")
    check("contact_form_refuses_a_bad_address_and_keeps_the_text", "valid email address" in page.locator("main").text_content() and page.input_value("#body") == "Do you handle VAT?")
    page.fill("#email", f"vera{stamp}@example.com"); page.click("button[type=submit]")
    check("contact_form_sends", "Thank you" in page.locator("h1").text_content())
    big = other().new_page(); big.goto(root + "/")
    ui_rules(big, f"site_home_{other_size}")
    shot(big, f"site-home-{other_size}")

    # -- sign up from the website; getting started
    page.goto(root + "/"); page.get_by_role("link", name="Start a free trial").first.click()
    view(page, "signup")
    owner = f"first{stamp}@example.com"
    page.fill("#su-name", "Fay First"); page.fill("#su-email", owner); page.fill("#su-password", "a long enough passphrase"); page.fill("#su-practice", "First Steps & Co"); page.click("#f-signup button[type=submit]")
    view(page, "clients"); page.locator("#onb-card").wait_for(state="visible")
    check("getting_started_list_shown", page.locator("#onb-count").text_content() == "0 of 6 done" and page.locator("#onb-list > li").count() == 6)
    ui_rules(page, "getting_started")
    shot(page, "getting-started")
    page.click("#b-sample"); view(page, "upload", timeout=SAMPLE_WAIT); wait(page, "document.getElementById('doc-total').textContent.includes('files')")
    page.click(".tabs a[data-view=clients]"); view(page, "clients")
    wait(page, "document.getElementById('onb-count').textContent === '2 of 6 done'")
    check("getting_started_ticks_itself", page.locator("#onb-list .pill.ok").count() == 2)

    # -- membership, practice details, help and support
    page.click(".tabs a[data-view=account]"); view(page, "account")
    wait(page, "document.getElementById('mb-status').textContent.includes('free trial')")
    check("membership_shows_trial_and_usage", "30 days of the free trial left" in page.locator("#mb-status").text_content() and "1 of 3 clients used" in page.locator("#mb-usage").text_content() and "Price to be set" in page.locator("#mb-plans").text_content())
    page.fill("#mb-note", "Ten clients by March"); page.click("#b-plan")
    wait(page, "document.getElementById('mb-plans').textContent.includes('You have asked')")
    check("plan_change_asked", page.locator("#b-plan").is_hidden())
    page.fill("#pr-name", "First Steps and Partners"); page.click("#b-practice")
    wait(page, "document.getElementById('title').textContent === 'First Steps and Partners'")
    check("practice_renamed", True)
    check("help_inside_the_app", page.locator("#help-list details").count() >= 7)
    page.click("#f-support button[type=submit]"); page.locator("#sp-err").wait_for(state="visible")
    page.fill("#sp-subject", "Zip upload"); page.fill("#sp-body", "My zip was refused. Why?"); page.click("#f-support button[type=submit]")
    wait(page, "document.getElementById('sp-list').textContent.includes('Waiting for us')")
    check("support_request_sent", True)
    ui_rules(page, "account_business")
    refused = page.evaluate("fetch('/api/admin/overview').then(r => r.status)")
    check("practice_cannot_open_the_operator_screen", refused == 403 and page.locator(".tabs a[data-view=operator]").is_hidden(), f"status={refused}")
    page.evaluate("setTimeout(() => { throw new Error('boom for the test'); }, 0)"); page.wait_for_timeout(500)

    # -- the operator: made by command, must have two-step sign-in
    op = practice().new_page()
    op.on("pageerror", lambda e: errors.append(str(e)))
    op.goto(args.url)
    op_email = f"operator{stamp}@example.com"
    sign_up(op, "Olly Operator", op_email, "operator long passphrase", practice="The Service")
    view(op, "clients")
    made = subprocess.run([sys.executable, str(ROOT / "scripts" / "admin.py"), "--db", args.db, "make-operator", "--email", op_email], capture_output=True, text=True)
    op.reload(); view(op, "clients")
    early = op.evaluate("fetch('/api/admin/overview').then(r => r.status)")
    check("operator_needs_two_step_sign_in", made.returncode == 0 and early == 403, f"status={early}")
    op.click(".tabs a[data-view=account]"); view(op, "account"); wait(op, "document.getElementById('ts-status').textContent === 'Password only'")
    op.click("#b-ts-setup"); op.locator("#ts-secret").wait_for(state="visible")
    op.fill("#ts-code", identity.totp_now(op.locator("#ts-secret").text_content().replace(" ", ""))); op.click("#b-ts-on"); op.locator("#ts-recovery").wait_for(state="visible")
    op.click(".tabs a[data-view=operator]"); view(op, "operator")
    wait(op, "document.getElementById('op-practices').children.length >= 2")
    text = op.locator("#view-operator").text_content()
    check("operator_sees_requests_and_counts", "First Steps and Partners asks for the practice plan" in text and "Ten clients by March" in text and "Before I sign up" in text and "Zip upload" in text and "340 documents" in text)
    check("operator_sees_app_errors", "boom for the test" in op.locator("#op-errors").text_content())
    check("operator_screen_has_no_way_into_a_practice", op.locator("#view-operator a").count() == 0)
    ui_rules(op, f"operator_{size}")
    shot(op, f"operator-{size}")
    op.locator("#op-plans").get_by_role("button", name="Approve").click()
    wait(op, "document.getElementById('op-plans').textContent.includes('None waiting')")
    ticket = op.locator("#op-tickets > li", has_text="Zip upload")
    ticket.locator("textarea").fill("Zips over 30 MB are refused. Split it in two."); ticket.get_by_role("button", name="Send reply").click()
    wait(op, "document.getElementById('op-tickets').textContent.includes('You replied: Zips over 30 MB')")
    page.reload(); view(page, "account")
    wait(page, "document.getElementById('mb-plan').textContent === 'Practice'")
    wait(page, "document.getElementById('sp-list').textContent.includes('Support:')")
    check("practice_moved_to_the_paid_plan", "200 clients used" in page.locator("#mb-usage").text_content() and "Support: Zips over 30 MB" in page.locator("#sp-list").text_content())

    # -- a trial that has run out: read, do not add
    late = practice().new_page()
    late.goto(args.url)
    sign_up(late, "Lena Late", f"late{stamp}@example.com", "a long enough passphrase", practice="Late & Co")
    view(late, "clients")
    late.click("#b-sample"); view(late, "upload", timeout=SAMPLE_WAIT); wait(late, "document.getElementById('doc-total').textContent.includes('files')")
    db = sqlite3.connect(args.db); db.execute("UPDATE orgs SET trial_ends=1 WHERE name='Late & Co'"); db.commit(); db.close()
    late.reload(); view(late, "upload")
    wait(late, "!document.getElementById('notice').hidden")
    check("ended_trial_is_announced", "free trial has ended" in late.locator("#notice").text_content())
    late.click(".tabs a[data-view=report]"); view(late, "report"); wait(late, "document.getElementById('kpis').children.length === 4")
    late.click(".tabs a[data-view=clients]"); view(late, "clients")
    late.click("#b-sample-vat"); late.locator("#flash").wait_for(state="visible")
    check("ended_trial_can_read_but_not_add", "trial has ended" in late.locator("#flash").text_content())
    ui_rules(late, "trial_ended")
    check("no_script_errors", not errors, f"errors={len(errors)}" + (f" first={errors[0][:120]}" if errors else ""))
    browser.close()


def demo(pw, args):
    browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    practice, _, size = screens(browser, args)              # the read-only demo shows the practice's screens
    page = practice().new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(pathlib.Path(args.demo).resolve().as_uri())
    page.locator("#client-list .card h3").first.wait_for()
    screen_is(page, size)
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
    parser.add_argument("--security", action="store_true")
    parser.add_argument("--client", action="store_true")
    parser.add_argument("--business", action="store_true")
    parser.add_argument("--screen", choices=["desktop", "phone"], help="size of the practice's own screens: desktop unless given, except the short default run, which is the phone unless given. Clients are always on a phone.")
    parser.add_argument("--db")
    parser.add_argument("--shots")
    args = parser.parse_args()
    if args.shots:
        pathlib.Path(args.shots).mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as pw:
            if args.demo:
                demo(pw, args)
            elif args.security:
                security(pw, args)
            elif args.client:
                client_flow(pw, args)
            elif args.business:
                business(pw, args)
            elif args.full:
                files, exp = make_company.generate(7)
                with tempfile.TemporaryDirectory() as tmp:
                    full(pw, args, files, exp, tmp)
            else:
                quick(pw, args)
    except Exception as error:                       # say where the walk-through stopped, in one line a log reader can find
        import traceback
        at = [f for f in traceback.extract_tb(error.__traceback__) if f.filename == __file__ and f.name not in ("main", "wait", "view", "sign_up", "open_step")]
        waiting = [l.strip() for l in str(error).splitlines() if "waiting for" in l or "locator(" in l][:1]
        print(f"workflow_ui status=fail stopped_at_line={at[-1].lineno if at else '?'} doing={(at[-1].line or '')[:170]!r} error={type(error).__name__} {' '.join(waiting)[:160]}", flush=True)
        return 1
    mode = "demo" if args.demo else "business" if args.business else "client" if args.client else "security" if args.security else "full" if args.full else "quick"
    screen = "desktop+phone" if args.client else args.screen or ("phone" if mode == "quick" else "desktop")
    print(f"workflow_ui mode={mode} screen={screen} scheme={args.scheme} status={'fail' if bad else 'pass'} failed={bad}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
