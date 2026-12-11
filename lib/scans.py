"""Read an invoice that arrives as a PDF or a photo, and suggest its fields.

Text comes from the PDF's own text layer (pdftotext) or, failing that, from
OCR (tesseract). Fields are then found by fixed patterns. Patterns miss things
and OCR misreads, so nothing read here goes into the books by itself: the
result is a suggestion a person checks and confirms.

If LLM_BASE_URL and LLM_MODEL are set, a model is asked for the fields the
patterns could not find. Its answers are suggestions too, marked as such.

Needs poppler-utils and tesseract installed. Both run with a time limit on a
copy of the file in a temporary folder. Run them sandboxed before real use.
"""
import datetime as dt
import json
import pathlib
import re
import subprocess
import tempfile
from decimal import Decimal as D, InvalidOperation

from . import model_client

AMOUNT = r"[£$€]?\s*(-?\d[\d,]*\.\d{2})\b"
MONTHS = {m: n for n, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
FIELDS = ["kind", "party", "id", "issue_date", "net", "tax", "gross", "currency"]


class Unavailable(Exception):
    """A tool this needs is not installed."""


def _run(command, timeout):
    try:
        done = subprocess.run(command, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise Unavailable(command[0])
    except subprocess.TimeoutExpired:
        return ""
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


def text_of(kind, data, pages=3):
    """Return (text, how). how is "text" for a PDF's own text, "ocr" when the page had to be read as a picture."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        source = tmp / ("in." + kind)
        source.write_bytes(data)
        images = [source]
        if kind == "pdf":
            text = _run(["pdftotext", "-layout", "-l", str(pages), str(source), "-"], 20)
            if len(text.strip()) >= 40:
                return text, "text"
            _run(["pdftoppm", "-r", "200", "-png", "-l", str(pages), str(source), str(tmp / "page")], 40)
            images = sorted(tmp.glob("page*.png"))
        return "\n".join(_run(["tesseract", str(image), "stdout", "-l", "eng", "--psm", "6"], 40) for image in images[:pages]), "ocr"


def embedded_invoice(data):
    """Some PDF invoices carry their own figures as an XML file inside (Factur-X, ZUGFeRD). Read that, exactly, instead of guessing from the page.
    Returns the same shape as the UBL reader, or None. Needs pypdf; without it, or on any doubt, the answer is None and the page is read instead."""
    try:
        import io
        import pypdf
        import xml.etree.ElementTree as ET
        attached = [blob for name, blobs in pypdf.PdfReader(io.BytesIO(data)).attachments.items() if name.lower().endswith(".xml") for blob in blobs]
    except Exception:
        return None
    for raw in attached:
        if len(raw) > 2_000_000 or re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        if root.tag.split("}")[-1] not in ("CrossIndustryInvoice", "CrossIndustryDocument"):
            continue
        tag = lambda e: e.tag.split("}")[-1]
        find = lambda node, *path: next((x for x in _walk(node, path, tag)), None)
        text = lambda node, *path: (lambda e: e.text.strip() if e is not None and e.text else None)(find(node, *path))
        number = lambda node, *path: (lambda v: float(v) if v not in (None, "") else None)(text(node, *path))
        doc = next((e for e in root if tag(e) in ("ExchangedDocument", "HeaderExchangedDocument")), None)
        deal = next((e for e in root.iter() if tag(e) in ("ApplicableHeaderTradeAgreement", "ApplicableSupplyChainTradeAgreement")), None)
        money = next((e for e in root.iter() if tag(e) in ("SpecifiedTradeSettlementHeaderMonetarySummation", "SpecifiedTradeSettlementMonetarySummation")), None)
        if doc is None or deal is None or money is None:
            continue
        stamp = text(doc, "IssueDateTime", "DateTimeString") or ""
        lines = []
        for item in (e for e in root.iter() if tag(e) == "IncludedSupplyChainTradeLineItem"):
            amount = number(item, "SpecifiedLineTradeSettlement", "SpecifiedTradeSettlementLineMonetarySummation", "LineTotalAmount")
            if amount is None:
                amount = number(item, "SpecifiedSupplyChainTradeSettlement", "SpecifiedTradeSettlementMonetarySummation", "LineTotalAmount")
            lines.append({"name": text(item, "SpecifiedTradeProduct", "Name") or "", "amount": amount or 0.0})
        gross = number(money, "GrandTotalAmount")
        payable = number(money, "DuePayableAmount")
        code = next((e.text for e in root.iter() if tag(e) == "InvoiceCurrencyCode" and e.text), None)
        return {"kind": "CreditNote" if text(doc, "TypeCode") == "381" else "Invoice", "id": text(doc, "ID") or "",
                "issue_date": f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}" if re.fullmatch(r"\d{8}", stamp) else None, "currency": code,
                "supplier": text(deal, "SellerTradeParty", "Name") or "", "customer": text(deal, "BuyerTradeParty", "Name") or "", "period": [None, None], "delivered": None,
                "lines": lines, "document_charges": (number(money, "ChargeTotalAmount") or 0.0) - (number(money, "AllowanceTotalAmount") or 0.0),
                "tax": number(money, "TaxTotalAmount") or 0.0, "line_total": number(money, "LineTotalAmount"), "net": number(money, "TaxBasisTotalAmount"),
                "gross": gross, "payable": payable if payable is not None else gross, "prepaid": number(money, "TotalPrepaidAmount") or 0.0, "rounding": number(money, "RoundingAmount") or 0.0,
                "from_embedded_data": True}
    return None


def _walk(node, path, tag):
    if not path:
        yield node
        return
    for child in node:
        if tag(child) == path[0]:
            yield from _walk(child, path[1:], tag)


def _amounts(label, text):
    out = []
    for m in re.finditer(r"(?im)^.*?\b(?:" + label + r")\b[^\n\d£$€-]*" + AMOUNT, text):
        try:
            out.append(D(m.group(1).replace(",", "")))
        except InvalidOperation:
            pass
    return out


def _date(text):
    m = re.search(r"(?i)\b(?:invoice\s+date|date\s+of\s+issue|issue\s+date|tax\s+point|dated?)\b\s*[:.]?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\.?\s+\d{4})", text)
    if not m:
        return None
    raw = m.group(1)
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            return dt.date.fromisoformat(raw).isoformat()
        parts = re.split(r"[/.\-\s]+", re.sub(r"(?<=\d)(st|nd|rd|th)", "", raw).replace(".", " ").strip())
        day, month, year = int(parts[0]), parts[1], int(parts[2])
        month = int(month) if month.isdigit() else MONTHS[month[:3].lower()]
        return dt.date(year, month, day).isoformat()          # day first, the UK order
    except (ValueError, KeyError, IndexError):
        return None


def _key(text):
    return re.sub(r"(ltd|llp|plc)$", "", re.sub(r"[^a-z0-9]", "", str(text or "").lower().replace("&", "and").replace("limited", "ltd")))


def suggest(text, company_name, how="text"):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    me = _key(company_name)
    out = {"how": how, "kind": None, "party": None, "id": None, "issue_date": _date(text), "net": None, "tax": None, "gross": None, "currency": None, "description": ""}
    m = re.search(r"(?i)\binvoice\s*(?:no\.?|number|num\.?|#|ref(?:erence)?\.?)\s*[:.#]?\s*([A-Z0-9][A-Z0-9/\-]{2,24})", text)
    out["id"] = m.group(1) if m else None
    gross = _amounts(r"total\s+(?:due|payable|to\s+pay)|amount\s+due|balance\s+due|invoice\s+total|grand\s+total|total", text)
    net = _amounts(r"sub\s*-?\s*total|net\s+amount|net\s+total|net|total\s+excl?(?:uding)?\.?\s*vat", text)
    tax = [D(x.group(1).replace(",", "")) for x in re.finditer(r"(?im)^.*?\bvat\b(?!\s*(?:reg|no|number))[^\n]*?" + AMOUNT + r"\s*$", text)
           if not re.search(r"(?i)sub\s*-?\s*total|total\s+excl|net", x.group(0))]
    g, n, t = (max(gross) if gross else None), (max(net) if net else None), (tax[-1] if tax else None)
    if g is not None and n is not None and t is None:
        t = g - n
    if g is not None and t is not None and n is None:
        n = g - t
    if g is None and n is not None and t is not None:
        g = n + t
    if g is not None and n is None and t is None:
        n, t = g, D("0.00")                                # only a total on the page: suggest no VAT, for the person to check
    out["gross"], out["net"], out["tax"] = (str(v) if v is not None else None for v in (g, n, t))
    out["currency"] = "EUR" if re.search(r"€|\bEUR\b", text) else "USD" if re.search(r"\$|\bUSD\b", text) else "GBP" if re.search(r"£|\bGBP\b", text) else None
    to = next((i for i, l in enumerate(lines) if re.match(r"(?i)(invoice\s+to|bill(?:ed)?\s+to|customer|to)\s*:?", l)), None)
    billed = None
    if to is not None:
        same = re.sub(r"(?i)^(invoice\s+to|bill(?:ed)?\s+to|customer|to)\s*:?\s*", "", lines[to]).strip()
        billed = same or (lines[to + 1] if to + 1 < len(lines) else None)
    top = next((l for l in lines[:6] if not re.fullmatch(r"(?i)(tax\s+)?invoice|page\s+\d+.*", l)), None)
    top = re.split(r"\s{3,}", top)[0] if top else None
    if billed and me and me in _key(billed):
        out["kind"], out["party"] = "bill", top
    elif top and me and me in _key(top):
        out["kind"], out["party"] = "sales_invoice", (re.split(r"\s{3,}", billed)[0] if billed else None)
    head = next((i for i, l in enumerate(lines) if re.search(r"(?i)\bdescription\b", l)), None)
    if head is not None and head + 1 < len(lines):
        out["description"] = re.sub(r"\s{2,}.*$", "", re.sub(AMOUNT + r".*$", "", lines[head + 1])).strip()[:80]
    out["missing"] = [f for f in FIELDS if not out[f]]
    out["by_model"] = []
    if out["missing"] and model_client.configured():
        _ask_model(out, text, company_name)
    return out


def _ask_model(out, text, company_name):
    """Fill only what the patterns missed. Any failure leaves the suggestion as it was."""
    system = ("You read the text of one invoice for the company named below and return JSON only, with these keys: kind (bill if the company is the buyer, "
              "sales_invoice if it is the seller), party (the other company's name), id (invoice number), issue_date (YYYY-MM-DD), net, tax, gross "
              "(numbers as strings with two decimals), currency (three letters). Use null for anything not in the text. Do not guess.")
    try:
        answer, _ = model_client.call_model(system, json.dumps({"company": company_name, "invoice_text": text[:6000]}), timeout=60)
        found = json.loads(re.search(r"\{.*\}", answer, re.S).group(0))
    except Exception:
        return
    for field in list(out["missing"]):
        value = found.get(field)
        if value in (None, "") or (field == "kind" and value not in ("bill", "sales_invoice")):
            continue
        if field in ("net", "tax", "gross"):
            try:
                value = str(D(str(value)).quantize(D("0.01")))
            except InvalidOperation:
                continue
        if field == "issue_date":
            try:
                dt.date.fromisoformat(str(value))
            except ValueError:
                continue
        out[field] = str(value)[:120]
        out["missing"].remove(field)
        out["by_model"].append(field)


def confirmed(fields, company):
    """Turn checked fields into the same shape the UBL reader gives. Raises ValueError with a message a person can act on."""
    kind = fields.get("kind")
    if kind not in ("bill", "sales_invoice"):
        raise ValueError("Say whether this is a bill or a sales invoice.")
    party = " ".join(str(fields.get("party") or "").split())
    number = str(fields.get("id") or "").strip()
    if not 1 <= len(party) <= 120 or not 1 <= len(number) <= 40:
        raise ValueError("Give the other company's name and the invoice number.")
    try:
        date = dt.date.fromisoformat(str(fields.get("issue_date")))
        net, tax, gross = (D(str(fields.get(k) or "0").replace(",", "")).quantize(D("0.01")) for k in ("net", "tax", "gross"))
    except (ValueError, InvalidOperation):
        raise ValueError("The date or an amount cannot be read.")
    if min(net, tax, gross) < 0 or gross == 0 or abs(net + tax - gross) > D("0.005"):
        raise ValueError("Net plus VAT must equal the total, and the total cannot be nil.")
    if kind == "sales_invoice" and tax and not company.get("vat_registered"):
        raise ValueError("This sales invoice charges VAT, but the company is recorded as not registered for VAT.")
    description = " ".join(str(fields.get("description") or "").split())[:120] or "From a scanned invoice"
    me = company["name"]
    return ("sales_invoice" if kind == "sales_invoice" else "bill"), {
        "kind": "Invoice", "id": number, "issue_date": date.isoformat(), "currency": "GBP", "supplier": me if kind == "sales_invoice" else party,
        "customer": party if kind == "sales_invoice" else me, "period": [None, None], "delivered": None, "lines": [{"name": description, "amount": float(net)}],
        "document_charges": 0.0, "tax": float(tax), "line_total": float(net), "net": float(net), "gross": float(gross), "payable": float(gross), "prepaid": 0.0, "rounding": 0.0}
