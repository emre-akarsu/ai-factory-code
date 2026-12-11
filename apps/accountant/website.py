"""The public website: plain pages rendered on the server, no script. Home, pricing, help, legal drafts and a contact form."""
import html
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
HELP = json.loads((ROOT / "catalog" / "help.json").read_text())["items"]
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
CSS = """
:root{--bg:#f2f5f4;--surface:#fff;--ink:#15221e;--muted:#55645f;--line:#d6dedb;--accent:#0b6b57;--on-accent:#fff;--accent-soft:#dcefe9;--warn:#8a5200;--warn-soft:#fbeed3}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0f1513;--surface:#18211e;--ink:#e7efec;--muted:#a3b5af;--line:#2c3935;--accent:#58c9ad;--on-accent:#06221b;--accent-soft:#143a31;--warn:#f1ba5e;--warn-soft:#3b2c0f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:400 17px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--accent)}header,footer{background:var(--surface);border-bottom:1px solid var(--line)}footer{border-top:1px solid var(--line);border-bottom:0;margin-top:48px}
.wrap{max-width:960px;margin:0 auto;padding:0 20px}nav{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;padding:8px 0}
nav a{display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px;padding:0 10px;text-decoration:none;color:var(--ink);font-weight:500;border-radius:8px}nav .brand{font-weight:700;margin-right:auto;padding-left:0}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:48px;padding:10px 20px;border-radius:10px;background:var(--accent);color:var(--on-accent);font-weight:600;text-decoration:none;border:0;font:inherit;font-weight:600;cursor:pointer}
.btn.quiet{background:var(--surface);color:var(--ink);border:1px solid var(--line)}
main{padding:32px 0}h1{font-size:34px;line-height:1.15;margin:0 0 12px;text-wrap:balance}h2{font-size:22px;margin:36px 0 10px}h3{font-size:18px;margin:0 0 6px}p{margin:0 0 12px}.lead{font-size:20px;color:var(--muted);max-width:40em}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px;margin:20px 0}.card{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:20px}
.note{background:var(--warn-soft);color:var(--warn);padding:10px 14px;border-radius:10px;font-size:16px}.muted{color:var(--muted)}.price{font-size:28px;font-weight:600;margin:6px 0}
ul{padding-left:22px;margin:0 0 12px}li{margin-bottom:6px}.row{display:flex;flex-wrap:wrap;gap:12px;margin:20px 0}
label{display:block;font-weight:500;margin:14px 0 4px}input,textarea{width:100%;min-height:48px;padding:10px 12px;border:1px solid var(--muted);border-radius:10px;background:var(--surface);color:var(--ink);font:inherit}textarea{min-height:140px}
.hp{display:none}details{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:4px 16px;margin-bottom:8px}summary{min-height:48px;display:flex;align-items:center;font-weight:500;cursor:pointer}
footer .wrap{padding:20px;font-size:15px;color:var(--muted)}footer a{display:inline-flex;align-items:center;min-height:44px;min-width:44px;margin-right:16px}
"""


def page(site, title, body, description):
    e = html.escape
    name = e(site["product_name"])
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | {name}</title>'
            f'<meta name="description" content="{e(description)}"><link rel="icon" href="/icon.svg"><style>{CSS}</style></head><body>'
            f'<header><div class="wrap"><nav aria-label="Site"><a class="brand" href="/">{name}</a><a href="/pricing">Pricing</a><a href="/help">Help</a><a href="/contact">Contact</a>'
            f'<a href="/app#signin">Sign in</a><a class="btn" href="/app#signup">Start a free trial</a></nav></div></header><main><div class="wrap">{body}</div></main>'
            f'<footer><div class="wrap"><a href="/privacy">Privacy</a><a href="/terms">Terms</a><a href="/data-processing">Data processing</a><a href="/help">Help</a>'
            f'<p>{name} prepares draft figures from documents using fixed rules. It gives no advice and files nothing. A qualified person must review every pack.</p></div></footer></body></html>')


def home(site, plans):
    trial = plans["trial"]
    body = f"""<h1>Draft year-end packs from your clients' documents</h1>
<p class="lead">For small accountancy practices. Upload a company's invoices, bills, bank statements and payroll summary. Get a draft profit and loss, Corporation Tax computation, balance sheet and filing dates, with every doubt raised as a question.</p>
<div class="row"><a class="btn" href="/app#signup">Start a free trial</a><a class="btn quiet" href="/help">How it works</a></div>
<p class="muted">Free for {int(trial.get('days', 30))} days with up to {int(trial['clients'])} clients. No card needed.</p>
<h2>How it works</h2>
<div class="grid">
<div class="card"><h3>1. Collect</h3><p>Send your client a checklist. They answer and upload from a phone or a computer, or you upload for them.</p></div>
<div class="card"><h3>2. Check</h3><p>Every file is checked. Duplicates, payments with no paperwork, personal spending and cut-off problems come back as plain questions, and one tap sends a question to the client.</p></div>
<div class="card"><h3>3. Review and approve</h3><p>Fourteen steps from sales to filing dates. You approve or query each one. The client then approves the figures.</p></div>
</div>
<h2>What it is, plainly</h2>
<ul><li>Figures come from fixed rules and arithmetic, so the same documents always give the same answer.</li>
<li>Anything the rules do not recognise is held for a person. PDFs and photos wait for you to check them.</li>
<li>Each practice's data is kept apart. Every action is written to an activity record.</li></ul>
<p class="note">It does not file anything, it is not an accountant, and its rules have not been reviewed by one. VAT is the standard scheme only. See <a href="/help">Help</a> for the full list of what it does not cover.</p>"""
    return page(site, "Draft year-end packs for small practices", body, "Software for small UK accountancy practices: turn a client's documents into a draft year-end pack, with questions for the client and a review step for you.")


def pricing(site, plans):
    e = html.escape
    names = {"trial": "Free trial", "practice": "Practice"}
    cards = []
    for key, plan in plans.items():
        price = (site.get("prices") or {}).get(key)
        shown = f"Free for {int(plan.get('days', 30))} days" if key == "trial" else (f"£{price} a month" if price else "Price to be set")
        cards.append(f'<div class="card"><h3>{e(names.get(key, key.title()))}</h3><p class="price">{e(shown)}</p><ul><li>Up to {int(plan["clients"])} clients</li>'
                     f'<li>Up to {int(plan["documents_per_client"]):,} documents for each client</li><li>Client sign-ins, checklists and approval included</li></ul></div>')
    body = ('<h1>Pricing</h1><p class="lead">Start on the free trial. When it ends you can still read and export everything.</p><div class="grid">' + "".join(cards) + '</div>'
            '<p class="muted">Nothing is charged by this site. The practice owner asks to change plan on the Account screen, and we arrange payment with you directly.</p>'
            '<div class="row"><a class="btn" href="/app#signup">Start a free trial</a><a class="btn quiet" href="/contact">Ask a question</a></div>')
    return page(site, "Pricing", body, "Plans and limits. A free trial, then a practice plan.")


def help_page(site):
    e = html.escape
    block = lambda who, title: f"<h2>{title}</h2>" + "".join(f"<details><summary>{e(i['q'])}</summary><p>{e(i['a'])}</p></details>" for i in HELP if i["for"] in (who, "both"))
    body = '<h1>Help</h1><p class="lead">Short answers. If yours is not here, <a href="/contact">ask us</a>.</p>' + block("practice", "For practices") + block("client", "For clients of a practice")
    return page(site, "Help", body, "How the service works, what it covers and what it does not.")


def legal(site, title, name):
    e = html.escape
    out, in_list = [], False
    for raw in (ROOT / "docs" / "legal" / f"{name}.draft.md").read_text().splitlines():
        line = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", e(raw.strip()))
        if in_list and not raw.startswith("- "):
            out.append("</ul>"); in_list = False
        if raw.startswith("# "):
            out.append(f"<h1>{line[2:]}</h1>")
        elif raw.startswith("- "):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{line[2:]}</li>")
        elif raw.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) == 2 and not set(cells[0]) <= set("-: ") and cells[0] != "Item":
                out.append(f"<p><strong>{cells[0]}.</strong> {cells[1]}</p>")
        elif raw.strip():
            out.append(f"<p>{line}</p>")
    if in_list:
        out.append("</ul>")
    body = '<p class="note">Draft. Not yet reviewed by a solicitor and not in force. Square brackets mark what is still to be filled in.</p>' + "".join(out)
    return page(site, title, body, title + " (draft).")


def contact(site, sent=False, error=None, values=None):
    e, v = html.escape, values or {}
    if sent:
        body = '<h1>Thank you</h1><p class="lead">Your message has reached us. We reply by email.</p><div class="row"><a class="btn quiet" href="/">Back to the home page</a></div>'
    else:
        body = ('<h1>Contact</h1><p class="lead">Questions before you sign up, or help with an account. Signed-in users can also write from the Account screen.</p>'
                + (f'<p class="note" role="alert">{e(error)}</p>' if error else "")
                + '<form method="post" action="/contact"><label for="name">Your name</label><input id="name" name="name" autocomplete="name" maxlength="80" value="' + e(v.get("name", "")) + '">'
                '<label for="email">Email address</label><input id="email" name="email" type="email" autocomplete="email" maxlength="254" value="' + e(v.get("email", "")) + '">'
                '<label for="subject">Subject</label><input id="subject" name="subject" maxlength="120" value="' + e(v.get("subject", "")) + '">'
                '<label for="body">Message</label><textarea id="body" name="body" maxlength="4000">' + e(v.get("body", "")) + '</textarea>'
                '<div class="hp" aria-hidden="true"><label for="website">Leave this empty</label><input id="website" name="website" tabindex="-1" autocomplete="off"></div>'
                '<div class="row"><button class="btn" type="submit">Send message</button></div></form>')
    return page(site, "Contact", body, "Contact us.")
