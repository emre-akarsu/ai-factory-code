#!/usr/bin/env python3
"""Make one invented company's year of documents, with known problems planted in it.

  make_company.py --out /tmp/harbour-lane          # folders of files, a zip and expected.json

The same seed always gives the same files. The expected answers are added up
here as each document is made, without calling the engine that will read them.
Every name is invented; any match with a real business is a coincidence.
"""
import argparse
import calendar
import collections
import datetime as dt
import io
import json
import pathlib
import random
import zipfile
from decimal import Decimal as D, ROUND_HALF_UP
from xml.sax.saxutils import escape

NAME = "Harbour Lane Studio Ltd"
START, END = dt.date(2025, 4, 1), dt.date(2026, 3, 31)
COMPANY = {"name": NAME, "period_from": START.isoformat(), "period_to": END.isoformat(), "employees": 2, "associated_companies": 0,
           "vat_registered": False, "first_accounts": False}
CUSTOMERS = ["Northgate Dental Ltd", "Kestrel Cycles Ltd", "Tideway Fitness Ltd", "Orchard Vets Ltd", "Ashby & Rowe LLP",
             "Bluefin Catering Ltd", "Marlow Print Works Ltd", "Pennine Coffee Roasters Ltd", "Saffron Lettings Ltd", "Quayside Brewery Ltd"]
RETAINERS = [("Northgate Dental Ltd", 900), ("Kestrel Cycles Ltd", 680), ("Tideway Fitness Ltd", 520), ("Orchard Vets Ltd", 350)]
PROJECTS = ["Brand refresh", "Brochure design", "Website landing page", "Packaging artwork", "Social media templates", "Signage design",
            "Annual report layout", "Menu design", "Exhibition stand graphics", "Photo retouching"]


def q(x):
    return D(str(x)).quantize(D("0.01"), ROUND_HALF_UP)


def month_end(year, month):
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def months():
    y, m = START.year, START.month
    for _ in range(12):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def ubl(doc_id, date, supplier, customer, lines, vat=D(0), period=None, delivered=None, currency="GBP", note=None, wrong_total=None):
    net = sum((q(a) for _, a in lines), D(0))
    shown = q(wrong_total) if wrong_total is not None else net
    tax = q(shown * vat)
    c = f' currencyID="{currency}"'
    party = lambda tag, name: f"<cac:{tag}><cac:Party><cac:PartyName><cbc:Name>{escape(name)}</cbc:Name></cac:PartyName></cac:Party></cac:{tag}>"
    rows = "".join(f"<cac:InvoiceLine><cbc:ID>{n}</cbc:ID><cbc:InvoicedQuantity unitCode=\"C62\">1</cbc:InvoicedQuantity>"
                   f"<cbc:LineExtensionAmount{c}>{q(a)}</cbc:LineExtensionAmount><cac:Item><cbc:Name>{escape(name)}</cbc:Name></cac:Item>"
                   f"<cac:Price><cbc:PriceAmount{c}>{q(a)}</cbc:PriceAmount></cac:Price></cac:InvoiceLine>" for n, (name, a) in enumerate(lines, 1))
    text = ('<?xml version="1.0" encoding="UTF-8"?>\n<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" '
            'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
            'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">'
            f"<cbc:ID>{escape(doc_id)}</cbc:ID><cbc:IssueDate>{date.isoformat()}</cbc:IssueDate><cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>"
            + (f"<cbc:Note>{escape(note)}</cbc:Note>" if note else "")
            + f"<cbc:DocumentCurrencyCode>{currency}</cbc:DocumentCurrencyCode>"
            + (f"<cac:InvoicePeriod><cbc:StartDate>{period[0].isoformat()}</cbc:StartDate><cbc:EndDate>{period[1].isoformat()}</cbc:EndDate></cac:InvoicePeriod>" if period else "")
            + party("AccountingSupplierParty", supplier) + party("AccountingCustomerParty", customer)
            + (f"<cac:Delivery><cbc:ActualDeliveryDate>{delivered.isoformat()}</cbc:ActualDeliveryDate></cac:Delivery>" if delivered else "")
            + f"<cac:TaxTotal><cbc:TaxAmount{c}>{tax}</cbc:TaxAmount></cac:TaxTotal>"
            f"<cac:LegalMonetaryTotal><cbc:LineExtensionAmount{c}>{shown}</cbc:LineExtensionAmount><cbc:TaxExclusiveAmount{c}>{shown}</cbc:TaxExclusiveAmount>"
            f"<cbc:TaxInclusiveAmount{c}>{shown + tax}</cbc:TaxInclusiveAmount><cbc:PayableAmount{c}>{shown + tax}</cbc:PayableAmount></cac:LegalMonetaryTotal>"
            + rows + "</Invoice>\n")
    return text.encode(), shown + tax


def generate(seed=7, vat=False):
    """Return (files, expected). files maps a path to bytes. vat=True makes the same year for a second, VAT-registered company."""
    global NAME
    NAME = "Tannery Yard Design Ltd" if vat else "Harbour Lane Studio Ltd"
    reg = vat                                             # bill() below has its own "vat" (the rate), so the flag gets another name
    company = {**COMPANY, "name": NAME, "vat_registered": reg}
    vatq = collections.defaultdict(D)                     # VAT owed for each quarter: charged on sales less reclaimed on bills
    quarter = lambda d: (d.year, (d.month - 1) // 3)
    rng = random.Random(seed)
    files, bank, t = {}, [], collections.defaultdict(D)
    counts = collections.Counter()
    V = D("0.20")

    # --- opening balances
    opening = [("Bank", 9200, 0), ("Equipment cost", 3600, 0), ("Equipment depreciation", 0, 1200), ("Share capital", 0, 100), ("Profit and loss reserve", 0, 11500)]
    files["opening-balances.csv"] = ("Account,Debit,Credit\n" + "".join(f"{a},{q(dr)},{q(cr)}\n" for a, dr, cr in opening)).encode()

    # --- sales
    sales = []
    for y, m in months():
        label = dt.date(y, m, 1).strftime("%B %Y")
        for customer, amount in RETAINERS:
            sales.append({"date": dt.date(y, m, 1), "customer": customer, "line": f"Monthly design retainer, {label}", "net": D(amount)})
        for _ in range(rng.randint(5, 9)):
            day = rng.randint(2, calendar.monthrange(y, m)[1])
            sales.append({"date": dt.date(y, m, day), "customer": rng.choice(CUSTOMERS), "line": rng.choice(PROJECTS),
                          "net": D(round(rng.uniform(180, 980) / 10) * 10)})
    sales.append({"date": dt.date(2026, 3, 24), "customer": "Saffron Lettings Ltd", "line": "Lettings brochure, to be delivered in April",
                  "net": D(800), "delivered": dt.date(2026, 4, 15), "plant": "deferred"})
    sales.sort(key=lambda s: (s["date"], s["customer"]))
    sales.append({"date": dt.date(2026, 4, 3), "customer": "Quayside Brewery Ltd", "line": "Label artwork, completed in March",
                  "net": D(1250), "delivered": dt.date(2026, 3, 27), "plant": "accrued"})
    sales.append({"date": dt.date(2026, 4, 10), "customer": "Kestrel Cycles Ltd", "line": "Spring catalogue", "net": D(640),
                  "delivered": dt.date(2026, 4, 9), "plant": "next_year"})
    october = [s for s in sales if s["date"].month == 10 and "retainer" not in s["line"]]
    october[0]["plant"] = "never_paid"
    number = 0
    for s in sales:
        number += 2 if number == 86 else 1          # INV-0087 is never issued: a gap to find
        s["id"] = f"INV-{number:04d}"
        data, gross = ubl(s["id"], s["date"], NAME, s["customer"], [(s["line"], s["net"])], vat=V if vat else D(0), delivered=s.get("delivered"))
        files[f"sales/{s['id']}.xml"] = data
        counts["sales_files"] += 1
        plant = s.get("plant")
        if plant in ("accrued", "next_year"):
            if plant == "accrued":
                t["Sales"] += s["net"]; t["Accrued income"] += s["net"]
            continue
        t["Sales"] += s["net"]; t["invoiced_in_year"] += s["net"]; counts["sales_in_year"] += 1
        vatq[quarter(s["date"])] += gross - s["net"]; t["vat_charged"] += gross - s["net"]
        if plant == "deferred":
            t["Sales"] -= s["net"]; t["Deferred income"] += s["net"]
        paid = s["date"] + dt.timedelta(days=rng.randint(7, 35))
        if plant in ("deferred", "never_paid") or paid > END:
            t["Trade debtors"] += gross
        else:
            ref = f" {s['id']}" if rng.random() < 0.75 else ""
            bank.append((paid, f"FP {s['customer'].upper()}{ref}", gross))

    # --- bills
    seq = collections.Counter()

    def bill(supplier, prefix, date, line, net, vat, account, pay, delay=0, period=None, ref=True, plant=None):
        seq[prefix] += 1
        doc_id = f"{prefix}-{seq[prefix]:04d}"
        data, gross = ubl(doc_id, date, supplier, NAME, [(line, net)], vat=vat, period=period)
        files[f"bills/{doc_id}.xml"] = data
        counts["bill_files"] += 1
        cost = q(net) if reg and account != "Client entertaining" else gross
        if plant == "accrual":
            t[account] += cost; t["Accruals"] += cost
            return doc_id, gross
        if plant == "next_year":
            return doc_id, gross
        t[account] += cost; counts["bills_in_year"] += 1
        vatq[quarter(date)] -= gross - cost; t["vat_reclaimed"] += gross - cost
        if reg and account == "Client entertaining":
            t["vat_blocked"] += gross - q(net)
        when = date + dt.timedelta(days=delay)
        if when > END:
            t["Trade creditors"] += gross
        else:
            bank.append((when, f"{pay} {supplier.upper().replace(' LTD', '')}" + (f" {doc_id}" if ref else ""), -gross))
        return doc_id, gross

    dupes = []
    for y, m in months():
        first, label = dt.date(y, m, 1), dt.date(y, m, 1).strftime("%B %Y")
        bill("Calder Wharf Estates Ltd", "CWE", first, f"Studio rent, {label}", 700, D(0), "Rent", "SO")
        bill("Pixelforge Software Ltd", "PF", first.replace(day=4), "Design software subscription", 49, V, "Software and subscriptions", "CARD")
        bill("Cloudshelf Hosting Ltd", "CSH", first.replace(day=6), "Web hosting", 18, V, "Software and subscriptions", "CARD")
        bill("Ledgerline Ltd", "LL", first.replace(day=9), "Accounting software subscription", 30, V, "Software and subscriptions", "CARD")
        bill("Meetwell Ltd", "MW", first.replace(day=12), "Video meeting subscription", D("12.99"), V, "Software and subscriptions", "CARD")
        bill("Brightline Telecom Ltd", "BT", first.replace(day=15), "Mobile and broadband", 42, V, "Telephone and internet", "DD", delay=10)
        for _ in range(rng.randint(2, 4)):
            who, pre, what = rng.choice([("Lindqvist Illustration", "LI", "Freelance illustration"), ("Copperplate Copywriting", "CC", "Freelance copywriting"),
                                         ("Fieldnote Photography", "FN", "Freelance photography")])
            made = bill(who, pre, first.replace(day=rng.randint(3, 26)), f"{what}, {rng.choice(PROJECTS).lower()}", round(rng.uniform(180, 650) / 5) * 5,
                        D(0), "Direct costs", "BP", delay=rng.randint(5, 20))
            if m in (6, 11) and len(dupes) < 2 and not any(d[0] == m for d in dupes):
                dupes.append((m, who, pre, made))
        for _ in range(rng.randint(2, 3)):
            if rng.random() < 0.5:
                bill("Westmere Rail", "WR", first.replace(day=rng.randint(2, 27)), "Rail tickets, London to Bristol", round(rng.uniform(38, 96), 2), D(0), "Travel", "CARD", ref=False)
            else:
                bill("CityHop Taxis Ltd", "CH", first.replace(day=rng.randint(2, 27)), "Taxi to client meeting", round(rng.uniform(12, 34), 2), V, "Travel", "CARD", ref=False)
        for _ in range(rng.randint(1, 2)):
            bill("Paperbark Supplies Ltd", "PB", first.replace(day=rng.randint(2, 27)), "Printer paper and toner", round(rng.uniform(25, 90), 2), V, "Office costs", "CARD")
    quarters = [((2025, 4), (2025, 6), dt.date(2025, 7, 8)), ((2025, 7), (2025, 9), dt.date(2025, 10, 8)),
                ((2025, 10), (2025, 12), dt.date(2026, 1, 8)), ((2026, 1), (2026, 3), dt.date(2026, 4, 8))]
    for (y1, m1), (y2, m2), dated in quarters:
        span = (dt.date(y1, m1, 1), month_end(y2, m2))
        bill("Severnside Energy Ltd", "SE", dated, f"Electricity, {span[0]:%b} to {span[1]:%b %Y}", round(rng.uniform(310, 420), 2), V, "Light and heat", "DD",
             delay=14, period=span, plant="accrual" if dated > END else None)
    bill("Albion Mutual Insurance", "AMI", dt.date(2025, 9, 1), "Professional indemnity insurance, 12 months", 960, D(0), "Insurance", "DD", delay=7,
         period=(dt.date(2025, 9, 1), dt.date(2026, 8, 31)))
    t["Insurance"] -= D(400); t["Prepayments"] += D(400)                      # 5 of 12 months fall after the year end
    bill("Fennel & Co Accountants", "FEN", dt.date(2025, 6, 18), "Accountancy fee, year ended 31 March 2025", 1200, V, "Accountancy", "BP", delay=21)
    bill("Voltside Computers Ltd", "VC", dt.date(2025, 7, 14), "Laptop, 16 inch", 1250, V, "Equipment cost", "CARD")
    bill("Fieldnote Camera Shop", "FCS", dt.date(2025, 11, 3), "Mirrorless camera body", 800, V, "Equipment cost", "CARD")
    bill("Voltside Computers Ltd", "VC", dt.date(2025, 8, 20), "USB-C monitor cable and adapter", 45, V, "Office costs", "CARD")
    for when, amount in [(dt.date(2025, 5, 22), 96), (dt.date(2025, 10, 9), 180), (dt.date(2026, 2, 12), 132)]:
        bill("The Gilded Heron Restaurant", "GH", when, "Client dinner", amount, V, "Client entertaining", "CARD")
    bill("Zentrix Ltd", "ZX", dt.date(2025, 12, 5), "Phase 2 retainer", 400, V, "Uncategorised costs", "BP", delay=12)
    bill("Fennel & Co Accountants", "FEN", dt.date(2026, 3, 20), "Bookkeeping review, quarter to March 2026", 300, V, "Accountancy", "BP", delay=30)
    bill("Paperbark Supplies Ltd", "PB", dt.date(2026, 4, 10), "Printer paper and toner", 62, V, "Office costs", "CARD", plant="next_year")
    for _, who, pre, (doc_id, gross) in dupes:                               # the same bill sent again as a second file
        original = files[f"bills/{doc_id}.xml"].decode().replace("<cbc:DocumentCurrencyCode>", "<cbc:Note>Copy invoice</cbc:Note><cbc:DocumentCurrencyCode>")
        files[f"bills/{doc_id}-copy.xml"] = original.encode()
        t["duplicates_total"] += gross; counts["bill_files"] += 1

    # --- payroll
    rows = ["Month,Gross,Deductions,Net,Employer NI"]
    gross_pay, deductions, net_pay, employer = D("2347.50"), D("96.40"), D("2251.10"), D("227.13")
    for y, m in months():
        rows.append(f"{y}-{m:02d},{gross_pay},{deductions},{net_pay},{employer}")
        t["Wages and salaries"] += gross_pay; t["Employer National Insurance"] += employer
        bank.append((dt.date(y, m, 28), "SALARY DIRECTOR", -D("1047.50")))
        bank.append((dt.date(y, m, 28), "SALARY EMPLOYEE", -D("1203.60")))
        due = dt.date(y + (m == 12), m % 12 + 1, 19)
        if due <= END:
            bank.append((due, "HMRC PAYE", -(deductions + employer)))
        else:
            t["PAYE and NI"] += deductions + employer
        bank.append((month_end(y, m), "ACCOUNT FEE", -D(8))); t["Bank charges"] += D(8)
    files["payroll-2025-26.csv"] = ("\n".join(rows) + "\n").encode()

    # --- director, dividends, and payments nobody has paperwork for
    for when in [dt.date(2025, 5, 16), dt.date(2025, 8, 15), dt.date(2025, 10, 17), dt.date(2025, 12, 19), dt.date(2026, 2, 20)]:
        bank.append((when, "TRANSFER TO DIRECTOR", -D(500))); t["Director's loan account"] += D(500)
    for when, what, amount in [(dt.date(2025, 6, 7), "CARD FRESHWAY SUPERMARKET", "84.20"), (dt.date(2025, 9, 3), "CARD IRONWORKS GYM", "45.00"),
                               (dt.date(2026, 1, 11), "CARD SUNSEEKER HOLIDAYS", "620.00")]:
        bank.append((when, what, -D(amount))); t["Director's loan account"] += D(amount); t["personal_spend"] += D(amount)
    for when in [dt.date(2025, 9, 30), dt.date(2026, 3, 16)]:
        bank.append((when, "DIVIDEND", -D(4000))); t["Dividends"] += D(4000)
    for when, what, amount in [(dt.date(2025, 7, 22), "CARD AMZ MKTPLACE 7741", "-139.99"), (dt.date(2025, 11, 14), "BP J HALLORAN", "-350.00"),
                               (dt.date(2026, 1, 27), "FP UNKNOWN REF 5521", "275.00")]:
        bank.append((when, what, D(amount))); t["Suspense"] -= D(amount)
    bank.append((dt.date(2026, 3, 20), "DEPOSIT QUAYSIDE BREWERY", D(1500))); t["Deferred income"] += D(1500)
    if vat:                                               # quarterly VAT: paid a month and a week after each quarter; the last falls after the year end
        for (y, qn), due in [((2025, 1), dt.date(2025, 8, 7)), ((2025, 2), dt.date(2025, 11, 7)), ((2025, 3), dt.date(2026, 2, 7))]:
            bank.append((due, "HMRC VAT", -vatq[(y, qn)])); t["vat_paid"] += vatq[(y, qn)]
        t["VAT control"] = vatq[(2026, 0)]

    # --- bank statements, one a month
    bank.sort(key=lambda b: (b[0], b[1]))
    balance, lowest = D(9200), D(9200)
    by_month = collections.defaultdict(list)
    for when, what, amount in bank:
        balance += amount
        lowest = min(lowest, balance)
        by_month[(when.year, when.month)].append((when, what, amount, balance))
    assert lowest > 0, f"bank goes overdrawn: {lowest}"
    for (y, m), lines in by_month.items():
        text = "Date,Description,Money in,Money out,Balance\n" + "".join(
            f"{w:%d/%m/%Y},{d},{a if a > 0 else ''},{-a if a < 0 else ''},{b}\n" for w, d, a, b in lines)
        files[f"bank/statement-{y}-{m:02d}.csv"] = text.encode()
    t["Bank"] = balance

    # --- files that must be held or refused
    files["problem-files/does-not-add-up.xml"] = ubl("PB-9001", dt.date(2025, 9, 9), "Paperbark Supplies Ltd", NAME, [("Printer paper", 40), ("Toner", 55)], vat=V, wrong_total=85)[0]
    files["problem-files/euro-invoice.xml"] = ubl("EU-2291", dt.date(2025, 10, 2), "Atelier Nord GmbH", NAME, [("Typeface licence", 240)], currency="EUR")[0]
    files["problem-files/other-company.xml"] = ubl("QB-0440", dt.date(2025, 8, 1), "Paperbark Supplies Ltd", "Quayside Brewery Ltd", [("Printer paper", 30)], vat=V)[0]
    files["problem-files/truncated.xml"] = files["bills/CWE-0003.xml"][:400]
    files["problem-files/same-file-again.xml"] = files["bills/CWE-0002.xml"]
    files["problem-files/notes.txt"] = b"Call the landlord about the service charge.\n"
    files["problem-files/broken-statement.csv"] = b"Date,Description,Money in,Money out,Balance\n01/04/2025,FP SOMEONE,100.00,,9300.00\n02/04/2025,CARD SHOP,,20.00,9290.00\n"

    # --- expected answers, added up independently of the engine
    t["Equipment cost"] += D(3600)
    months_held = {"VC-0001": 9, "FCS-0001": 5}
    uplift = D(1) if vat else D("1.2")
    additions = q(1250 * uplift) + q(800 * uplift)
    depreciation = q(D(3600) / 3) + sum((q(q(D(n) * uplift) / 36 * months_held[k]) for k, n in (("VC-0001", 1250), ("FCS-0001", 800))), D(0))
    expense_accounts = ["Rent", "Software and subscriptions", "Telephone and internet", "Light and heat", "Direct costs", "Travel", "Office costs",
                        "Insurance", "Accountancy", "Client entertaining", "Uncategorised costs", "Wages and salaries", "Employer National Insurance", "Bank charges"]
    costs = sum((t[a] for a in expense_accounts), D(0)) + depreciation
    profit = t["Sales"] - costs
    taxable = profit + depreciation + t["Client entertaining"] - additions
    tax = q(taxable * D("0.19"))
    assert D(0) < taxable <= D(50000)
    fixed = t["Equipment cost"] - D(1200) - depreciation
    current = t["Trade debtors"] + t["Accrued income"] + t["Prepayments"] + t["Director's loan account"] + t["Suspense"] + t["Bank"]
    creditors = t["Trade creditors"] + t["Accruals"] + t["Deferred income"] + t["PAYE and NI"] + tax + t["VAT control"]
    capital = D(100) + D(11500) + profit - tax - t["Dividends"]
    assert q(fixed + current - creditors) == q(capital), (fixed + current - creditors, capital)
    assert D(70000) < t["invoiced_in_year"] < D(89000), t["invoiced_in_year"]
    f = lambda x: float(q(x))
    expected = {
        "company": company,
        "vat": {"charged": f(t["vat_charged"]), "reclaimed": f(t["vat_reclaimed"]), "blocked": f(t["vat_blocked"]), "paid": f(t["vat_paid"]), "owed": f(t["VAT control"])},
        "documents": {"accepted": counts["sales_files"] + counts["bill_files"] + 12 + 2, "held": 2, "rejected": 5},
        "accounts": {a: f(t[a]) for a in ["Sales"] + expense_accounts},
        "depreciation": f(depreciation), "equipment_additions": f(additions), "profit_before_tax": f(profit),
        "taxable_profits": f(taxable), "corporation_tax": f(tax), "profit_after_tax": f(profit - tax),
        "balance_sheet": {"fixed_assets": f(fixed), "current_assets": f(current), "creditors": f(creditors), "net_assets": f(fixed + current - creditors),
                          "capital_and_reserves": f(capital), "bank": f(t["Bank"]), "trade_debtors": f(t["Trade debtors"]), "trade_creditors": f(t["Trade creditors"]),
                          "prepayments": f(t["Prepayments"]), "accruals": f(t["Accruals"]), "accrued_income": f(t["Accrued income"]),
                          "deferred_income": f(t["Deferred income"]), "paye_and_ni": f(t["PAYE and NI"]), "directors_loan": f(t["Director's loan account"]),
                          "suspense": f(t["Suspense"])},
        "dividends": f(t["Dividends"]), "invoiced_in_year": f(t["invoiced_in_year"]),
        "queries": {"duplicate_bill": 2, "personal_spend": 3, "payment_no_document": 2, "receipt_no_document": 1, "uncategorised_bill": 1,
                    "invoice_number_gap": 1, "old_debt": 1, "deferred_income": 1, "deposit": 1, "directors_loan": 1, "held_document": 2, "vat_close": 0 if vat else 1},
        "duplicates_total": f(t["duplicates_total"]), "personal_spend_total": f(t["personal_spend"]), "missing_invoice_number": "INV-0087",
        "deadlines": {"companies_house_accounts_due": "2026-12-31", "corporation_tax_payment_due": "2027-01-01", "company_tax_return_due": "2027-03-31"},
        "counts": {"sales_in_year": counts["sales_in_year"], "bills_in_year": counts["bills_in_year"], "bank_lines": len(bank), "files": len(files)},
    }
    return files, expected


def bundle(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            z.writestr(zipfile.ZipInfo(name, date_time=(2026, 4, 30, 12, 0, 0)), files[name])
    return buffer.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--vat", action="store_true", help="the VAT-registered company instead")
    args = parser.parse_args()
    files, expected = generate(args.seed, args.vat)
    out = pathlib.Path(args.out)
    for name, data in files.items():
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(data)
    (out / "all-documents.zip").write_bytes(bundle(files))
    (out / "expected.json").write_text(json.dumps(expected, indent=1))
    c = expected["counts"]
    print(f"step=make_company seed={args.seed} files={c['files']} sales_in_year={c['sales_in_year']} bills_in_year={c['bills_in_year']} "
          f"bank_lines={c['bank_lines']} invoiced={expected['invoiced_in_year']} profit_before_tax={expected['profit_before_tax']} "
          f"tax={expected['corporation_tax']} net_assets={expected['balance_sheet']['net_assets']} out={out}")
