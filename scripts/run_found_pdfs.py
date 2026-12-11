#!/usr/bin/env python3
"""Measure the PDF reader on real invoices that come with published answers. The files are fetched by hand and never copied into this repo.

  run_found_pdfs.py --invoice2data <clone>/tests/compare --zugferd <clone>/ZUGFeRDv2/correct

invoice2data (MIT): PDF invoices with the fields its own tests expect, in a .json beside each.
ZUGFeRD corpus (Apache 2.0): PDF invoices that carry their own data as an XML file inside.
The reader was written for English-language UK invoices; most of these are not. The point is an honest number.
"""
import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from decimal import Decimal as D

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lib import scans  # noqa: E402

FIELDS = ["id", "issue_date", "gross", "currency"]


def truth_from_json(path):
    data = json.loads(path.read_text())
    data = data[0] if isinstance(data, list) else data
    date = str(data.get("date") or "")[:10]
    return {"id": str(data.get("invoice_number") or ""), "issue_date": date, "gross": data.get("amount"), "currency": data.get("currency")}


def truth_from_pdf(path, tmp):
    """The answers are in an XML file attached inside the PDF. Read it in memory; an attachment's name is never used as a path."""
    import pypdf
    try:
        attached = [blob for name, blobs in pypdf.PdfReader(str(path)).attachments.items() if name.lower().endswith(".xml") for blob in blobs]
    except Exception:
        return None
    for raw in attached:
        if re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        first = lambda name: next((e.text.strip() for e in root.iter() if e.tag.split("}")[-1] == name and e.text and e.text.strip()), None)
        doc = next((e for e in root.iter() if e.tag.split("}")[-1] in ("ExchangedDocument", "HeaderExchangedDocument")), None)
        number = next((e.text for e in (doc if doc is not None else []) if e.tag.split("}")[-1] == "ID"), None)
        stamp = first("DateTimeString")
        date = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}" if stamp and re.fullmatch(r"\d{8}", stamp) else None
        return {"id": number, "issue_date": date, "gross": first("GrandTotalAmount"), "currency": first("InvoiceCurrencyCode")}
    return None


def same(field, got, want):
    if got is None or want in (None, ""):
        return False
    if field == "gross":
        try:
            return abs(D(str(got)) - D(str(want))) < D("0.005")
        except Exception:
            return False
    return str(got).strip().lower() == str(want).strip().lower()


def measure(label, items):
    right, how_count, n, wrong_not_missing = collections.Counter(), collections.Counter(), 0, collections.Counter()
    t0 = time.time()
    for pdf, truth in items:
        if not truth:
            continue
        try:
            text, how = scans.text_of("pdf", pdf.read_bytes(), pages=2)
        except Exception:
            text, how = "", "failed"
        found = scans.suggest(text, "Nobody In Particular Ltd", how) if text.strip() else {}
        n += 1
        how_count[how] += 1
        for f in FIELDS:
            if truth.get(f) in (None, ""):
                right[f + "_no_truth"] += 1
            elif same(f, found.get(f), truth[f]):
                right[f] += 1
            elif found.get(f):
                wrong_not_missing[f] += 1
    if not n:
        print(f"found_pdfs set={label} files=0"); return
    asked = {f: n - right[f + "_no_truth"] for f in FIELDS}
    print(f"found_pdfs set={label} files={n} read_as={dict(how_count)} " + " ".join(f"{f}_right={right[f]}/{asked[f]}" for f in FIELDS)
          + " " + " ".join(f"{f}_wrong_value={wrong_not_missing[f]}" for f in FIELDS) + f" secs={time.time() - t0:.0f}")


def embedded(folder, limit):
    """How many of these PDFs give up a whole invoice from the data file inside them, and does that data add up."""
    from lib import ubl
    stats = collections.Counter()
    for path in sorted(pathlib.Path(folder).rglob("*.pdf"))[:limit]:
        doc = scans.embedded_invoice(path.read_bytes())
        stats["files"] += 1
        if not doc:
            stats["no_data_inside"] += 1
            continue
        whole = bool(doc["id"] and doc["issue_date"] and doc["gross"] is not None and doc["supplier"] and doc["customer"])
        stats["whole_invoice"] += whole
        stats["adds_up"] += whole and not ubl.arithmetic(doc)
    print("found_pdfs set=zugferd_embedded_data " + " ".join(f"{k}={v}" for k, v in stats.items()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--invoice2data")
    parser.add_argument("--zugferd")
    parser.add_argument("--limit", type=int, default=80)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        if args.invoice2data:
            folder = pathlib.Path(args.invoice2data)
            measure("invoice2data", [(p, truth_from_json(p.with_suffix(".json"))) for p in sorted(folder.glob("*.pdf")) if p.with_suffix(".json").exists()])
        if args.zugferd:
            pdfs = sorted(pathlib.Path(args.zugferd).rglob("*.pdf"))[:args.limit]
            measure("zugferd", [(p, truth_from_pdf(p, tmp)) for p in pdfs])
            embedded(args.zugferd, args.limit)


if __name__ == "__main__":
    main()
