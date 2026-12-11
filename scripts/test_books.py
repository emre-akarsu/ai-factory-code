#!/usr/bin/env python3
"""End to end, without a server: make the invented company's documents, read each one, build the pack, compare with the planted answers."""
import collections
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from lib import books  # noqa: E402
from lib.shell import Refused, uploads  # noqa: E402
import make_company  # noqa: E402

RULES = json.loads((ROOT / "catalog" / "bookkeeping_rules.json").read_text())
RATES = json.loads((ROOT / "catalog" / "uk_rates.json").read_text())
UPLOADS = json.loads((ROOT / "products" / "ai-accountant" / "product.json").read_text())["shell"]["uploads"]


def read_all(files, company):
    """What the server does on upload, minus the database."""
    docs, seen = [], set()
    import hashlib
    for name, item in uploads.expand("all-documents.zip", make_company.bundle(files), UPLOADS):
        if isinstance(item, Refused):
            docs.append({"name": name, "kind": "unknown", "status": "rejected", "issues": [item.message], "parsed": None})
            continue
        digest = hashlib.sha256(item).hexdigest()
        if digest in seen:
            docs.append({"name": name, "kind": "unknown", "status": "rejected", "issues": ["This exact file was already uploaded."], "parsed": None})
            continue
        result = books.read_document(name, item, company)
        if result["status"] != "rejected":
            seen.add(digest)
        docs.append({"name": name, **result})
    return docs


def main():
    return run(False) + run(True)


def run(vat):
    bad = 0
    tag = "vat_" if vat else ""

    def check(name, got, want):
        nonlocal bad
        ok = got == want if not isinstance(want, float) else abs(got - want) < 0.005
        bad += not ok
        print(f"books check={tag}{name} status={'pass' if ok else 'fail'}" + ("" if ok else f" got={got} want={want}"))

    t0 = time.time()
    files, exp = make_company.generate(7, vat)
    docs = read_all(files, exp["company"])
    t1 = time.time()
    pack = books.build(exp["company"], docs, RULES, RATES)
    t2 = time.time()
    status = collections.Counter(d["status"] for d in docs)
    for k in ("accepted", "held", "rejected"):
        check(f"documents_{k}", status[k], exp["documents"][k])
    tb = {r["account"]: r["debit"] - r["credit"] for r in pack["trial_balance"]}
    for account, want in exp["accounts"].items():
        check("account_" + account.lower().replace(" ", "_"), round(-tb.get(account, 0.0) if account == "Sales" else tb.get(account, 0.0), 2), want)
    check("depreciation", round(tb.get("Depreciation", 0.0), 2), exp["depreciation"])
    check("profit_before_tax", pack["kpis"]["profit_before_tax"], exp["profit_before_tax"])
    check("taxable_profits", pack["taxable_profits"], exp["taxable_profits"])
    check("corporation_tax", pack["kpis"]["corporation_tax"], exp["corporation_tax"])
    check("profit_after_tax", pack["profit_after_tax"], exp["profit_after_tax"])
    b, e = pack["balance"], exp["balance_sheet"]
    for key in ("fixed_assets", "current_assets", "creditors", "net_assets", "capital_and_reserves"):
        check("balance_" + key, b[key], e[key])
    check("balance_sheet_balances", b["balances"], True)
    for account, key, sign in [("Bank", "bank", 1), ("Trade debtors", "trade_debtors", 1), ("Trade creditors", "trade_creditors", -1), ("Prepayments", "prepayments", 1),
                               ("Accruals", "accruals", -1), ("Accrued income", "accrued_income", 1), ("Deferred income", "deferred_income", -1),
                               ("PAYE and NI", "paye_and_ni", -1), ("Director's loan account", "directors_loan", 1), ("Suspense", "suspense", 1)]:
        check("balance_" + key, round(sign * tb.get(account, 0.0), 2), e[key])
    kinds = collections.Counter(q["kind"] for q in pack["queries"])
    for kind, want in exp["queries"].items():
        check("queries_" + kind, kinds[kind], want)
    extra = sorted(set(kinds) - set(exp["queries"]) - {"suspense"})
    check("no_unplanned_question_kinds", extra, [])
    for key, want in exp["vat"].items():
        check("vat_" + key, pack["vat"]["account"][key], want)
    check("vat_owed_is_a_creditor", round(-tb.get("VAT control", 0.0), 2), exp["vat"]["owed"])
    check("no_blockers", pack["blockers"], 0)
    gap = next((q["detail"] for q in pack["queries"] if q["kind"] == "invoice_number_gap"), "")
    check("missing_invoice_named", exp["missing_invoice_number"] in gap, True)
    check("duplicates_total", next(r["value"] for s in pack["steps"] if s["id"] == "purchases" for r in s["rows"] if r["label"] == "Duplicates left out"), exp["duplicates_total"])
    dates = {t["label"]: t["date"] for t in pack["timeline"]}
    check("accounts_due", dates["Accounts to Companies House"], exp["deadlines"]["companies_house_accounts_due"])
    check("tax_payment_due", dates["Corporation Tax payment"], exp["deadlines"]["corporation_tax_payment_due"])
    check("tax_return_due", dates["Company Tax Return"], exp["deadlines"]["company_tax_return_due"])
    check("ledger_sums_to_zero", round(sum(l["debit"] - l["credit"] for l in pack["ledger"]), 2), 0.0)
    check("rolling_turnover_at_year_end", pack["vat"]["latest"], exp["invoiced_in_year"])
    check("steps", len(pack["steps"]), 14)
    again = books.build(exp["company"], list(reversed(docs)), RULES, RATES)
    check("same_answer_whatever_the_upload_order", [s["fingerprint"] for s in again["steps"]], [s["fingerprint"] for s in pack["steps"]])
    without = books.build(exp["company"], [d for d in docs if "statement-2025-09" not in d["name"]], RULES, RATES)
    check("missing_statement_blocks_the_pack", without["status"], "blocked")
    print(f"books company={'vat_registered' if vat else 'not_registered'} files={len(files)} documents={len(docs)} ledger_lines={len(pack['ledger'])} questions={len(pack['queries'])} read_secs={t1 - t0:.2f} build_secs={t2 - t1:.2f} "
          f"status={'pass' if not bad else 'fail'} failed={bad}")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
