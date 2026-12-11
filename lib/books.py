"""From a company's documents to its year-end pack. Rules and arithmetic only: no model, no network.

read_document() checks one uploaded file and says what it is.
build() posts every accepted document to a double-entry ledger, makes the
year-end adjustments with the tools in lib/accounting.py, and returns the
pack: figures, charts' data, steps to review and questions for a person.

Not reviewed by a qualified accountant. Companies registered for VAT are out of scope.
"""
import collections
import csv
import datetime as dt
import hashlib
import io
import json
import re
from decimal import Decimal as D, InvalidOperation
from xml.etree.ElementTree import ParseError

from . import accounting as acc, scans, ubl

LIMITS = [
    "VAT: the standard scheme only. Returns are not prepared or filed. Flat rate, cash accounting and VAT on deposits are not handled.",
    "Capital allowances: only the Annual Investment Allowance on equipment bought in the year. No pool brought forward.",
    "Losses, reliefs, stock, loans, hire purchase and foreign currency are not handled.",
    "Payroll figures are taken from the summary uploaded. They are not calculated.",
    "The VAT watch counts only the sales invoices uploaded, so early months miss last year's sales.",
    "PDFs and photos are read by patterns and OCR, which miss and misread. Every one waits for a person to check it.",
    "Bookkeeping rules are keywords. Anything they do not recognise is sent to a person as a question.",
    "The rules and figures have not been reviewed by a qualified accountant. Nothing is filed.",
]
MONEY = re.compile(r"[£,\s]")


def norm(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower().replace("&", "and").replace("limited", "ltd"))


def party_key(name):
    return re.sub(r"(ltd|llp|plc)$", "", norm(name))


def dec(text):
    text = MONEY.sub("", str(text or ""))
    return D(text) if text else D(0)


def parse_date(text):
    text = str(text).strip()
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", text):
        return dt.date(int(text[6:]), int(text[3:5]), int(text[:2]))
    return dt.date.fromisoformat(text)


def _result(kind, status, issues=(), parsed=None):
    return {"kind": kind, "status": status, "issues": list(issues), "parsed": parsed}


def _read_csv(data, company):
    try:
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    except UnicodeDecodeError:
        return _result("unknown", "rejected", ["The file is not plain text."])
    rows = [[c.strip() for c in r] for r in rows if any(c.strip() for c in r)]
    if len(rows) < 2:
        return _result("unknown", "rejected", ["The file has no rows."])
    head = [h.lower() for h in rows[0]]
    col = lambda *names: next((head.index(n) for n in names if n in head), None)
    try:
        if col("description") is not None and col("balance") is not None and col("date") is not None:
            c_in, c_out, c_amt = col("money in", "paid in", "credit"), col("money out", "paid out", "debit"), col("amount")
            if c_amt is None and (c_in is None or c_out is None):
                return _result("bank_statement", "rejected", ["A bank statement needs an Amount column, or Money in and Money out."])
            lines = []
            for n, r in enumerate(rows[1:], 2):
                amount = dec(r[c_amt]) if c_amt is not None else dec(r[c_in]) - dec(r[c_out])
                lines.append({"date": parse_date(r[col("date")]).isoformat(), "description": r[col("description")][:140], "amount": str(amount), "balance": str(dec(r[col("balance")])), "row": n})
            for before, line in zip(lines, lines[1:]):
                if line["date"] < before["date"]:
                    return _result("bank_statement", "rejected", [f"Row {line['row']} is dated before the row above it."])
                if abs(D(before["balance"]) + D(line["amount"]) - D(line["balance"])) > D("0.005"):
                    return _result("bank_statement", "rejected", [f"The running balance breaks at row {line['row']}: the lines above do not lead to it."])
            opening = D(lines[0]["balance"]) - D(lines[0]["amount"])
            return _result("bank_statement", "accepted", parsed={"from": lines[0]["date"], "to": lines[-1]["date"], "opening": str(opening),
                                                                   "closing": lines[-1]["balance"], "lines": lines})
        if col("gross") is not None and col("net") is not None and col("month") is not None:
            out = []
            for n, r in enumerate(rows[1:], 2):
                row = {"month": r[col("month")], "gross": str(dec(r[col("gross")])), "deductions": str(dec(r[col("deductions")])),
                       "net": str(dec(r[col("net")])), "employer_ni": str(dec(r[col("employer ni", "employer_ni")]))}
                if not re.fullmatch(r"\d{4}-\d{2}", row["month"]):
                    return _result("payroll", "rejected", [f"Row {n}: give the month as YYYY-MM."])
                if D(row["gross"]) - D(row["deductions"]) != D(row["net"]):
                    return _result("payroll", "rejected", [f"Row {n}: gross less deductions does not give net pay."])
                out.append(row)
            return _result("payroll", "accepted", parsed={"rows": out})
        if col("account") is not None and col("debit") is not None and col("credit") is not None:
            out = [{"account": r[col("account")][:60], "debit": str(dec(r[col("debit")])), "credit": str(dec(r[col("credit")]))} for r in rows[1:]]
            if sum(D(r["debit"]) for r in out) != sum(D(r["credit"]) for r in out):
                return _result("opening_balances", "rejected", ["Total debits do not equal total credits."])
            return _result("opening_balances", "accepted", parsed={"rows": out})
    except (InvalidOperation, ValueError, IndexError, TypeError):
        return _result("unknown", "rejected", ["A date or an amount in the file cannot be read."])
    return _result("unknown", "rejected", ["Not a bank statement, a payroll summary or opening balances. Check the column headings."])


def read_document(name, data, company):
    """Check one file. Returns kind, status (accepted, held or rejected), issues and the parsed content."""
    ext = name.lower().rsplit(".", 1)[-1].replace("jpeg", "jpg")
    if ext == "pdf":
        inside = scans.embedded_invoice(data)
        if inside:
            return _judge_invoice(inside, company)
    if ext in ("pdf", "png", "jpg"):
        try:
            text, how = scans.text_of(ext, data)
        except scans.Unavailable as tool:
            return _result("unknown", "rejected", [f"This server cannot read PDFs or photos: {tool} is not installed."])
        if len(text.strip()) < 20:
            return _result("unknown", "rejected", ["No text could be read from this file."])
        found = scans.suggest(text, company["name"], how)
        note = "Read from a " + ("photo or scan by OCR" if how == "ocr" else "PDF") + ". Check the fields and confirm before it goes into the books."
        if found["missing"]:
            note += " Not found: " + ", ".join(f.replace("_", " ") for f in found["missing"]) + "."
        return _result("scan", "held", [note], {"scan": found})
    if ext != "xml":
        return _read_csv(data, company)
    try:
        doc = ubl.read(data)
    except (ParseError, ValueError):
        return _result("unknown", "rejected", ["The XML is incomplete or cannot be read."])
    if doc["kind"] not in ("Invoice", "CreditNote"):
        return _result("unknown", "rejected", ["Not an invoice or a credit note in the UBL format."])
    return _judge_invoice(doc, company)


def _judge_invoice(doc, company):
    """Structured invoice data, from a UBL file or from inside a PDF: is it readable, is it this company's, does it add up."""
    try:
        dt.date.fromisoformat(doc["issue_date"] or "")
    except ValueError:
        return _result("unknown", "rejected", ["The invoice has no readable issue date."])
    if not doc["id"] or doc["payable"] is None:
        return _result("unknown", "rejected", ["The invoice has no number or no amount payable."])
    me = party_key(company["name"])
    if party_key(doc["supplier"]) == me:
        kind = "sales_invoice"
    elif party_key(doc["customer"]) == me:
        kind = "bill"
    else:
        return _result("unknown", "rejected", [f"Neither the seller ({doc['supplier'] or 'not named'}) nor the buyer ({doc['customer'] or 'not named'}) is {company['name']}."])
    issues = ["The invoice does not add up: " + i + "." for i in ubl.arithmetic(doc)]
    if doc["currency"] != "GBP":
        issues.append(f"The invoice is in {doc['currency'] or 'an unnamed currency'}. Only pounds are handled.")
    if kind == "sales_invoice" and doc["tax"] and not company.get("vat_registered"):
        issues.append("The invoice charges VAT, but the company is recorded as not registered for VAT.")
    return _result(kind, "held" if issues else "accepted", issues, doc)


def _rows(*pairs):
    out = []
    for label, value, *kind in pairs:
        out.append({"label": label, "value": value, "kind": kind[0] if kind else ("money" if isinstance(value, (int, float)) and not isinstance(value, bool) else "text")})
    return out


def build(company, docs, rules, rates):
    start, end = acc.day(company["period_from"]), acc.day(company["period_to"])
    facts = {"period": {"from": start.isoformat(), "to": end.isoformat()}}
    policy = {**rates["defaults"], **{k: company[k] for k in ("capitalisation_threshold", "depreciation_years") if company.get(k)}}
    types = rules["account_types"]
    ledger, queries, m = [], [], acc.money
    counter = collections.Counter()

    def post(date, debit, credit, amount, doc="", memo=""):
        if amount:
            ledger.append((date, debit, amount, doc, memo))
            ledger.append((date, credit, -amount, doc, memo))

    def ask(kind, level, step, title, detail, amount=None, docs=()):
        counter[kind] += 1
        queries.append({"id": f"{kind}-{counter[kind]}", "kind": kind, "level": level, "step": step, "title": title, "detail": detail,
                        "amount": None if amount is None else m(amount), "docs": list(docs)[:6]})

    def bal(account):
        return sum((a for _, name, a, _, _ in ledger if name == account), D(0))

    registered = bool(company.get("vat_registered"))
    good = [d for d in docs if d["status"] == "accepted"]
    of = lambda kind: [d for d in good if d["kind"] == kind]
    for d in docs:
        if d["status"] == "held":
            ask("held_document", "ask", "sales" if d["kind"] == "sales_invoice" else "purchases", "Document held back", " ".join(d["issues"]) + " It is not in the figures.", docs=[d["name"]])

    # ---- opening balances
    opening_docs = of("opening_balances")
    if len(opening_docs) > 1:
        ask("opening_balances", "blocker", "balance_sheet", "More than one opening balances file", "Remove all but one.", docs=[d["name"] for d in opening_docs])
    if not opening_docs:
        ask("opening_balances", "ask", "balance_sheet", "No opening balances", "None were uploaded, so the year starts from nil. Upload last year's closing balances if there were any.")
    for d in opening_docs[:1]:
        for r in d["parsed"]["rows"]:
            ledger.append((start, r["account"], D(r["debit"]) - D(r["credit"]), d["name"], "Opening balance"))
    cost_open, dep_open, reserves_bf = bal("Equipment cost"), -bal("Equipment depreciation"), -bal("Profit and loss reserve")

    # ---- sales invoices
    open_sales, by_month, next_year_sales, numbers = [], collections.defaultdict(D), 0, []
    vat_out, vat_in, vat_blocked, vat_paid = D(0), D(0), D(0), D(0)
    for d in sorted(of("sales_invoice"), key=lambda x: (x["parsed"]["issue_date"], x["parsed"]["id"])):
        p = d["parsed"]
        sign = -1 if p["kind"] == "CreditNote" else 1
        date, gross = acc.day(p["issue_date"]), sign * D(str(p["payable"]))
        net = sign * D(str(p["net"])) if registered and p["net"] is not None else gross
        delivered = acc.day(p["delivered"]) if p["delivered"] else None
        if date < start:
            ask("out_of_period", "ask", "sales", "Sales invoice dated before the year", f"{p['id']} is dated {p['issue_date']}. It is not in the figures.", gross, [d["name"]])
            continue
        if date > end:
            if delivered and delivered <= end:
                post(end, "Accrued income", "Sales", net, d["name"], f"{p['id']}: work done before the year end, invoiced after")
            else:
                next_year_sales += 1
            continue
        match = re.fullmatch(r"(.*?)(\d+)", p["id"])
        if match:
            numbers.append((match.group(1), int(match.group(2)), len(match.group(2))))
        post(date, "Trade debtors", "Sales", net, d["name"], f"{p['id']} {p['customer']}")
        post(date, "Trade debtors", "VAT control", gross - net, d["name"], f"{p['id']} VAT charged")
        vat_out += gross - net
        by_month[date.strftime("%Y-%m")] += net
        if delivered and delivered > end:
            post(end, "Sales", "Deferred income", net, d["name"], f"{p['id']}: invoiced before the work was delivered")
            ask("deferred_income", "ask", "revenue_cut_off", "Invoiced before the work was done", f"{p['id']} is dated {p['issue_date']} but delivery is {p['delivered']}. It has been moved to next year. Confirm.", net, [d["name"]])
        if sign > 0:
            open_sales.append({"id": p["id"], "key": party_key(p["customer"]), "party": p["customer"], "amount": gross, "date": date, "name": d["name"]})
    for prefix in {n[0] for n in numbers}:
        seen = sorted(n[1] for n in numbers if n[0] == prefix)
        width = max(n[2] for n in numbers if n[0] == prefix)
        missing = sorted(set(range(seen[0], seen[-1] + 1)) - set(seen)) if seen else []
        if missing:
            ask("invoice_number_gap", "ask", "sales", "Gap in the sales invoice numbers",
                "Missing: " + ", ".join(f"{prefix}{n:0{width}d}" for n in missing[:8]) + ". Ask whether these were cancelled or not uploaded.")

    # ---- bills
    def categorise(p, gross):
        text = (str(p["supplier"]) + " " + " ".join(l["name"] for l in p["lines"])).lower()
        for rule in rules["bill_rules"]:
            if re.search(rule["match"], text):
                if rule.get("capital"):
                    return (("Equipment cost", True) if gross >= D(str(policy["capitalisation_threshold"])) else (rules["small_equipment_account"], False)) + (False,)
                return rule["account"], False, bool(rule.get("vat_blocked"))
        return None, False, False

    open_bills, assets, seen_bills, next_year_bills, duplicates_total = [], [], {}, 0, D(0)
    for d in sorted(of("bill"), key=lambda x: (x["parsed"]["issue_date"], x["parsed"]["id"], x["name"])):
        p = d["parsed"]
        sign = -1 if p["kind"] == "CreditNote" else 1
        date, gross = acc.day(p["issue_date"]), sign * D(str(p["payable"]))
        key = (party_key(p["supplier"]), p["id"], gross)
        if key in seen_bills:
            duplicates_total += gross
            ask("duplicate_bill", "ask", "purchases", "Possible duplicate bill", f"{p['id']} from {p['supplier']} for the same amount was uploaded twice. Only one is in the figures.", gross, [seen_bills[key], d["name"]])
            continue
        seen_bills[key] = d["name"]
        net = sign * D(str(p["net"])) if registered and p["net"] is not None else gross
        account, capital, blocked = categorise(p, net)
        cost = gross if blocked or not registered else net
        if account is None:
            account = "Uncategorised costs"
            ask("uncategorised_bill", "ask", "purchases", "No rule fits this bill", f"{p['id']} from {p['supplier']}: {p['lines'][0]['name'] if p['lines'] else 'no description'}. It sits in uncategorised costs until someone says what it is.", gross, [d["name"]])
        covers = p["period"] if p["period"][0] and p["period"][1] else ((p["delivered"], p["delivered"]) if p["delivered"] else None)
        if date < start:
            ask("out_of_period", "ask", "purchases", "Bill dated before the year", f"{p['id']} from {p['supplier']} is dated {p['issue_date']}. It is not in the figures.", gross, [d["name"]])
            continue
        if date > end:
            if covers and acc.day(covers[0]) <= end:
                share = D(str(acc.accruals({"unbilled": [{"item": "bill", "amount": str(cost), "covers": list(covers)}]}, facts)["total"]))
                post(end, account, "Accruals", share, d["name"], f"{p['id']} {p['supplier']}: cost of the year, billed after it")
            else:
                next_year_bills += 1
            continue
        post(date, account, "Trade creditors", cost, d["name"], f"{p['id']} {p['supplier']}")
        post(date, "VAT control", "Trade creditors", gross - cost, d["name"], f"{p['id']} VAT to reclaim")
        vat_in += gross - cost
        if registered and blocked:
            vat_blocked += gross - net
        if capital:
            assets.append({"item": f"{p['lines'][0]['name']} ({p['id']})", "cost": str(cost), "accumulated_brought_forward": "0", "acquired": p["issue_date"]})
        elif covers and acc.day(covers[1]) > end:
            carried = D(str(acc.prepayments({"payments": [{"amount": str(cost), "covers": list(covers)}]}, facts)["prepayment"]))
            post(end, "Prepayments", account, carried, d["name"], f"{p['id']} {p['supplier']}: part paid for next year")
        if sign > 0:
            open_bills.append({"id": p["id"], "key": party_key(p["supplier"]), "party": p["supplier"], "amount": gross, "date": date, "name": d["name"]})

    # ---- payroll
    payroll_gross = D(0)
    for d in of("payroll"):
        for r in d["parsed"]["rows"]:
            last = acc.add_months(dt.date(int(r["month"][:4]), int(r["month"][5:]), 1), 1) - dt.timedelta(days=1)
            if start <= last <= end:
                payroll_gross += D(r["gross"])
                post(last, "Wages and salaries", "Net wages control", D(r["net"]), d["name"], f"Payroll {r['month']}")
                post(last, "Wages and salaries", "PAYE and NI", D(r["deductions"]), d["name"], f"Payroll {r['month']}")
                post(last, "Employer National Insurance", "PAYE and NI", D(r["employer_ni"]), d["name"], f"Payroll {r['month']}")

    # ---- bank
    statements = sorted(of("bank_statement"), key=lambda x: x["parsed"]["from"])
    matched = {"receipts": 0, "payments": 0, "by_rule": 0, "unmatched": 0}
    loan_peak, loan_running, bank_lines, personal_total = D(0), D(0), 0, D(0)
    if not statements:
        ask("bank_missing", "blocker", "bank", "No bank statements", "Upload a statement for every month of the year.")
    covered = set()
    for before, after in zip(statements, statements[1:]):
        if D(before["parsed"]["closing"]) != D(after["parsed"]["opening"]):
            ask("bank_gap", "blocker", "bank", "Bank statements do not join up", f"{before['name']} closes at {before['parsed']['closing']} but {after['name']} opens at {after['parsed']['opening']}. A statement is missing or was uploaded twice.", docs=[before["name"], after["name"]])
    if statements and D(statements[0]["parsed"]["opening"]) != bal("Bank"):
        ask("bank_opening", "blocker", "bank", "The first statement does not start at the opening bank balance", f"Opening balances say {m(bal('Bank'))}; the statement starts at {statements[0]['parsed']['opening']}.", docs=[statements[0]["name"]])
    for s in statements:
        for line in s["parsed"]["lines"]:
            date, amount, low = acc.day(line["date"]), D(line["amount"]), line["description"].lower()
            if not start <= date <= end:
                continue
            covered.add(line["date"][:7])
            bank_lines += 1
            pool, target, squashed = (open_sales if amount > 0 else open_bills), abs(amount), norm(line["description"])
            hit = next((o for o in pool if o["amount"] == target and re.search(r"(?<![a-z0-9])" + re.escape(o["id"].lower()) + r"(?![a-z0-9])", low)), None) \
                or next((o for o in pool if o["amount"] == target and o["key"] and o["key"] in squashed), None)
            ref = f"{s['name']} row {line['row']}"
            if hit:
                pool.remove(hit)
                matched["receipts" if amount > 0 else "payments"] += 1
                if amount > 0:
                    post(date, "Bank", "Trade debtors", amount, ref, f"Received for {hit['id']}")
                else:
                    post(date, "Trade creditors", "Bank", target, ref, f"Paid {hit['id']}")
                continue
            rule = next((r for r in rules["bank_rules"] if re.search(r["match"], low)), None)
            account = rule["account"] if rule else "Suspense"
            matched["by_rule" if rule else "unmatched"] += 1
            if amount > 0:
                post(date, "Bank", account, amount, ref, line["description"])
            else:
                post(date, account, "Bank", target, ref, line["description"])
            if account == "VAT control":
                vat_paid += -amount
            if account == "Director's loan account":
                loan_running += -amount
                loan_peak = max(loan_peak, loan_running)
            if rule and rule.get("query") == "personal_spend":
                personal_total += target
                ask("personal_spend", "ask", "directors_loan", "Looks like personal spending", f"{line['description']} on {line['date']}. It has been charged to the director's loan account. Confirm with the director.", target, [ref])
            elif rule and account == "Deferred income":
                ask("deposit", "ask", "revenue_cut_off", "Deposit received", f"{line['description']} on {line['date']} is held as income for next year. Confirm the work was still to be done at the year end." + (" VAT may be due on a deposit when it is received: not worked out here." if registered else ""), target, [ref])
            elif not rule:
                ask("payment_no_document" if amount < 0 else "receipt_no_document", "ask", "bank", "Money out with no document" if amount < 0 else "Money in with no document",
                    f"{line['description']} on {line['date']}. Nothing uploaded explains it, so it sits in suspense. Ask the client.", target, [ref])
    if statements:
        y, mo = start.year, start.month
        wanted = set()
        while (y, mo) <= (end.year, end.month):
            wanted.add(f"{y}-{mo:02d}")
            y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
        gaps = sorted(wanted - covered)
        if gaps:
            ask("bank_gap", "blocker", "bank", "Months with no bank lines", "Nothing for " + ", ".join(gaps) + ". Upload those statements.")
        last = [s for s in statements if s["parsed"]["to"] <= end.isoformat()]
        if last and abs(D(last[-1]["parsed"]["closing"]) - bal("Bank")) > D("0.005"):
            ask("bank_difference", "blocker", "bank", "The books do not agree with the bank", f"The last statement closes at {last[-1]['parsed']['closing']}; the books say {m(bal('Bank'))}.", docs=[last[-1]["name"]])
    for o in open_sales:
        if (end - o["date"]).days > 90:
            ask("old_debt", "ask", "sales", "Invoice unpaid for more than 90 days", f"{o['id']} to {o['party']}, dated {o['date'].isoformat()}. Ask whether it will be paid.", o["amount"], [o["name"]])
    if abs(bal("Net wages control")) > D("0.005"):
        ask("wages_control", "ask", "payroll", "Pay in the bank does not match the payroll summary", f"A difference of {m(abs(bal('Net wages control')))} is left on the wages control account.", abs(bal("Net wages control")))

    # ---- year end: equipment
    if cost_open:
        assets.insert(0, {"item": "Equipment brought forward", "cost": str(cost_open), "accumulated_brought_forward": str(dep_open), "acquired": (start - dt.timedelta(days=1)).isoformat()})
    dep = acc.depreciation({"policy": {"years": policy["depreciation_years"]}, "assets": assets}, facts) if assets else {"charge_for_year": 0.0, "by_asset": {}, "net_book_value": {}}
    dep_charge = D(str(dep["charge_for_year"]))
    post(end, "Depreciation", "Equipment depreciation", dep_charge, "", "Depreciation for the year")
    additions = sum((D(a["cost"]) for a in assets if a["accumulated_brought_forward"] == "0"), D(0))

    # ---- profit and tax
    names = sorted({name for _, name, _, _, _ in ledger})
    kind_of = lambda name: types.get(name, "expense")
    turnover = -sum((bal(n) for n in names if kind_of(n) == "income"), D(0))
    expenses = {n: bal(n) for n in names if kind_of(n) == "expense" and bal(n)}
    profit = turnover - sum(expenses.values(), D(0))
    months_long = acc.months_between(start, end)
    tax_in = {"profit_before_tax": str(profit), "add_back": {"depreciation": str(dep_charge), "client_entertaining": str(bal("Client entertaining"))},
              "capital_allowances": {"annual_investment_allowance": str(additions)}, "rates": rates["corporation_tax"],
              "period_months": months_long, "associated_companies": int(company.get("associated_companies") or 0)}
    tax_out = acc.corporation_tax(tax_in, facts)
    taxable = D(str(tax_out["taxable_total_profits"]))
    tax = D(str(tax_out["corporation_tax"])) if taxable > 0 else D(0)
    if taxable <= 0:
        ask("tax_loss", "ask", "corporation_tax", "No taxable profit", "The year shows a loss for tax. Loss relief is not handled here.")
    if start.isoformat() < rates["corporation_tax"]["valid_for_periods_starting_on_or_after"]:
        ask("tax_rates", "blocker", "corporation_tax", "Year starts before the rates on file", "The Corporation Tax rates held here do not cover this period.")
    post(end, "Corporation tax charge", "Corporation tax liability", tax, "", "Corporation Tax for the year")
    after_tax = profit - tax

    # ---- director and dividends
    loan = bal("Director's loan account")
    loan_dates = acc.directors_loan({"opening_balance": 0, "movements": []}, facts)
    if loan > 0:
        ask("directors_loan", "ask", "directors_loan", "The director owes the company money", f"{m(loan)} at the year end. GOV.UK says tax can be due if it is not repaid within nine months of the year end ({loan_dates['nine_months_after_period_end']}). A reviewer decides what to do.", loan)
    dividends = bal("Dividends")
    div = acc.dividend_check({"distributable_reserves_brought_forward": str(reserves_bf), "profit_after_tax_for_year": str(after_tax), "dividend_requested": str(dividends)}, facts)
    if div["action"] == "escalate":
        ask("dividend_excess", "blocker", "dividends", "Dividends are more than the reserves allow", f"Paid {m(dividends)}; the most the reserves support is {div['maximum_from_reserves']}. Escalate to a qualified accountant.", D(str(div["excess"])))

    # ---- balance sheet
    fixed = bal("Equipment cost") + bal("Equipment depreciation")
    owns, owes = [], []
    for name in sorted({n for _, n, _, _, _ in ledger}):
        value, kind = bal(name), kind_of(name)
        if kind in ("current", "creditor") and abs(value) > D("0.005"):
            (owns if value > 0 else owes).append({"label": {"Bank": "Cash at bank", "Director's loan account": "Owed by the director" if value > 0 else "Owed to the director"}.get(name, name), "value": m(abs(value))})
    current, creditors = sum((D(str(x["value"])) for x in owns), D(0)), sum((D(str(x["value"])) for x in owes), D(0))
    net_assets = fixed + current - creditors
    capital = -bal("Share capital") + reserves_bf + after_tax - dividends
    balances = abs(net_assets - capital) < D("0.005")
    if not balances:
        ask("out_of_balance", "blocker", "balance_sheet", "The balance sheet does not balance", f"Net assets {m(net_assets)}; capital and reserves {m(capital)}.")
    if abs(bal("Suspense")) > D("0.005"):
        ask("suspense", "ask", "balance_sheet", "Suspense is not clear", f"{m(abs(bal('Suspense')))} is still unexplained. Answer the bank questions to clear it.", abs(bal("Suspense")))

    size = acc.company_size({"period": facts["period"], "turnover": float(turnover), "balance_sheet_total": float(fixed + current),
                             "average_employees": int(company.get("employees") or 0)}, facts)
    deadlines = None if company.get("first_accounts") else acc.filing_deadlines({"year_end": end.isoformat()}, facts)

    # ---- VAT watch
    threshold = D(str(rates["vat_registration_threshold"]))
    month_keys = sorted(by_month)
    rolling, running = [], []
    y, mo = start.year, start.month
    while (y, mo) <= (end.year, end.month):
        key = f"{y}-{mo:02d}"
        running.append(by_month.get(key, D(0)))
        month_end = acc.add_months(dt.date(y, mo, 1), 1) - dt.timedelta(days=1)
        rolling.append({"month_end": month_end.isoformat(), "total": m(sum(running[-12:], D(0)))})
        y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
    vat = acc.vat_threshold({"threshold": str(threshold), "rolling_12_month_taxable_turnover": rolling}, facts)
    latest = D(str(rolling[-1]["total"])) if rolling else D(0)
    vat_owed = -bal("VAT control")
    if registered:
        pass
    elif vat["must_register"]:
        ask("vat_registration", "blocker", "vat_watch", "Turnover has passed the VAT threshold", f"Rolling turnover passed {m(threshold)} at {vat['exceeded_at']}. HMRC must be told by {vat['notify_by']}. This product does not handle VAT.")
    elif latest >= threshold * D("0.9"):
        ask("vat_close", "ask", "vat_watch", "Close to the VAT threshold", f"Sales for the last 12 months are {m(latest)}, within 10% of {m(threshold)}. Watch it monthly.", latest)

    # ---- monthly picture
    cost_by_month = collections.defaultdict(D)
    for date, name, amount, _, _ in ledger:
        if kind_of(name) == "expense":
            cost_by_month[date.strftime("%Y-%m")] += amount
    months = [{"month": r["month_end"][:7], "sales": m(by_month.get(r["month_end"][:7], D(0))), "costs": m(cost_by_month.get(r["month_end"][:7], D(0)))} for r in rolling]

    # ---- the pack
    pnl = [{"label": "Turnover", "value": m(turnover), "kind": "total"}] + \
          [{"label": n, "value": m(v), "kind": "cost"} for n, v in sorted(expenses.items(), key=lambda kv: -kv[1])] + \
          [{"label": "Profit before tax", "value": m(profit), "kind": "total"}, {"label": "Corporation Tax", "value": m(tax), "kind": "cost"},
           {"label": "Profit after tax", "value": m(after_tax), "kind": "total"}]
    bridge = [{"label": "Profit before tax", "value": m(profit), "kind": "start"},
              {"label": "Add back depreciation", "value": m(dep_charge), "kind": "add"},
              {"label": "Add back client entertaining", "value": m(bal("Client entertaining")), "kind": "add"},
              {"label": "Less allowance for equipment bought", "value": -m(additions), "kind": "less"},
              {"label": "Taxable profits", "value": m(taxable), "kind": "total"},
              {"label": "Corporation Tax", "value": m(tax), "kind": "tax"}]
    bridge = [b for b in bridge if b["value"] or b["kind"] in ("start", "total", "tax")]
    timeline = [{"label": "Year end", "date": end.isoformat()}]
    if deadlines:
        timeline += [{"label": "Accounts to Companies House", "date": deadlines["companies_house_accounts_due"]},
                     {"label": "Corporation Tax payment", "date": deadlines["corporation_tax_payment_due"]},
                     {"label": "Company Tax Return", "date": deadlines["company_tax_return_due"]}]
    debtors, creditors_trade = bal("Trade debtors"), -bal("Trade creditors")
    rate = tax_out.get("rate_applied")
    steps_in = [
        ("sales", "Books", "Sales invoices", "Every sales invoice of the year, and what is still unpaid.", ("Turnover", m(turnover)),
         _rows(("Invoices in the year", len(numbers), "count"), ("Invoiced in the year", m(sum(by_month.values(), D(0)))), ("Still unpaid at the year end", m(debtors)),
               ("Invoices dated after the year end, left for next year", next_year_sales, "count"))),
        ("purchases", "Books", "Bills", "Every bill, put to a cost heading by rule. Duplicates are left out.", ("Bills still unpaid", m(creditors_trade)),
         _rows(*[(n, m(v)) for n, v in sorted(expenses.items(), key=lambda kv: -kv[1]) if n not in ("Wages and salaries", "Employer National Insurance", "Depreciation", "Bank charges")],
               ("Duplicates left out", m(duplicates_total)), ("Bills dated after the year end, left for next year", next_year_bills, "count"))),
        ("bank", "Books", "Bank", "Every bank line matched to a document or a rule. The books must agree with the statement.", ("Cash at bank", m(bal("Bank"))),
         _rows(("Bank lines in the year", bank_lines, "count"), ("Receipts matched to invoices", matched["receipts"], "count"), ("Payments matched to bills", matched["payments"], "count"),
               ("Lines explained by a rule", matched["by_rule"], "count"), ("Lines nobody can explain yet", matched["unmatched"], "count"), ("Left in suspense", m(abs(bal("Suspense")))))),
        ("payroll", "Books", "Payroll", "Pay and employer costs from the payroll summary, checked against the bank.", ("Wages and salaries", m(bal("Wages and salaries"))),
         _rows(("Gross pay", m(payroll_gross)), ("Employer National Insurance", m(bal("Employer National Insurance"))), ("Owed to HMRC at the year end", m(-bal("PAYE and NI"))),
               ("Left on wages control", m(abs(bal("Net wages control")))))),
        ("fixed_assets", "Year end", "Equipment and depreciation", f"Equipment costing {policy['capitalisation_threshold']} or more is an asset, written off evenly over {policy['depreciation_years']} years.", ("Depreciation for the year", m(dep_charge)),
         _rows(("Bought in the year", m(additions)), *[(f"Charge: {k}", v) for k, v in dep["by_asset"].items()], ("Net book value at the year end", m(fixed)))),
        ("prepayments_accruals", "Year end", "Prepayments and accruals", "Costs moved into the year they belong to.", ("Prepayments", m(bal("Prepayments"))),
         _rows(("Paid in advance for next year", m(bal("Prepayments"))), ("Costs of this year billed after it", m(-bal("Accruals"))))),
        ("revenue_cut_off", "Year end", "Revenue cut-off", "Income put in the year the work was done.", ("Income moved to next year", m(-bal("Deferred income"))),
         _rows(("Work done, invoiced after the year end", m(bal("Accrued income"))), ("Invoiced or paid before the work was done", m(-bal("Deferred income"))))),
        ("directors_loan", "Director", "Director's loan account", "What the director and the company owe each other.", ("Director owes the company" if loan >= 0 else "Company owes the director", m(abs(loan))),
         _rows(("Balance at the year end", m(abs(loan))), ("Highest during the year", m(loan_peak)), ("Personal spending found", m(personal_total)),
               ("Nine months after the year end", loan_dates["nine_months_after_period_end"], "date"))),
        ("dividends", "Director", "Dividends", "Dividends paid, checked against the reserves available.", ("Dividends paid", m(dividends)),
         _rows(("Reserves brought forward", m(reserves_bf)), ("Profit after tax for the year", m(after_tax)), ("Most the reserves support", div["maximum_from_reserves"]),
               ("Dividends paid", m(dividends)), ("Result", "Within reserves" if div["action"] == "record" else "More than reserves: escalate"))),
        ("corporation_tax", "Tax", "Corporation Tax", "From profit in the accounts to tax due.", ("Tax due", m(tax)),
         _rows(*[(b["label"], b["value"]) for b in bridge], ("Rate applied", f"{float(rate) * 100:g}%" if rate else "Main rate less marginal relief"),
               ("Marginal relief", tax_out.get("marginal_relief", 0.0)), ("Payment due", tax_out.get("payment_due", "Not worked out"), "date"))),
        ("vat_watch", "Tax", "VAT account", "VAT charged on sales, VAT reclaimed on bills, and what is owed to HMRC at the year end. Returns are not prepared here.", ("Owed to HMRC" if vat_owed >= 0 else "Owed by HMRC", m(abs(vat_owed))),
         _rows(("VAT charged on sales", m(vat_out)), ("VAT reclaimed on bills", m(vat_in)), ("VAT that cannot be reclaimed (entertaining)", m(vat_blocked)),
               ("Paid to HMRC in the year", m(vat_paid)), ("Balance at the year end", m(abs(vat_owed))))) if registered else
        ("vat_watch", "Tax", "VAT threshold watch", "Sales for the last 12 months against the VAT registration threshold.", ("Sales, last 12 months", m(latest)),
         _rows(("Threshold", m(threshold)), ("Room left", m(threshold - latest)), ("Must register", "Yes" if vat["must_register"] else "No"))),
        ("balance_sheet", "Accounts", "Balance sheet", "What the company owns and owes at the year end. The two sides must agree.", ("Net assets", m(net_assets)),
         _rows(("Fixed assets", m(fixed)), ("Current assets", m(current)), ("Creditors due within one year", m(creditors)), ("Net current assets", m(current - creditors)),
               ("Net assets", m(net_assets)), ("Capital and reserves", m(capital)), ("Balances", "Yes" if balances else "No"))),
        ("company_size", "Accounts", "Company size", "Whether the company may file as a micro-entity: two of three limits.", ("Regime", size["regime"].capitalize(), "text"),
         _rows(("Turnover", m(turnover)), ("Balance sheet total", m(fixed + current)), ("Employees", int(company.get("employees") or 0), "count"), ("Limits met", size["conditions_met"], "count"))),
        ("deadlines", "Deadlines", "Filing deadlines", "The dates for accounts, tax payment and the tax return.", ("Accounts due", deadlines["companies_house_accounts_due"] if deadlines else "Not worked out for first accounts", "date" if deadlines else "text"),
         _rows(*[(t["label"], t["date"], "date") for t in timeline])),
    ]
    by_step = collections.Counter(q["step"] for q in queries)
    steps = []
    for sid, stage, title, what, head, rows in steps_in:
        headline = _rows(head)[0]
        steps.append({"id": sid, "stage": stage, "title": title, "what": what, "headline": headline, "rows": rows, "queries": by_step.get(sid, 0),
                      "fingerprint": hashlib.sha256(json.dumps([headline, rows], sort_keys=True).encode()).hexdigest()[:16]})
    trial = [{"account": n, "type": kind_of(n), "debit": m(max(bal(n), D(0))), "credit": m(max(-bal(n), D(0)))} for n in sorted({x[1] for x in ledger}) if abs(bal(n)) > D("0.005")]
    blockers = sum(q["level"] == "blocker" for q in queries)
    kinds = collections.Counter(d["kind"] for d in good)
    return {
        "company": {"name": company["name"], "period_from": start.isoformat(), "period_to": end.isoformat()},
        "status": "blocked" if blockers else "review", "blockers": blockers,
        "documents": {"accepted": len(good), "held": sum(d["status"] == "held" for d in docs), "rejected": sum(d["status"] == "rejected" for d in docs),
                      "by_kind": {"Sales invoices": kinds["sales_invoice"], "Bills": kinds["bill"], "Bank statements": kinds["bank_statement"],
                                  "Payroll summaries": kinds["payroll"], "Opening balances": kinds["opening_balances"]}},
        "kpis": {"turnover": m(turnover), "profit_before_tax": m(profit), "corporation_tax": m(tax), "net_assets": m(net_assets), "bank": m(bal("Bank"))},
        "months": months, "vat": {"threshold": m(threshold), "rolling": rolling, "must_register": vat["must_register"], "latest": m(latest), "registered": registered,
                                  "account": {"charged": m(vat_out), "reclaimed": m(vat_in), "blocked": m(vat_blocked), "paid": m(vat_paid), "owed": m(vat_owed)}},
        "pnl": pnl, "bridge": bridge, "taxable_profits": m(taxable), "profit_after_tax": m(after_tax), "dividends": m(dividends),
        "balance": {"fixed_assets": m(fixed), "owns": owns, "owes": owes, "current_assets": m(current), "creditors": m(creditors), "net_assets": m(net_assets),
                    "capital_and_reserves": m(capital), "balances": balances,
                    "capital": [{"label": "Share capital", "value": m(-bal("Share capital"))}, {"label": "Reserves brought forward", "value": m(reserves_bf)},
                                {"label": "Profit after tax", "value": m(after_tax)}, {"label": "Less dividends", "value": -m(dividends)}]},
        "timeline": timeline, "steps": steps, "stages": ["Books", "Year end", "Director", "Tax", "Accounts", "Deadlines"],
        "queries": queries, "trial_balance": trial, "limits": LIMITS,
        "ledger": [{"date": d.isoformat(), "account": n, "debit": m(max(a, D(0))), "credit": m(max(-a, D(0))), "document": doc, "memo": memo} for d, n, a, doc, memo in ledger],
    }
