"""Read tagged figures from an inline XBRL accounts file. Standard library only.

A small reader for balance sheet checks, not a full XBRL processor: it ignores
units, dimensions and the taxonomy. It reads the file as text and runs nothing.
"""
import html
import pathlib
import re

FACT = re.compile(r"<ix:(nonFraction|nonNumeric)\b([^>]*)>(.*?)</ix:\1>", re.S | re.I)
ATTR = re.compile(r'([\w:\-]+)\s*=\s*"([^"]*)"')
NET_ASSETS = ("NetAssetsLiabilities", "NetAssetsLiabilitiesIncludingPensionAssetLiability")
EQUITY = ("Equity", "ShareholderFunds")


def number(text, sign="", scale=""):
    text = text.strip().replace(",", "")
    if text in ("", "-", "–", "—"):
        return 0.0
    try:
        value = float(text)
    except ValueError:
        return None
    value *= 10 ** int(scale or 0)
    return -value if sign == "-" else value


def facts(text):
    out = []
    for kind, attrs, body in FACT.findall(text):
        a = dict(ATTR.findall(attrs))
        plain = html.unescape(re.sub(r"<[^>]+>", "", body)).strip()
        out.append({"numeric": kind.lower() == "nonfraction", "name": a.get("name", "").split(":")[-1],
                    "context": a.get("contextRef", ""), "text": plain,
                    "value": number(plain, a.get("sign", ""), a.get("scale", "")) if kind.lower() == "nonfraction" else None})
    return out


def balance_sheet(path):
    """Return the entity, the period end as written, and the tagged balance sheet figures of the current period."""
    rows = facts(pathlib.Path(path).read_text(errors="replace"))
    nums = [r for r in rows if r["numeric"] and r["value"] is not None]

    def first(names, context=None):
        for r in nums:
            if r["name"] in names and (context is None or r["context"] == context):
                return r
        return None

    net = first(NET_ASSETS)
    ctx = net["context"] if net else None

    def in_ctx(*names):
        r = first(names, ctx)
        return r["value"] if r else None

    equity_rows = [r for r in nums if r["name"] in EQUITY]
    equity = in_ctx(*EQUITY)
    if equity is None and equity_rows:
        # equity split into share capital and reserves under dimension contexts: add the current period's parts
        stem = re.sub(r"\D", "", ctx or "")
        parts = [r["value"] for r in equity_rows if stem and stem in re.sub(r"\D", "", r["context"])]
        equity = sum(parts) if parts else None
    creditors = first(("Creditors",))
    name = next((r["text"] for r in rows if r["name"] in ("EntityCurrentLegalOrRegisteredName", "EntityCurrentLegalName")), None)
    end = next((r["text"] for r in rows if r["name"] in ("EndDateForPeriodCoveredByReport", "BalanceSheetDate")), None)
    employees = first(("AverageNumberEmployeesDuringPeriod",))
    turnover = first(("TurnoverRevenue",))
    current = in_ctx("CurrentAssets")
    if current is None:
        current = in_ctx("CashBankOnHand")
    return {"entity": name, "period_end_as_written": (end or "").strip().splitlines()[-1].strip() if end else None,
            "filed": {"fixed_assets": in_ctx("FixedAssets"),
                      "called_up_share_capital_not_paid": in_ctx("CalledUpShareCapitalNotPaidNotExpressedAsCurrentAsset"),
                      "current_assets": current,
                      "creditors_within_one_year": creditors["value"] if creditors else None,
                      "net_current_assets": in_ctx("NetCurrentAssetsLiabilities"),
                      "total_assets_less_current_liabilities": in_ctx("TotalAssetsLessCurrentLiabilities"),
                      "net_assets": net["value"] if net else None,
                      "capital_and_reserves": equity},
            "turnover": turnover["value"] if turnover else None,
            "average_employees": employees["value"] if employees else None}
