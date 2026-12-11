#!/usr/bin/env python3
"""One new practice, its team and one client company, taken through every function on the real screens.

  demo_practice.py --out /tmp/demo            # starts its own server on a fresh database, with email kept in an outbox

The cast is invented. The practice's own people, the operator and the website visitor are on a desktop browser; the client and his bookkeeper are on
a phone. The story: a visitor reads the website and writes in; the owner signs up, confirms her email,
sets up the practice and invites two colleagues; a colleague adds a VAT-registered client and invites its director;
the director joins from his phone, fills in the company details, accepts the engagement letter and sends documents;
the practice records its checks, loads the year's paperwork, asks a question, signs off; the director approves;
the operator approves the plan and answers support; then exports, backups, removals and deleting the practice.

It writes a screenshot per scene, one film of the scenes (if ffmpeg is installed), and a list of which of the
server's routes the story reached and which it did not. Needs Playwright and Chrome.
"""
import argparse
import datetime
import json
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "apps" / "accountant"))
import make_company  # noqa: E402
import test_scans  # noqa: E402
import test_workflow_ui as ui  # noqa: E402
from lib.shell import identity  # noqa: E402

check, wait, view, sign_up, ui_rules = ui.check, ui.wait, ui.view, ui.sign_up, ui.ui_rules
PRACTICE = "Saltmarsh Demo Accountants"
LETTER = ("INVENTED TEXT FOR A DEMONSTRATION. NOT A REAL ENGAGEMENT LETTER.\n\n"
          "1. What we will do. We will prepare the company's annual accounts and Corporation Tax return for the year stated, from the records you give us.\n\n"
          "2. What you will do. The directors keep the company's records, give us complete and accurate information, and approve the accounts before they are filed.\n\n"
          "3. Fees. As agreed in writing before work starts.\n\n"
          "4. Ending this engagement. Either of us may end it by giving notice in writing.")
PEOPLE = {"owner": ("Olive Owner", "olive.owner@example.com", "olive owns a long passphrase"), "sam": ("Sam Senior", "sam.senior@example.com", "sam has a long passphrase"),
          "tess": ("Tess Trainee", "tess.trainee@example.com", "tess has a long passphrase"), "dan": ("Dan Director", "dan.director@example.com", "dan has a long passphrase"),
          "operator": ("Olly Operator", "olly.operator@example.com", "olly has a long passphrase")}


def story(pw, url, db, out, files, exp):
    root = url.rsplit("/app", 1)[0]
    company = exp["company"]["name"]
    browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    seen, errors, scenes = set(), [], []
    (out / "scenes").mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp())

    def person(kind, watch=True):
        """kind "desktop": the practice's own people, the operator and visitors to the website. kind "phone": a practice's client, or anyone opening a link that needs no sign-in."""
        context = browser.new_context(**(ui.DESKTOP if kind == "desktop" else ui.PHONE), locale="en-GB", accept_downloads=True)
        context.on("request", lambda r: seen.add((r.method, urllib.parse.urlparse(r.url).path)))
        page = context.new_page()
        page.on("download", lambda d: seen.add(("GET", urllib.parse.urlparse(d.url).path)))      # a download is a request the listener above does not report
        if watch:
            page.on("pageerror", lambda e: errors.append(str(e)))
        return page

    def scene(page, caption, who):
        path = out / "scenes" / f"{len(scenes) + 1:02d}.png"
        page.screenshot(path=str(path))
        scenes.append({"file": path.name, "caption": caption, "who": who})

    def mail(address, part="code is: "):
        for _ in range(60):
            row = sqlite3.connect(db).execute("SELECT body FROM outbox WHERE to_addr=? AND body LIKE ? ORDER BY id DESC LIMIT 1", (address, f"%{part}%")).fetchone()
            if row:
                return row[0]
            time.sleep(0.1)
        raise TimeoutError(f"no email to {address} containing {part!r}")

    code_for = lambda address: mail(address).split("code is: ")[1].split()[0]
    subjects = lambda address: [r[0] for r in sqlite3.connect(db).execute("SELECT subject FROM outbox WHERE to_addr=? ORDER BY id", (address,))]
    tab = lambda page, name: (page.click(f".tabs a[data-view={name}]"), view(page, name))
    admin = lambda *a: subprocess.run([sys.executable, str(ROOT / "scripts" / "admin.py"), "--db", str(db), *a], capture_output=True, text=True)

    def two_taps(row, first, second):
        """Buttons that need a second tap to confirm. A screen that is still loading redraws its lists, which puts the button back to its first state: tap again."""
        for _ in range(5):
            row().get_by_role("button", name=first, exact=True).click()
            try:
                row().get_by_role("button", name=second, exact=True).click(timeout=2500)
                return
            except Exception:
                continue
        raise TimeoutError(f"could not confirm {first!r}")

    def confirm_email(page, address):
        view(page, "verify")
        page.fill("#v-code", code_for(address)); page.click("#f-verify button[type=submit]")

    def two_step_on(page):
        tab(page, "account"); wait(page, "document.getElementById('ts-status').textContent === 'Password only'")
        page.click("#b-ts-setup"); page.locator("#ts-secret").wait_for(state="visible")
        secret = page.locator("#ts-secret").text_content().replace(" ", "")
        page.fill("#ts-code", identity.totp_now(secret)); page.click("#b-ts-on"); page.locator("#ts-recovery").wait_for(state="visible")
        return secret, page.locator("#ts-recovery").text_content().split()

    def open_client(page):
        tab(page, "clients"); page.locator("#client-list .card", has_text=company).wait_for()
        page.locator("#client-list .card", has_text=company).get_by_role("button").first.click()
        wait(page, f"document.getElementById('sub').textContent.includes({json.dumps(company)})")

    # ---- 1. a visitor reads the website and writes in
    visitor = person("desktop")
    visitor.goto(root + "/")
    check("website_home", "year-end packs" in visitor.locator("h1").text_content() and visitor.get_by_role("link", name="Start a free trial").count() >= 1)
    scene(visitor, "A visitor reads the public website", "Visitor")
    pages = {}
    for path in ("/pricing", "/help", "/privacy", "/terms", "/data-processing"):
        visitor.goto(root + path); pages[path] = visitor.locator("main").text_content()
    check("website_pricing_help_and_legal_pages", "Price to be set" in pages["/pricing"] and all("Draft. Not yet reviewed by a solicitor" in pages[p] for p in ("/privacy", "/terms", "/data-processing")))
    visitor.goto(root + "/contact")
    visitor.fill("#name", "Vera Visitor"); visitor.fill("#email", "vera.visitor@example.com"); visitor.fill("#subject", "Do you handle VAT?"); visitor.fill("#body", "We have forty limited-company clients, most VAT registered.")
    visitor.click("button[type=submit]")
    check("contact_form_sends", "Thank you" in visitor.locator("h1").text_content())

    # ---- 2. the owner signs up from the website, confirms her email, sets the practice up
    owner = person("desktop")
    name, email, password = PEOPLE["owner"]
    owner.goto(root + "/"); owner.get_by_role("link", name="Start a free trial").first.click(); view(owner, "signup")
    owner.fill("#su-name", name); owner.fill("#su-email", email); owner.fill("#su-password", password); owner.fill("#su-practice", "Saltmarsh Demo"); owner.click("#f-signup button[type=submit]")
    view(owner, "verify")
    ui.screen_is(owner, "desktop")
    installable = owner.evaluate("Promise.all([fetch('/manifest.webmanifest').then(r => r.json()).then(j => j.name), fetch('/api/health').then(r => r.json()).then(j => j.ok)])")
    check("app_manifest_and_health_answer", installable == ["Year-end pack", True], f"got={installable}")
    first_code = code_for(email)
    owner.click("#b-resend"); wait(owner, "document.getElementById('flash').textContent.includes('new code has been sent')")
    for _ in range(40):
        if code_for(email) != first_code:
            break
        time.sleep(0.1)
    check("confirmation_code_sent_again_on_request", code_for(email) != first_code)
    scene(owner, "The owner signs up and is asked to confirm her email", "Owner")
    confirm_email(owner, email)
    view(owner, "clients"); owner.locator("#onb-card").wait_for(state="visible")
    check("owner_signed_up_and_confirmed_email", owner.locator("#title").text_content() == "Saltmarsh Demo" and owner.locator("#onb-count").text_content() == "0 of 6 done" and "Welcome" in subjects(email))
    scene(owner, "Her first screen: a getting-started list that ticks itself", "Owner")
    owner_secret, owner_recovery = two_step_on(owner)
    check("owner_two_step_on", owner.locator("#ts-status").text_content() == "Two-step on" and len(owner_recovery) == 8)
    owner.fill("#pr-name", PRACTICE); owner.click("#b-practice"); wait(owner, f"document.getElementById('title').textContent === {json.dumps(PRACTICE)}")
    owner.fill("#br-colour", "#7a1f5c"); owner.click("#b-brand")
    wait(owner, "getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() === '#7a1f5c'")
    owner.fill("#pr-welcome", "Welcome aboard. Bank statements first, please; everything else can follow."); owner.click("#b-welcome")
    wait(owner, "document.getElementById('flash').textContent.includes('Welcome note saved')")
    owner.fill("#pr-letter", LETTER); owner.click("#b-letter")
    wait(owner, "document.getElementById('flash').textContent.includes('Standard letter saved')")
    check("practice_renamed_colour_welcome_note_and_standard_letter_saved", owner.locator("#title").text_content() == PRACTICE)
    owner.locator("#chasing-card").wait_for(state="visible")
    owner.fill("#ch-every", "2"); owner.fill("#ch-limit", "4"); owner.click("#b-chasing"); wait(owner, "document.getElementById('flash').textContent.includes('Chasing settings saved')")
    chasing = owner.evaluate("fetch('/api/practice/chasing').then(r => r.json())")
    check("owner_sets_how_clients_are_chased", chasing["every_days"] == 2 and chasing["limit"] == 4 and chasing["on"] is True and chasing["email_on"] is True, f"got={chasing}")
    owner.locator("#practice-card").scroll_into_view_if_needed()
    scene(owner, "She sets the practice colour, a welcome note for clients and the standard engagement letter", "Owner")

    # ---- 3. two colleagues join by invite code
    team = {}
    for who in ("sam", "tess"):
        before = owner.locator("#invite-code").text_content() if owner.locator("#invite-code").is_visible() else ""
        owner.click("#b-invite"); owner.locator("#invite-code").wait_for(state="visible")
        wait(owner, f"document.getElementById('invite-code').textContent !== {json.dumps(before)}")
        code = owner.locator("#invite-code").text_content()
        page = team[who] = person("desktop")
        page.goto(url)
        sign_up(page, PEOPLE[who][0], PEOPLE[who][1], PEOPLE[who][2], invite=code)
        confirm_email(page, PEOPLE[who][1]); view(page, "clients")
    sam, tess = team["sam"], team["tess"]
    owner.reload(); view(owner, "account"); wait(owner, "document.querySelectorAll('#team > li').length === 3")
    tab(tess, "account"); tess.locator("#team li").first.wait_for()
    check("two_colleagues_joined_as_staff", "Sam Senior" in owner.locator("#team").text_content() and tess.locator("#audit-card").is_hidden() and tess.locator("#b-invite").is_hidden())
    _, sam_recovery = two_step_on(sam)
    sam.fill("#ts-off-password", PEOPLE["sam"][2]); sam.fill("#ts-off-code", sam_recovery[0]); sam.click("#b-ts-off")
    wait(sam, "document.getElementById('ts-status').textContent === 'Password only'")
    check("two_step_turned_on_then_off_with_a_recovery_code", True)
    owner.locator("#member-card").scroll_into_view_if_needed()
    scene(owner, "Two colleagues join with one-use invite codes", "Owner")
    scene(tess, "A trainee's screen: staff see no owner tools", "Trainee")

    # ---- 4. a colleague adds the client company and invites its director
    tab(sam, "clients")
    sam.fill("#c-name", company); sam.fill("#c-from", exp["company"]["period_from"]); sam.fill("#c-to", exp["company"]["period_to"]); sam.fill("#c-employees", str(exp["company"]["employees"])); sam.check("#c-vat")
    sam.click("#f-client button[type=submit]"); view(sam, "upload")
    wait(sam, "document.getElementById('doc-total').textContent !== ''")
    target = (datetime.date.today() + datetime.timedelta(days=10)).isoformat()
    tab(sam, "clients"); mine = lambda: sam.locator("#client-list .card", has_text=company); mine().wait_for()
    mine().get_by_role("button", name="Assign").click(); sam.locator(".c-assign select").wait_for()
    sam.locator(".c-assign select").select_option(label="Sam Senior"); sam.locator(".c-assign input[type=date]").fill(target); mine().get_by_role("button", name="Save").click()
    wait(sam, "document.querySelector('#client-list .c-who') && document.querySelector('#client-list .c-who').textContent.includes('Sam Senior, by')")
    check("client_assigned_to_a_colleague_with_a_target_date", "open task" in mine().text_content())
    tab(sam, "checks"); sam.locator("#ob-card").wait_for(state="visible"); wait(sam, "document.getElementById('ob-count').textContent === '0 of 5 done'")
    check("client_added_with_an_empty_onboarding_record", sam.input_value("#ob-letter") == LETTER and "Not given yet" in sam.locator("#ob-details").text_content())
    sam.fill("#ci-name", "Dan"); sam.fill("#ci-email", PEOPLE["dan"][1]); sam.check("#ci-checklist"); sam.click("#b-client-invite")
    sam.locator("#client-invite-link").wait_for(state="visible")
    wait(sam, "document.querySelectorAll('#rq-list > li').length === 6")
    invite = mail(PEOPLE["dan"][1], "create your account: ")
    link = invite.split("create your account: ")[1].split()[0]
    check("client_invited_by_email_with_checklist_waiting", "Emailed to" in sam.locator("#client-invite-note").text_content() and link == sam.locator("#client-invite-link").text_content()
          and PRACTICE in invite and sam.locator("#rq-list > li").count() == 6)
    sam.locator("#client-card").scroll_into_view_if_needed()
    scene(sam, "A senior adds the client company and invites its director by email, with the year-end checklist waiting", "Senior")

    tab(owner, "clients"); owner.locator("#onb-card").wait_for(state="visible")
    wait(owner, "document.getElementById('onb-count').textContent === '4 of 6 done'")
    owner.click("#b-onb-hide"); owner.locator("#onb-card").wait_for(state="hidden")
    owner.reload(); view(owner, "clients"); owner.locator("#client-list .card").first.wait_for()
    check("getting_started_ticked_itself_and_stays_hidden", owner.locator("#onb-card").is_hidden())

    # ---- 5. the director joins from his phone and is onboarded
    dan = person("phone")
    name, email, password = PEOPLE["dan"]
    dan.goto(link); view(dan, "signup"); dan.locator("#su-invited").wait_for(state="visible")
    check("invite_link_says_who_and_for_which_company", PRACTICE in dan.locator("#su-invited").text_content() and company in dan.locator("#su-invited").text_content())
    scene(dan, "The director opens the emailed link: it says who invited him and for which company", "Client")
    dan.fill("#su-name", name); dan.fill("#su-email", email); dan.fill("#su-password", password); dan.click("#f-signup button[type=submit]")
    confirm_email(dan, email)
    view(dan, "portal"); dan.locator("#po-welcome").wait_for(state="visible")
    ui.screen_is(dan, "phone", who="client")
    welcome = dan.locator("#po-welcome").text_content()
    check("client_welcomed_with_the_note_and_first_steps", "Bank statements first" in welcome and "1 of 5 done" in welcome and dan.locator("#po-open").text_content() == "6"
          and "Your account is ready" in subjects(email))
    check("client_sees_the_practice_colour", dan.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()") == "#7a1f5c")
    ui_rules(dan, "story_client_home")
    scene(dan, "His first screen: the practice's welcome and five first steps", "Client")
    answers = {"company_number": "1234", "registered_office": "Unit 3, Tannery Yard, Leeds LS2 7EW", "trade": "Graphic and packaging design", "directors": "Dan Director", "shareholders": "Dan Director 100%",
               "vat_number": "GB 123 4567 89", "bank": "A high-street bank", "contact_phone": "01632 960123"}
    for key, value in answers.items():
        dan.fill(f"#od-{key}", value)
    dan.select_option("#od-payroll", "Yes")
    dan.locator("#po-details").get_by_role("button", name="Send to your accountant").click(); dan.locator("#od-err").wait_for(state="visible")
    check("bad_company_number_refused", "Company number" in dan.locator("#od-err").text_content())
    dan.locator("#od-company_number").scroll_into_view_if_needed()
    scene(dan, "He tells the practice about the company; a wrong company number is refused", "Client")
    dan.fill("#od-company_number", "01234567"); dan.locator("#po-details").get_by_role("button", name="Send to your accountant").click()
    wait(dan, "document.querySelector('#po-details .pill').textContent === 'Sent'")
    sam.reload(); view(sam, "checks"); wait(sam, "document.getElementById('ob-count').textContent === '1 of 5 done'")
    check("company_details_reach_the_practice", "Graphic and packaging design" in sam.locator("#ob-details").text_content() and "01234567" in sam.locator("#ob-details").text_content())
    sam.click("#b-ob-letter"); wait(sam, "document.getElementById('ob-letter-state').textContent.includes('Waiting for the client')")
    check("engagement_letter_sent_and_emailed", "Your engagement letter is ready" in subjects(email))
    dan.reload(); view(dan, "portal"); dan.locator("#po-letter .card").wait_for()
    dan.fill("#el-name", "Somebody Else"); dan.check("#el-agree"); dan.locator("#po-letter").get_by_role("button", name="Accept the letter").click(); dan.locator("#el-err").wait_for(state="visible")
    check("letter_needs_his_own_name", "exactly as on your account" in dan.locator("#el-err").text_content())
    ui_rules(dan, "story_client_letter")
    dan.locator("#po-letter").scroll_into_view_if_needed()
    scene(dan, "He reads the engagement letter and accepts it by typing his name", "Client")
    dan.fill("#el-name", name); dan.locator("#po-letter").get_by_role("button", name="Accept the letter").click()
    wait(dan, "document.querySelector('#po-letter .pill').textContent === 'Accepted'")
    with dan.expect_download() as got:
        dan.locator("#po-letter").get_by_role("link", name="Download a copy").click()
    copy = pathlib.Path(got.value.path()).read_text()
    check("client_keeps_a_copy_of_the_accepted_letter", "Accepted by Dan Director" in copy and "INVENTED TEXT" in copy)
    dan.locator("#po-welcome").get_by_role("button", name="Hide this").click(); dan.locator("#po-welcome").wait_for(state="hidden")
    dan.reload(); view(dan, "portal"); wait(dan, "document.getElementById('po-hello').textContent !== ''")
    check("client_hides_the_welcome_for_good", dan.locator("#po-welcome").is_hidden())
    sam.reload(); view(sam, "checks"); wait(sam, "document.getElementById('ob-count').textContent === '2 of 5 done'")
    sam.click("#b-ob-id"); sam.locator("#ob-id-err").wait_for(state="visible")
    sam.fill("#ob-id-method", "Passport and a utility bill, seen on a video call"); sam.select_option("#ob-id-risk", "normal"); sam.fill("#ob-id-note", "Matches the director on the public register"); sam.click("#b-ob-id")
    wait(sam, "document.getElementById('ob-id-state').textContent.includes('Recorded by Sam Senior')")
    sam.select_option("#ob-auth", "requested"); sam.select_option("#ob-clear", "not_needed"); sam.click("#b-ob-progress")
    wait(sam, "document.getElementById('ob-count').textContent === '4 of 5 done'")
    sam.select_option("#ob-auth", "received"); sam.click("#b-ob-progress")
    wait(sam, "document.getElementById('ob-count').textContent === '5 of 5 done'")
    with sam.expect_download() as got:
        sam.click("#ob-letter-copy")
    check("practice_records_its_own_checks", "Accepted by Dan Director" in sam.locator("#ob-letter-state").text_content() and sam.locator("#ob-steps .pill.ok").count() == 5
          and "Accepted by Dan Director" in pathlib.Path(got.value.path()).read_text())
    ui_rules(sam, "story_onboarding_wide")
    sam.evaluate("document.getElementById('ob-card').scrollIntoView()")
    scene(sam, "The practice records what it did itself: identity check, HMRC authorisation, clearance. Onboarding is 5 of 5", "Senior")

    # ---- 6. documents: the director from his phone, the practice in bulk
    for rel, data in files.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True); (work / rel).write_bytes(data)
    (work / "all-documents.zip").write_bytes(make_company.bundle(files))
    test_scans.ME = company
    paper, taxi = test_scans.pdf("A")[0], test_scans.pdf("B")[0]
    (work / "paperbark-october.pdf").write_bytes(paper)
    (work / "taxi-receipt.png").write_bytes(test_scans.as_picture(taxi, work)[0])
    dan.set_input_files("#po-file", [str(work / "bank" / "statement-2025-04.csv"), str(work / "bank" / "statement-2025-05.csv"), str(work / "paperbark-october.pdf")])
    wait(dan, "document.getElementById('po-sent').textContent === '3'", timeout=30000)
    dan.set_input_files("#po-photo", str(work / "taxi-receipt.png"))
    wait(dan, "document.getElementById('po-sent').textContent === '4'", timeout=30000)
    sent = dan.locator("#po-uploads").text_content()
    check("client_sends_statements_a_pdf_and_a_photo", sent.count("Received") == 2 and sent.count("With your accountant to check") == 2)
    dan.locator("#po-uploads").scroll_into_view_if_needed()
    scene(dan, "He sends two bank statements, a PDF bill and a photographed receipt, and sees what happened to each", "Client")
    payroll = sam.locator("#rq-list > li", has_text="Payroll summary")
    payroll.get_by_role("button", name="Make a link that needs no sign-in").click(); payroll.locator(".code").wait_for(state="visible")
    guest = person("phone")
    guest.goto(payroll.locator(".code").text_content()); view(guest, "link"); guest.locator("#link-body .card h3").wait_for()
    guest.fill("#lk-name", "Bea Bookkeeper"); guest.fill("#lk-text", "Payroll summary attached for the year.")
    guest.locator("#link-body input[type=file]").set_input_files(str(work / "payroll-2025-26.csv"))
    wait(guest, "document.getElementById('link-body').textContent.includes('payroll-2025-26.csv')", timeout=20000)
    guest.get_by_role("button", name="Send answer").click(); wait(guest, "document.querySelector('#link-body .pill').textContent === 'Sent'")
    scene(guest, "The client's bookkeeper answers one request from a link, with no account", "Bookkeeper")
    tab(sam, "upload")
    sam.set_input_files("#file", str(work / "all-documents.zip"))
    wait(sam, f"document.getElementById('up-accepted') && document.getElementById('up-accepted').textContent === '{exp['documents']['accepted'] - 3}'", timeout=40000)
    total = len(files) + 3 + 2                    # the statements and payroll file already sent are refused as duplicates; plus the PDF and the photo
    wait(sam, f"document.getElementById('doc-total').textContent === '{total} files'")
    listed = sam.locator("#doc-list").text_content()
    check("year_of_paperwork_loaded_and_problems_explained", all(why in listed for why in ("already uploaded", "does not add up", "running balance breaks", "in EUR")), f"files={total}")
    scene(sam, "The practice loads the year's paperwork as one zip: 340 files read in seconds, each problem explained", "Senior")
    for filename, expect in (("paperbark-october.pdf", "Paperbark Supplies Ltd"), ("taxi-receipt.png", "CityHop Taxis Ltd")):
        row = sam.locator("#doc-list > li", has_text=filename)
        row.get_by_role("button", name="Check and confirm").click(); row.locator("select").wait_for(state="visible")
        values = row.evaluate("li => [...li.querySelectorAll('input, select')].map(e => e.value)")
        check(f"scan_read_for_checking_{filename.split('.')[1]}", expect in values, f"got={values}")
        if filename.endswith(".png"):
            row.scroll_into_view_if_needed(); scene(sam, "A photographed receipt is read and held until a person confirms each figure", "Senior")
        row.get_by_role("button", name="Confirm and add to the books").click()
        wait(sam, f"!document.getElementById('doc-list').textContent.includes({json.dumps(filename)})")
    check("both_scans_confirmed_into_the_books", sam.locator("#doc-list > li").count() == exp["documents"]["held"] + exp["documents"]["rejected"] + 3)

    # ---- 7. checks, a question to the client, the answer
    tab(sam, "checks"); wait(sam, "document.querySelectorAll('#chk-list .card').length > 0")
    asked = sam.locator("#chk-list .card", has_text="Money out with no document").first
    asked.get_by_role("button", name="Ask the client about this").click()
    late = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()       # wanted three days ago, so the Work screen has an overdue task to show
    sam.fill("#rq-due", late); sam.click("#f-request button[type=submit]")
    wait(sam, "document.querySelectorAll('#rq-list > li').length === 7")
    check("check_becomes_a_question_and_the_client_is_emailed", "Money out with no document" in mail(email, "Money out with no document") and subjects(email)[-1] == f"{PRACTICE} needs something from you")
    scene(sam, "The books raise checks; one becomes a question to the client in one tap", "Senior")
    dan.reload(); view(dan, "portal"); wait(dan, "document.getElementById('po-open').textContent === '6'")
    card = dan.locator("#po-requests .card", has_text="Money out with no document")
    card.locator("textarea").fill("That was the studio door repair. I have no invoice for it."); card.get_by_role("button", name="Send answer").click()
    wait(dan, "document.getElementById('po-open').textContent === '5'")
    told = mail(PEOPLE["sam"][1], "has answered")
    check("assigned_colleague_emailed_when_the_client_answers", "Money out with no document" in told and f"{company}: answered Money out with no document" in subjects(PEOPLE["sam"][1]))
    sam.reload(); view(sam, "checks"); wait(sam, "document.getElementById('rq-list').textContent.includes('studio door repair')")
    mine = sam.locator("#rq-list > li", has_text="studio door repair")
    mine.locator("textarea").fill("Thanks. We will treat it as repairs."); mine.get_by_role("button", name="Reply", exact=True).click()
    wait(sam, "document.getElementById('rq-list').textContent.includes('treat it as repairs')")
    sam.reload(); view(sam, "checks"); wait(sam, "document.getElementById('rq-list').textContent.includes('Bea Bookkeeper (by link)')")
    closing = sam.locator("#rq-list > li", has_text="Payroll summary")
    closing.get_by_role("button", name="Close").click(); wait(sam, "document.getElementById('rq-list').textContent.includes('Closed')")
    sam.locator("#rq-list > li", has_text="Payroll summary").get_by_role("button", name="Reopen").click()
    wait(sam, "!document.getElementById('rq-list').textContent.includes('Closed')")
    sam.locator("#rq-list > li", has_text="Payroll summary").get_by_role("button", name="Close").click(); wait(sam, "document.getElementById('rq-list').textContent.includes('Closed')")
    check("answers_thread_link_close_and_reopen", "Bea Bookkeeper (by link)" in sam.locator("#rq-list").text_content())
    before = sam.locator("#rq-list > li").count()
    sam.select_option("#rq-template", "missing_paperwork"); sam.click("#b-template")
    wait(sam, f"document.querySelectorAll('#rq-list > li').length > {before}")
    check("second_checklist_sent_from_a_template", "requests sent" in sam.locator("#flash").text_content(), f"requests={sam.locator('#rq-list > li').count()}")

    # ---- 7b. the Work screen: every task, most urgent first, by person
    tab(owner, "work"); owner.locator("#wk-list li").first.wait_for()
    board = owner.evaluate("S.work")
    tasks, kinds = board["tasks"], {t["kind"] for t in board["tasks"]}
    order = [(0 if t["urgency"] == "overdue" else 1 if t["due"] else 2, t["due"] or "") for t in tasks if t["urgency"] != "overdue"]
    honest = all((t["urgency"] == "none") == (t["due"] is None) or t["urgency"] == "overdue" for t in tasks) and all(t["assignee"] == "Sam Senior" for t in tasks)
    check("work_lists_every_kind_of_task_sorted_by_date", {"question", "documents", "review", "filing", "target"} <= kinds and order == sorted(order) and honest, f"kinds={sorted(kinds)}")
    tiles = [int(x) for x in owner.locator("#wk-kpis .v").all_text_contents()]
    u, by = board["summary"]["by_urgency"], board["summary"]["by_waiting"]
    check("work_figures_agree_with_the_list", tiles == [u["overdue"], u["soon"], by["client"], by["practice"]] and sum(u.values()) == len(tasks) == by["client"] + by["practice"]
          and owner.locator("#wk-list li").count() == len(tasks) and sum(p["open"] for p in board["summary"]["by_person"]) == len(tasks), f"tiles={tiles} tasks={len(tasks)}")
    check("owner_sees_everyone_and_charts_are_described", owner.locator("[data-wk=all]").get_attribute("aria-pressed") == "true" and "Bar chart of tasks due" in owner.get_attribute("#wk-months", "aria-label")
          and "Sam Senior" in owner.get_attribute("#wk-people", "aria-label"))
    ui_rules(owner, "story_work_desktop")
    scene(owner, "The Work screen: every task across clients, most urgent first, with who has it", "Owner")
    owner.evaluate("document.getElementById('wk-list').scrollIntoView()")
    scene(owner, "Tasks are worked out from the records, grouped by urgency and marked by shape as well as colour", "Owner")
    tab(sam, "work"); sam.locator("#wk-list li").first.wait_for()
    check("a_colleague_lands_on_their_own_tasks", sam.locator("[data-wk=mine]").get_attribute("aria-pressed") == "true" and sam.locator("#wk-list li").count() == len(tasks))
    two_taps(lambda: sam.locator("#wk-list li", has_text="Pay Corporation Tax"), "Mark as done", "Tap again to confirm")
    wait(sam, "!document.getElementById('wk-list').textContent.includes('Pay Corporation Tax')")
    check("a_filing_date_can_be_marked_done", sam.locator("#wk-list li").count() == len(tasks) - 1)
    open_client(sam)

    # ---- 8. the pack: figures, sign-off, the client's approval, downloads
    tab(sam, "report"); wait(sam, "document.getElementById('kpis').children.length === 4"); sam.locator("#vat-account").wait_for(state="visible")
    vat_owed = exp["vat"]["owed"] - 24.00 - 6.30         # the two scanned bills each carry VAT the company can reclaim
    check("vat_account_moves_by_the_two_confirmed_bills", f"£{vat_owed:,.2f}" in sam.locator("#vat-account").text_content() and sam.locator("#sheet-ok").text_content() == "Balances",
          f"want=£{vat_owed:,.2f}")
    ui.open_step(sam, "sales"); sam.locator("#step-sales").get_by_role("button", name="Approve", exact=True).click()
    wait(sam, "document.getElementById('ring-n').textContent === '1'")
    scene(sam, "The year-end pack: fourteen steps, each with its figures and evidence, approved one by one", "Senior")
    done = sam.evaluate("""(async () => { const p = await (await fetch('/api/companies/' + S.cid + '/pack')).json(); let last;
        for (const st of p.steps) last = await (await fetch('/api/companies/' + S.cid + '/steps/' + st.id + '/decision', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF': S.me.csrf}, body: JSON.stringify({state: 'approved', note: '', fingerprint: st.fingerprint})})).json();
        return last.status; })()""")
    sam.reload(); view(sam, "report"); wait(sam, "document.getElementById('pack-status').textContent === 'Signed off'")
    check("every_step_signed_off", done == "signed_off")
    dan.reload(); view(dan, "portal"); dan.locator("#po-approve .card").wait_for()
    dan.fill("#ap-name", name); dan.check("#ap-agree"); dan.locator("#po-approve").get_by_role("button", name="Approve").click()
    wait(dan, "document.querySelector('#po-approve .pill').textContent === 'Approved'")
    check("client_approves_the_accounts", "Approved by Dan Director" in dan.locator("#po-approve").text_content())
    dan.locator("#po-approve").scroll_into_view_if_needed()
    scene(dan, "The director is shown the figures and approves the accounts", "Client")
    sam.reload(); view(sam, "report"); wait(sam, "document.getElementById('n-client').textContent !== 'Not given'")
    with sam.expect_download() as got:
        sam.click("#dl-report")
    report = pathlib.Path(got.value.path()).read_text()
    with sam.expect_download() as got:
        sam.click("#dl-ledger")
    ledger = pathlib.Path(got.value.path()).read_text().splitlines()
    check("report_and_ledger_download", company in report and "Client approval: given by Dan Director" in report and ledger[0].startswith("Date,Account") and len(ledger) > 1000, f"ledger_lines={len(ledger)}")
    scene(sam, "Signed off by the practice and approved by the client; the report and ledger download", "Senior")
    tab(sam, "clients"); sam.locator("#client-list .card", has_text=company).wait_for()
    check("client_list_shows_onboarding_complete", "Onboarding: 5 of 5 steps done" in sam.locator("#client-list").text_content())

    # ---- 9. membership, support and the operator
    tab(owner, "account"); wait(owner, "document.getElementById('mb-status').textContent.includes('free trial')")
    owner.fill("#mb-note", "Forty clients to move over by March"); owner.click("#b-plan"); wait(owner, "document.getElementById('mb-plans').textContent.includes('You have asked')")
    owner.fill("#sp-subject", "Scanned receipts"); owner.fill("#sp-body", "Can clients photograph receipts on their phone?"); owner.click("#f-support button[type=submit]")
    wait(owner, "document.getElementById('sp-list').textContent.includes('Waiting for us')")
    clumsy = person("desktop", watch=False)
    clumsy.goto(url); view(clumsy, "signin")
    clumsy.evaluate("setTimeout(() => { throw new Error('made-up fault for the story'); }, 0)"); clumsy.wait_for_timeout(600)
    op = person("desktop")
    op.goto(url); sign_up(op, PEOPLE["operator"][0], PEOPLE["operator"][1], PEOPLE["operator"][2], practice="The Service"); confirm_email(op, PEOPLE["operator"][1]); view(op, "clients")
    made = admin("make-operator", "--email", PEOPLE["operator"][1])
    op.reload(); view(op, "clients")
    early = op.evaluate("fetch('/api/admin/overview').then(r => r.status)")
    two_step_on(op)
    tab(op, "operator"); wait(op, "document.getElementById('op-practices').children.length >= 2")
    text = op.locator("#view-operator").text_content()
    check("operator_made_by_command_and_needs_two_step", made.returncode == 0 and early == 403 and PRACTICE in text and "Do you handle VAT?" in text and "Scanned receipts" in text)
    check("operator_cannot_open_a_practice", op.locator("#view-operator a").count() == 0)
    check("operator_sees_a_fault_the_app_reported", "made-up fault for the story" in op.locator("#op-errors").text_content())
    scene(op, "The operator sees plan requests, support and counts, never a practice's documents", "Operator")
    op.locator("#op-plans").get_by_role("button", name="Approve").click(); wait(op, "document.getElementById('op-plans').textContent.includes('None waiting')")
    ticket = op.locator("#op-tickets > li", has_text="Scanned receipts")
    ticket.locator("textarea").fill("Yes: Take a photo on the client's home screen."); ticket.get_by_role("button", name="Send reply").click()
    wait(op, "document.getElementById('op-tickets').textContent.includes('You replied: Yes')")
    owner.reload(); view(owner, "account"); wait(owner, "document.getElementById('mb-plan').textContent === 'Practice'"); wait(owner, "document.getElementById('sp-list').textContent.includes('Support: Yes')")
    check("plan_approved_and_support_answered", "200 clients used" in owner.locator("#mb-usage").text_content() and "Your plan request" in subjects(PEOPLE["owner"][1]))
    owner.locator("#membership-card").scroll_into_view_if_needed() if owner.locator("#membership-card").count() else None
    scene(owner, "The owner asks for the paid plan and for help; both are answered", "Owner")

    # ---- 10. signing in again, passwords, the operator's tools
    owner.click("#b-signout"); view(owner, "signin")
    owner.fill("#si-email", PEOPLE["owner"][1]); owner.fill("#si-password", PEOPLE["owner"][2]); owner.click("#f-signin button[type=submit]"); owner.locator("#si-code-field").wait_for(state="visible")
    owner.fill("#si-code", owner_recovery[0]); owner.click("#f-signin button[type=submit]"); view(owner, "clients")
    check("owner_signs_in_again_with_the_second_step", owner.locator("#title").text_content() == PRACTICE)
    tab(tess, "account"); tess.fill("#pw-current", PEOPLE["tess"][2]); tess.fill("#pw-new", "tess has a newer passphrase"); tess.click("#f-password button[type=submit]")
    wait(tess, "document.getElementById('flash').textContent.includes('Password changed')")
    issued = admin("reset-code", "--email", PEOPLE["tess"][1]).stdout
    reset = person("desktop")
    reset.goto(url + "#reset"); view(reset, "reset"); reset.fill("#r-email", PEOPLE["tess"][1]); reset.click("#b-have-code"); reset.locator("#f-reset-set").wait_for(state="visible")
    reset.fill("#r-code", issued.split("code=")[1].split()[0]); reset.fill("#r-password", "tess was reset by the operator"); reset.click("#f-reset-set button[type=submit]"); view(reset, "signin")
    reset.fill("#si-password", "tess was reset by the operator"); reset.click("#f-signin button[type=submit]"); view(reset, "clients")
    check("password_changed_then_reset_with_an_operator_code", "status=done" in issued)
    tess2 = person("desktop")
    tess2.goto(url + "#reset"); view(tess2, "reset"); tess2.fill("#r-email", PEOPLE["tess"][1]); tess2.click("#f-reset-ask button[type=submit]"); tess2.locator("#f-reset-set").wait_for(state="visible")
    tess2.fill("#r-code", mail(PEOPLE["tess"][1], "reset").split("code is: ")[1].split()[0]); tess2.fill("#r-password", "tess reset it herself by email"); tess2.click("#f-reset-set button[type=submit]"); view(tess2, "signin")
    tess2.fill("#si-password", "tess reset it herself by email"); tess2.click("#f-signin button[type=submit]"); view(tess2, "clients")
    check("password_reset_by_emailed_code", True)
    listed, reminders = admin("list"), admin("send-reminders", "--email", "outbox")
    backup = admin("backup", "--out", str(out / "backup.db"))
    daily = admin("daily", "--backups", str(out / "backups"), "--email", "outbox")
    whole = sqlite3.connect(out / "backup.db").execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    check("operator_tools_list_remind_back_up", PRACTICE in listed.stdout and reminders.returncode == 0 and "integrity=ok" in backup.stdout and daily.returncode == 0 and whole == total,
          f"backup_documents={whole}")

    # ---- 11. the record, the export, removals, and deleting everything
    tab(owner, "account"); owner.locator("#audit li").first.wait_for()
    trail = owner.evaluate("fetch('/api/audit').then(r => r.json())")
    actions = {e["action"] for e in trail["events"]}
    wanted = {"engagement_letter_sent", "engagement_letter_accepted", "client_details_given", "identity_check_recorded", "authorisation_recorded", "clearance_recorded", "client_approved_accounts"}
    check("audit_trail_unaltered_and_complete", trail["intact"] is True and wanted <= actions and owner.locator("#audit-ok").text_content() == "Unaltered", f"missing={sorted(wanted - actions)}")
    owner.locator("#audit-card").scroll_into_view_if_needed()
    scene(owner, "Every action is in a record that shows if it has been altered", "Owner")
    with owner.expect_download() as got:
        owner.click("#dl-export")
    export = json.loads(pathlib.Path(got.value.path()).read_text())
    check("everything_exports_as_json", export["practice"] == PRACTICE and export["clients"][0]["onboarding"]["details"]["trade"] == "Graphic and packaging design" and len(export["clients"][0]["documents"]) == total)
    # a second client, used to show removing things: one document, all documents, then the client itself
    tab(owner, "clients"); owner.click("#b-sample"); view(owner, "upload", timeout=ui.SAMPLE_WAIT); wait(owner, "document.getElementById('doc-total').textContent === '340 files'")
    owner.click("[data-docs=all]"); owner.locator("#doc-list > li").first.wait_for()
    row = owner.locator("#doc-list > li", has=owner.get_by_role("link", name="Download")).first       # a file that is in the books; refused files keep no copy
    with owner.expect_download() as got:
        row.get_by_role("link", name="Download").click()
    kept = pathlib.Path(got.value.path()).stat().st_size
    gone = row.locator(".name").text_content()
    two_taps(lambda: owner.locator("#doc-list > li", has_text=gone).first, "Remove", "Tap again to remove")
    wait(owner, "document.getElementById('doc-total').textContent === '339 files'")
    owner.click("#doc-clear"); owner.locator("#doc-clear").wait_for(state="hidden")       # clears the files that were refused
    cleared = int(owner.locator("#doc-total").text_content().split()[0])
    tab(owner, "clients"); sample = owner.locator("#client-list .card", has_text="Harbour Lane Studio Ltd"); sample.wait_for()
    two_taps(lambda: owner.locator("#client-list .card", has_text="Harbour Lane Studio Ltd"), "Delete", "Tap again to delete")
    wait(owner, "document.querySelectorAll('#client-list .card').length === 1")
    check("document_downloaded_one_removed_refused_ones_cleared_and_client_deleted", kept > 0 and cleared < 339 and company in owner.locator("#client-list").text_content())
    tab(owner, "account"); owner.locator("#audit li").first.wait_for()
    two_taps(lambda: owner.locator("#team > li", has_text="Tess Trainee"), "Remove", "Tap again to remove")
    wait(owner, "document.querySelectorAll('#team > li').length === 2")
    tess2.reload(); view(tess2, "signin")
    open_client(sam); tab(sam, "checks"); wait(sam, "document.querySelectorAll('#cl-people > li').length === 1")
    two_taps(lambda: sam.locator("#cl-people > li", has_text="Dan Director"), "Remove access", "Tap again to remove")
    wait(sam, "document.querySelectorAll('#cl-people > li').length === 0")
    dan.reload(); view(dan, "signin")
    check("colleague_and_client_access_removed", tess2.locator("#tabs").is_hidden() and dan.locator("#tabs").is_hidden())
    tab(owner, "account"); owner.locator("#audit li").first.wait_for()
    wait(owner, "document.getElementById('b-delete').textContent === 'Delete the practice'")
    owner.fill("#del-password", PEOPLE["owner"][2]); owner.click("#b-delete"); wait(owner, "document.getElementById('b-delete').textContent.startsWith('Tap again')"); owner.click("#b-delete")
    view(owner, "signin")
    left = sqlite3.connect(db).execute("SELECT (SELECT COUNT(*) FROM orgs WHERE name=?), (SELECT COUNT(*) FROM documents), (SELECT COUNT(*) FROM onboarding)", (PRACTICE,)).fetchone()
    check("practice_deleted_with_all_its_data", "deleted" in owner.locator("#flash").text_content() and left == (0, 0, 0), f"left={left}")
    scene(owner, "At the end the owner deletes the practice; nothing of it is left on the server", "Owner")
    check("no_script_errors", not errors, f"errors={len(errors)}" + (f" first={errors[0][:120]}" if errors else ""))
    browser.close()
    shutil.rmtree(work, ignore_errors=True)
    return seen, scenes


def coverage(seen, out):
    """Which of the server's routes did the story's browsers reach? Commands run by the operator are not routes and are not counted."""
    import server
    with tempfile.TemporaryDirectory() as tmp:
        routes = [(r[0], r[1]) for r in server.make_app(pathlib.Path(tmp) / "routes.db").routes]
    hit = [(m, p.pattern) for m, p in routes if any(sm == m and p.fullmatch(path) for sm, path in seen)]
    missed = sorted((m, p.pattern) for m, p in routes if (m, p.pattern) not in hit)
    (out / "coverage.json").write_text(json.dumps({"routes": len(routes), "reached": len(hit), "not_reached": [f"{m} {p}" for m, p in missed]}, indent=1))
    return len(routes), len(hit), missed


def film(scenes, out):
    """One captioned frame per scene, joined into a film. A slide show of real screenshots, not a screen recording."""
    from PIL import Image, ImageDraw, ImageFont
    W, H, BAR = 1280, 720, 84
    font = lambda size: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
    bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
    frames = out / "frames"
    frames.mkdir(exist_ok=True)
    for n, s in enumerate(scenes, 1):
        frame = Image.new("RGB", (W, H), (24, 27, 31))
        shot = Image.open(out / "scenes" / s["file"]).convert("RGB")
        shot.thumbnail((W - 40, H - BAR - 24))
        frame.paste(shot, ((W - shot.width) // 2, BAR + (H - BAR - shot.height) // 2))
        draw = ImageDraw.Draw(frame)
        draw.rectangle([0, 0, W, BAR], fill=(255, 255, 255))
        draw.text((24, 12), f"{n} of {len(scenes)}  ·  {s['who']}", font=bold, fill=(122, 31, 92))
        text, size = s["caption"], 22
        while draw.textlength(text, font=font(size)) > W - 48 and size > 14:
            size -= 1
        draw.text((24, 44), text, font=font(size), fill=(20, 24, 28))
        frame.save(frames / f"{n:02d}.jpg", quality=88)
    cols = 6
    thumbs = [Image.open(frames / f"{n:02d}.jpg").resize((320, 180)) for n in range(1, len(scenes) + 1)]
    sheet = Image.new("RGB", (cols * 320, -(-len(thumbs) // cols) * 180), (24, 27, 31))
    for i, t in enumerate(thumbs):
        sheet.paste(t, ((i % cols) * 320, (i // cols) * 180))
    sheet.save(out / "story-sheet.png")
    if not shutil.which("ffmpeg"):
        return None
    made = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "1/3", "-i", str(frames / "%02d.jpg"), "-vf", "fps=10,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                           "-movflags", "+faststart", str(out / "story.mp4")], capture_output=True, text=True)
    return out / "story.mp4" if made.returncode == 0 else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--port", type=int, default=8395)
    parser.add_argument("--no-film", action="store_true")
    args = parser.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    files, exp = make_company.generate(seed=7, vat=True)
    from playwright.sync_api import sync_playwright
    start = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        db = pathlib.Path(tmp) / "story.db"
        log = open(out / "server.log", "w")
        server = subprocess.Popen([sys.executable, str(ROOT / "apps" / "accountant" / "server.py"), "--port", str(args.port), "--db", str(db), "--email", "outbox", "--requests-per-minute", "100000"], stdout=log, stderr=log)
        try:
            for _ in range(80):
                try:
                    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{args.port}/api/health", timeout=2).read(); break
                except OSError:
                    time.sleep(0.1)
            try:
                with sync_playwright() as pw:
                    seen, scenes = story(pw, f"http://127.0.0.1:{args.port}/app", db, out, files, exp)
            except Exception as error:               # say where the story stopped, in one line a log reader can find
                import traceback
                at = [f for f in traceback.extract_tb(error.__traceback__) if f.name == "story"]
                waiting = [l.strip() for l in str(error).splitlines() if "waiting for" in l or "locator(" in l][:1]
                print(f"story status=fail stopped_at_line={at[-1].lineno if at else '?'} doing={(at[-1].line or '')[:150]!r} error={type(error).__name__} {' '.join(waiting)[:160]}", flush=True)
                return 1
        finally:
            server.terminate(); server.wait(timeout=10); log.close()
    routes, reached, missed = coverage(seen, out)
    (out / "scenes.json").write_text(json.dumps(scenes, indent=1))
    made = None if args.no_film else film(scenes, out)
    crashes = (out / "server.log").read_text().count("Traceback")
    print(f"story routes={routes} reached={reached} not_reached={len(missed)}" + "".join(f"\n  not_reached {m} {p}" for m, p in missed), flush=True)
    print(f"story status={'fail' if ui.bad or crashes else 'pass'} failed={ui.bad} scenes={len(scenes)} server_errors={crashes} film={'none' if not made else made.name} secs={time.time() - start:.0f}", flush=True)
    return 1 if ui.bad or crashes else 0


if __name__ == "__main__":
    sys.exit(main())
