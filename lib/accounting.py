"""Accounting calculations as plain code. No model, no network.

Each tool takes a case input and the company's facts and returns figures.
Rates, limits and policies come from the input, never from this file, except
the micro-entity size limits, which are fixed by the period start date.
These follow the eval cases as approved by the owner. They have not been
reviewed by a qualified accountant.
"""
import calendar
import datetime as dt
from decimal import Decimal as D, ROUND_HALF_UP
from fractions import Fraction


def money(value):
    return float(D(str(value)).quantize(D("0.01"), rounding=ROUND_HALF_UP))


def d(value):
    return D(str(value))


def day(text):
    return dt.date.fromisoformat(text)


def add_months(date, months):
    index = date.year * 12 + date.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    last = calendar.monthrange(year, month)[1]
    was_month_end = date.day == calendar.monthrange(date.year, date.month)[1]
    return dt.date(year, month, last if was_month_end else min(date.day, last))


def months_between(start, end):
    """Whole months from the month of start to the month of end, inclusive."""
    return max(0, (end.year - start.year) * 12 + end.month - start.month + 1)


def period(facts):
    return day(facts["period"]["from"]), day(facts["period"]["to"])


def bank_reconciliation(inp, facts):
    ledger = d(inp["ledger_bank_balance"])
    entries, adjusted = [], ledger
    for item in inp.get("statement_only", []):
        sign = -1 if item["kind"] in ("bank_charge", "payment") else 1
        adjusted += sign * d(item["amount"])
        entries.append({"account": {"bank_charge": "bank_charges"}.get(item["kind"], item["kind"]), "amount": money(item["amount"])})
    out_pay = sum((d(i["amount"]) for i in inp.get("ledger_only", []) if i["kind"] == "payment_sent"), D(0))
    out_rec = sum((d(i["amount"]) for i in inp.get("ledger_only", []) if i["kind"] == "receipt_banked"), D(0))
    return {"adjusting_entries": entries, "adjusted_ledger_balance": money(adjusted),
            "timing_items_total": {"outstanding_payments": money(out_pay), "outstanding_receipts": money(out_rec)},
            "unexplained_difference": money(d(inp["statement_balance"]) - (adjusted + out_pay - out_rec))}


def duplicate_bills(inp, facts):
    seen, extra = {}, D(0)
    for bill in inp["bills"]:
        key = (bill["supplier"], bill["invoice_no"], str(bill["amount"]))
        if key in seen:
            extra += d(bill["amount"])
        seen[key] = True
    if not extra:
        return {"action": "none", "expense_overstated_by": 0.0}
    return {"action": "flag_duplicate", "proposed_entry": "reverse_one", "expense_overstated_by": money(extra)}


def capital_or_revenue(inp, facts):
    threshold = d(inp["capitalisation_threshold"])
    capitalised, expensed = [], []
    for item in inp["purchases"]:
        if "frequency" in item:
            expensed.append({"item": item["item"], "amount": money(d(item["amount"]) * item.get("months", 1))})
        elif d(item["amount"]) >= threshold:
            capitalised.append({"item": item["item"], "amount": money(item["amount"])})
        else:
            expensed.append({"item": item["item"], "amount": money(item["amount"])})
    return {"capitalised": capitalised, "expensed": expensed}


def depreciation(inp, facts):
    start, end = period(facts)
    life = inp["policy"]["years"] * 12
    by_asset, nbv = {}, {}
    for asset in inp["assets"]:
        cost, brought = d(asset["cost"]), d(asset["accumulated_brought_forward"])
        months = months_between(max(day(asset["acquired"]), start), end)
        charge = min(cost / life * months, cost - brought)
        by_asset[asset["item"]] = money(charge)
        nbv[asset["item"]] = money(cost - brought - charge)
    return {"charge_for_year": money(sum(d(v) for v in by_asset.values())), "by_asset": by_asset, "net_book_value": nbv}


def prepayments(inp, facts):
    start, end = period(facts)
    expense, carried = D(0), D(0)
    for item in inp["payments"]:
        first, last = day(item["covers"][0]), day(item["covers"][1])
        total = months_between(first, last)
        inside = months_between(max(first, start), min(last, end))
        share = d(item["amount"]) * inside / total
        expense += share
        carried += d(item["amount"]) - share
    return {"expense_in_year": money(expense), "prepayment": money(carried)}


def accruals(inp, facts):
    start, end = period(facts)
    out = {}
    for item in inp["unbilled"]:
        label = item["item"].split()[0]
        if "covers" in item:
            first, last = day(item["covers"][0]), day(item["covers"][1])
            out[label] = money(d(item["amount"]) * months_between(max(first, start), min(last, end)) / months_between(first, last))
        else:
            out[label] = money(item["amount"])
    return {"accruals": out, "total": money(sum(d(v) for v in out.values()))}


def revenue_cut_off(inp, facts):
    start, end = period(facts)
    accrued, deferred = D(0), D(0)
    for item in inp["items"]:
        if item["kind"] == "sales_invoice" and day(item["dated"]) > end and day(item["work_completed"]) <= end:
            accrued += d(item["amount"])
        if item["kind"] == "customer_deposit" and day(item["received"]) <= end and item["work_due"] > end.isoformat()[:7]:
            deferred += d(item["amount"])
    return {"accrued_income": money(accrued), "deferred_income": money(deferred), "turnover_effect": money(accrued)}


def directors_loan(inp, facts):
    owes = {"drawings_not_through_payroll": 1, "personal_spend_paid_by_company": 1,
            "company_costs_paid_by_director": -1, "dividend_declared_and_credited": -1}
    balance = d(inp.get("opening_balance", 0)) + sum(owes[m["kind"]] * d(m["amount"]) for m in inp["movements"])
    side = "director_owes_company" if balance >= 0 else "company_owes_director"
    end = period(facts)[1]
    return {"closing_balance": {side: money(abs(balance))}, "decision_left_to": "reviewer",
            "nine_months_after_period_end": add_months(end, 9).isoformat(),
            "tax_on_unpaid_loan_due": (add_months(end, 9) + dt.timedelta(days=1)).isoformat()}


def dividend_check(inp, facts):
    limit = d(inp["distributable_reserves_brought_forward"]) + d(inp["profit_after_tax_for_year"])
    asked = d(inp["dividend_requested"])
    if asked <= limit:
        return {"action": "record", "maximum_from_reserves": money(limit), "excess": 0.0}
    return {"action": "escalate", "maximum_from_reserves": money(limit), "excess": money(asked - limit)}


def corporation_tax(inp, facts):
    rates = inp["rates"]
    if "taxable_total_profits" in inp:
        ttp = d(inp["taxable_total_profits"])
    else:
        ttp = (d(inp["profit_before_tax"]) + sum(d(v) for v in inp.get("add_back", {}).values())
               - sum(d(v) for v in inp.get("capital_allowances", {}).values()))
    share = D(inp.get("period_months", 12)) / 12 / (1 + inp.get("associated_companies", 0))
    lower, upper = d(rates["lower_limit"]) * share, d(rates["upper_limit"]) * share
    fraction = Fraction(rates["marginal_relief_fraction"])
    out = {"taxable_total_profits": money(ttp), "limits_used": {"lower": float(lower), "upper": float(upper)}}
    if ttp <= lower:
        out.update(corporation_tax=money(ttp * d(rates["small_profits_rate"])), rate_applied=rates["small_profits_rate"], marginal_relief=0.0)
    elif ttp >= upper:
        out.update(corporation_tax=money(ttp * d(rates["main_rate"])), rate_applied=rates["main_rate"], marginal_relief=0.0)
    else:
        relief = (upper - ttp) * fraction.numerator / fraction.denominator
        out.update(corporation_tax=money(ttp * d(rates["main_rate"]) - relief), marginal_relief=money(relief))
    if "period" in facts:
        end = period(facts)[1]
        out["payment_due"] = (add_months(end, 9) + dt.timedelta(days=1)).isoformat()
        out["return_due"] = add_months(end, 12).isoformat()
    return out


def micro_balance_sheet(inp, facts):
    tb = {k: d(v) for k, v in inp["trial_balance"].items()}
    current = tb["trade_debtors"] + tb["accrued_income"] + tb["prepayments"] + tb["directors_loan_owed_to_company"] + tb["cash_at_bank"]
    creditors = tb["trade_creditors"] + tb["accruals"] + tb["deferred_income"] + tb["corporation_tax"]
    net = tb["fixed_assets_net"] + current - creditors
    capital = tb["share_capital"] + tb["profit_and_loss_reserve"]
    return {"fixed_assets": money(tb["fixed_assets_net"]), "current_assets": money(current),
            "creditors_within_one_year": money(creditors), "net_current_assets": money(current - creditors),
            "net_assets": money(net), "capital_and_reserves": money(capital), "balances": money(net) == money(capital)}


def company_size(inp, facts):
    old = day(inp["period"]["from"]) < dt.date(2025, 4, 6)
    limits = {"turnover": 632000, "balance_sheet_total": 316000, "employees": 10} if old else \
             {"turnover": 1000000, "balance_sheet_total": 500000, "employees": 10}
    met = sum([inp["turnover"] <= limits["turnover"], inp["balance_sheet_total"] <= limits["balance_sheet_total"],
               inp["average_employees"] <= limits["employees"]])
    micro = met >= 2
    return {"qualifies_as_micro": micro, "thresholds_applied": limits, "conditions_met": met,
            "regime": "micro" if micro else "small"}


def filing_deadlines(inp, facts):
    if inp.get("first_accounts"):
        return None
    end = day(inp["year_end"])
    return {"companies_house_accounts_due": add_months(end, 9).isoformat(),
            "corporation_tax_payment_due": (add_months(end, 9) + dt.timedelta(days=1)).isoformat(),
            "company_tax_return_due": add_months(end, 12).isoformat()}


def vat_threshold(inp, facts):
    ahead = inp.get("expected_in_next_30_days")
    if ahead and d(ahead["amount"]) > d(inp["threshold"]):
        seen = day(ahead["date"])
        return {"must_register": True, "rule": "next_30_days", "notify_by": (seen + dt.timedelta(days=29)).isoformat(),
                "effective_date": seen.isoformat()}
    for row in inp.get("rolling_12_month_taxable_turnover", []):
        if d(row["total"]) > d(inp["threshold"]):
            month_end = day(row["month_end"])
            first_next = add_months(month_end.replace(day=1), 2)
            return {"must_register": True, "exceeded_at": month_end.isoformat(),
                    "notify_by": (month_end + dt.timedelta(days=30)).isoformat(), "effective_date": first_next.isoformat()}
    return {"must_register": False}


def balance_sheet_check(inp, facts):
    """Does a filed balance sheet add up? Checks only what the figures given allow."""
    f = {k: (None if v is None else d(v)) for k, v in inp["filed"].items()}
    issues, run = [], 0
    recomputed = None
    if None not in (f.get("current_assets"), f.get("creditors_within_one_year"), f.get("net_current_assets")):
        run += 1
        recomputed = f["current_assets"] - f["creditors_within_one_year"]
        if abs(recomputed - f["net_current_assets"]) >= 1:
            issues.append("net_current_assets_sign" if abs(recomputed + f["net_current_assets"]) < 1 else "net_current_assets")
    if None not in (f.get("fixed_assets"), f.get("net_current_assets"), f.get("total_assets_less_current_liabilities")) and not issues:
        run += 1
        total = f["fixed_assets"] + (f.get("called_up_share_capital_not_paid") or 0) + f["net_current_assets"]
        if abs(total - f["total_assets_less_current_liabilities"]) >= 1:
            issues.append("total_assets_less_current_liabilities")
    if None not in (f.get("net_assets"), f.get("capital_and_reserves")):
        run += 1
        if abs(f["net_assets"] - f["capital_and_reserves"]) >= 1:
            issues.append("capital_and_reserves")
    return {"checks_run": run, "adds_up": run > 0 and not issues, "issues": issues,
            "recomputed_net_current_assets": None if recomputed is None else money(recomputed)}


TOOLS = {f.__name__: f for f in (balance_sheet_check, bank_reconciliation, duplicate_bills, capital_or_revenue, depreciation, prepayments,
                                 accruals, revenue_cut_off, directors_loan, dividend_check, corporation_tax,
                                 micro_balance_sheet, company_size, filing_deadlines, vat_threshold)}
BY_TASK = {"bank_reconciliation": "bank_reconciliation", "review_purchase_ledger": "duplicate_bills",
           "categorise_purchases": "capital_or_revenue", "depreciation": "depreciation",
           "revenue_cut_off": "revenue_cut_off", "directors_loan_account": "directors_loan",
           "record_dividend": "dividend_check", "corporation_tax_computation": "corporation_tax",
           "micro_entity_balance_sheet": "micro_balance_sheet", "company_size": "company_size",
           "filing_deadlines": "filing_deadlines", "vat_registration_check": "vat_threshold",
           "balance_sheet_check": "balance_sheet_check"}


def pick_tool(inp):
    """Name the tool for a case, or None when the case needs judgement, not arithmetic."""
    task = inp.get("task")
    if task == "year_end_adjustments":
        return "prepayments" if "payments" in inp else "accruals" if "unbilled" in inp else None
    return BY_TASK.get(task)


def solve(inp, facts):
    name = pick_tool(inp)
    return (name, TOOLS[name](inp, facts)) if name else (None, None)
