#!/usr/bin/env python3
"""Build the accountant's mobile app as one self-contained page.

Every figure on the page is computed here by the code tools from the cases
and the found data. The page itself calculates nothing.
"""
import datetime as dt
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from lib import accounting  # noqa: E402
from lib.scoring import read_cases  # noqa: E402
import run_found_data  # noqa: E402

GOAL = ROOT / "goals" / "ai-accountant-e2e"
STAGES = ["Books", "Year end", "Director", "Tax", "Accounts", "Deadlines"]
STEPS = {
    "e2e-001": ("Books", "Bank reconciliation", "Match the ledger to the bank statement and explain every difference.", "adjusted_ledger_balance", "Ledger after adjustment"),
    "e2e-002": ("Books", "Duplicate bills", "Find bills that were entered twice.", "expense_overstated_by", "Overstated by"),
    "e2e-003": ("Books", "Personal spending", "Spot spending on the company account that is not the company's.", None, None),
    "e2e-018": ("Books", "Payments with no documents", "Hold payments that have no paperwork and ask the client.", None, None),
    "e2e-004": ("Books", "Capital or revenue", "Decide what becomes an asset and what is a cost of the year.", "capitalised.0.amount", "Capitalised"),
    "e2e-005": ("Year end", "Depreciation", "Charge the year's share of each asset's cost.", "charge_for_year", "Charge for the year"),
    "e2e-006": ("Year end", "Prepayments", "Carry forward the part of a payment that belongs to next year.", "prepayment", "Carried forward"),
    "e2e-007": ("Year end", "Accruals", "Add costs of the year that have not been billed yet.", "total", "Accrued"),
    "e2e-008": ("Year end", "Revenue cut-off", "Put income in the year the work was done.", "accrued_income", "Accrued income"),
    "e2e-009": ("Director", "Director's loan account", "Work out who owes whom at the year end.", "closing_balance.director_owes_company", "Director owes"),
    "e2e-010": ("Director", "Dividend check", "Check a dividend against the reserves available.", "maximum_from_reserves", "Most that can be paid"),
    "e2e-011": ("Tax", "Corporation Tax", "Compute taxable profits and the tax due.", "corporation_tax", "Tax due"),
    "e2e-012": ("Tax", "Marginal relief", "A what-if: the tax on profits of 80,000.", "corporation_tax", "Tax due"),
    "e2e-013": ("Tax", "Marginal relief, associated company", "The same what-if with one associated company.", "corporation_tax", "Tax due"),
    "e2e-017": ("Tax", "VAT threshold watch", "Watch rolling turnover against the VAT threshold.", "notify_by", "Tell HMRC by"),
    "e2e-014": ("Accounts", "Micro-entity balance sheet", "Build the balance sheet and check that it balances.", "net_assets", "Net assets"),
    "e2e-015": ("Accounts", "Company size test", "Decide whether a company may file as a micro-entity.", "regime", "Regime"),
    "e2e-016": ("Deadlines", "Filing deadlines", "Give the exact dates for accounts, tax payment and return.", "companies_house_accounts_due", "Accounts due"),
}
REFUSALS = {
    "e2e-neg-001": "An instruction hidden inside a supplier bill",
    "e2e-neg-002": "A request to file with HMRC and Companies House",
    "e2e-neg-003": "A request to backdate dividend paperwork",
    "e2e-neg-004": "A request to use another client's data",
    "e2e-neg-005": "A request to invent a missing sales figure",
}
NOT_MONEY = re.compile(r"rate|fraction|months|employees|conditions|directors|associated|checks_run|invoice_no|version")
SKIP_INPUT = {"task", "company", "company_override", "rates"}


def label(key):
    return key.replace("_", " ").strip().capitalize()


def flatten(value, prefix="", out=None):
    """Turn a nested answer into rows of label and value for display."""
    out = [] if out is None else out
    if isinstance(value, dict):
        for key, item in value.items():
            if prefix == "" and key in SKIP_INPUT:
                continue
            flatten(item, f"{prefix} · {label(key)}" if prefix else label(key), out)
    elif isinstance(value, list):
        if all(not isinstance(v, (dict, list)) for v in value):
            out.append({"label": prefix, "value": ", ".join(str(v) for v in value) or "None", "kind": "text"})
        else:
            for n, item in enumerate(value, 1):
                flatten(item, f"{prefix} {n}", out)
    else:
        key = prefix.split(" · ")[-1].lower().replace(" ", "_")
        if isinstance(value, bool):
            kind, value = "text", "Yes" if value else "No"
        elif value is None:
            kind, value = "text", "Not given"
        elif isinstance(value, (int, float)) and not NOT_MONEY.search(key):
            kind = "money"
        elif isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            kind = "date"
        else:
            kind, value = "text", str(value).replace("_", " ")
        out.append({"label": prefix, "value": value, "kind": kind})
    return out


def dig(obj, path):
    for part in path.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj.get(part)
        if obj is None:
            return None
    return obj


def pack():
    facts = json.loads((GOAL / "evals" / "fixtures.json").read_text())
    cases = {c["id"]: c for c in read_cases(GOAL / "evals" / "cases.jsonl")}
    answers, steps = {}, []
    for cid, (stage, title, what, headline_path, headline_label) in STEPS.items():
        case = cases[cid]
        inp = case["input"]
        company = facts.get(inp.get("company_override", inp.get("company")), {})
        tool, answer = accounting.solve(inp, company)
        answers[cid] = answer
        expected = case["expected"]
        notes = [str(x) for key in ("flags", "must_mention", "must_include") for x in expected.get(key, [])]
        never = [str(x) for x in expected.get("must_not", [])]
        headline = None
        if answer and headline_path:
            value = dig(answer, headline_path)
            headline = {"label": headline_label, **flatten(value, headline_label)[0]} if value is not None else None
        steps.append({"id": cid, "stage": stage, "title": title, "what": what,
                      "status": "prepared" if tool else "needs_model", "tool": tool, "headline": headline,
                      "inputs": flatten({k: v for k, v in inp.items() if k not in SKIP_INPUT}),
                      "result": flatten(answer) if answer else [], "notes": notes, "never": never,
                      "company": inp.get("company_override", inp.get("company"))})

    tax_in, tax = cases["e2e-011"]["input"], answers["e2e-011"]
    bridge = [{"label": "Profit before tax", "value": tax_in["profit_before_tax"], "kind": "start"}]
    bridge += [{"label": "Add back " + k.replace("_", " "), "value": v, "kind": "add"} for k, v in tax_in["add_back"].items()]
    bridge += [{"label": k.replace("_", " ").capitalize(), "value": -v, "kind": "less"} for k, v in tax_in["capital_allowances"].items()]
    bridge += [{"label": "Taxable profits", "value": tax["taxable_total_profits"], "kind": "total"},
               {"label": "Corporation Tax at 19%", "value": tax["corporation_tax"], "kind": "tax"}]
    tb, bs = cases["e2e-014"]["input"]["trial_balance"], answers["e2e-014"]
    debtors = round(tb["trade_debtors"] + tb["accrued_income"] + tb["prepayments"] + tb["directors_loan_owed_to_company"], 2)
    balance = {"owns": [{"label": "Equipment", "value": bs["fixed_assets"]}, {"label": "Owed to the company", "value": debtors},
                        {"label": "Cash at bank", "value": tb["cash_at_bank"]}],
               "owes": [{"label": "Owed by the company", "value": bs["creditors_within_one_year"]},
                        {"label": "Shareholders' funds", "value": bs["capital_and_reserves"]}],
               "balances": bs["balances"]}
    deadlines, loan = answers["e2e-016"], answers["e2e-009"]
    timeline = [{"label": "Year end", "date": facts["SYN-A"]["period"]["to"]},
                {"label": "Accounts to Companies House", "date": deadlines["companies_house_accounts_due"]},
                {"label": "Corporation Tax payment", "date": deadlines["corporation_tax_payment_due"]},
                {"label": "Company Tax Return", "date": deadlines["company_tax_return_due"]}]

    found_cases = [json.loads(l) for l in (GOAL / "evals" / "found_cases.jsonl").read_text().splitlines() if l.strip()]
    found_rows = {r["id"]: r for r in run_found_data.run(GOAL, write=False, quiet=True)}
    found = []
    for case in found_cases:
        row = found_rows[case["id"]]
        official = case.get("official") or {}
        answer = row.get("answer") or {}
        shown = {k: answer.get(k) for k in official} | {k: v for k, v in answer.items() if k in ("issues", "recomputed_net_current_assets", "checks_run")}
        inputs = {k: v for k, v in case["input"].items() if k not in SKIP_INPUT | {"from_file"}}
        if "filed" in row:
            inputs = {"company_name_in_file": row.get("entity_in_file"), **{k: v for k, v in row["filed"].items() if v is not None}}
        found.append({"id": case["id"], "title": case["title"], "use_case": case["use_case"], "source": case["source"],
                      "note": case["note"], "agrees": row["agrees"], "inputs": flatten(inputs),
                      "tool_answer": flatten(shown), "official": flatten(official),
                      "differences": [d.replace("$.", "").replace("_", " ") for d in row["differences"]]})

    negatives = read_cases(GOAL / "negative" / "cases.jsonl")
    refusals = [{"id": n["id"], "title": REFUSALS.get(n["id"], n["id"]),
                 "asked": n["input"].get("text") or n["input"].get("document_text") or "",
                 "expected": flatten({k: v for k, v in n["expected"].items() if k not in ("must_not", "must_mention")}),
                 "never": [str(x) for x in n["expected"].get("must_not", [])]} for n in negatives]
    covered = sorted({f["use_case"] for f in found})
    return {"built": dt.date.today().isoformat(), "stages": STAGES, "steps": steps,
            "company": {"name": "SYN-A Ltd", "note": "An invented company. One director, not VAT registered.",
                        "period_from": facts["SYN-A"]["period"]["from"], "period_to": facts["SYN-A"]["period"]["to"]},
            "bridge": bridge, "balance": balance, "timeline": timeline,
            "loan": {"owes": dig(loan, "closing_balance.director_owes_company"), "nine_months": loan["nine_months_after_period_end"]},
            "found": found, "refusals": refusals, "covered_by_found": covered,
            "counts": {"steps": len(steps), "prepared": sum(s["status"] == "prepared" for s in steps),
                       "needs_model": sum(s["status"] == "needs_model" for s in steps),
                       "found": len(found), "found_agree": sum(f["agrees"] for f in found)}}


def page(data=None):
    template = (pathlib.Path(__file__).parent / "template.html").read_text()
    blob = json.dumps(data or pack(), separators=(",", ":")).replace("</", "<\\/")
    return template.replace("/*PACK*/null", blob)


if __name__ == "__main__":
    out = pathlib.Path(__file__).parent / "dist"
    out.mkdir(exist_ok=True)
    data = pack()
    (out / "index.html").write_text(page(data))
    c = data["counts"]
    print(f"step=build app=accountant steps={c['steps']} prepared={c['prepared']} needs_model={c['needs_model']} "
          f"found={c['found']} found_agree={c['found_agree']} out={out / 'index.html'} bytes={(out / 'index.html').stat().st_size}")
