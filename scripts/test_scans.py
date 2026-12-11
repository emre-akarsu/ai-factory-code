#!/usr/bin/env python3
"""PDF and photo invoices: read, suggest, hold, confirm.

Makes invoices in three layouts (reportlab), reads them as text PDFs, as picture-only PDFs and as a worn photo,
and compares the suggested fields with what was printed. The layouts and the patterns have the same author, so this
shows the pipeline works, not that it reads the world's invoices. Real PDFs from the found invoices are read too,
to check the failure is a safe one. Needs reportlab, Pillow, poppler-utils and tesseract.
"""
import base64
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "accountant"))
sys.path.insert(0, str(ROOT / "scripts"))
from lib import scans  # noqa: E402
import server  # noqa: E402

ME = "Harbour Lane Studio Ltd"
bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"scans check={name} status={'pass' if ok else 'fail'} {detail}".rstrip())


def pdf(layout):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    w, h = A4
    y = h - 60

    def line(text, x=50, size=11, bold=False, gap=18):
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(x, y, text)
        y -= gap

    if layout == "A":
        line("Paperbark Supplies Ltd", size=16, bold=True, gap=22); line("12 Mill Lane, Bristol BS1 4XY"); line("VAT reg no GB 123 4567 89", gap=30)
        line("INVOICE", size=14, bold=True, gap=24); line("Invoice number: PB-7001"); line("Invoice date: 14/10/2025", gap=26)
        line("Invoice to:"); line(ME); line("3 Harbour Lane, London E1", gap=30)
        line("Description                                                        Amount", bold=True); line("Printer paper and toner                                           £120.00", gap=30)
        line("Subtotal                                                                  £120.00"); line("VAT @ 20%                                                               £24.00")
        line("Total due                                                                 £144.00", bold=True)
        truth = {"kind": "bill", "party": "Paperbark Supplies Ltd", "id": "PB-7001", "issue_date": "2025-10-14", "net": "120.00", "tax": "24.00", "gross": "144.00", "currency": "GBP"}
    elif layout == "B":
        line("TAX INVOICE", size=14, bold=True, gap=24); line("CityHop Taxis Ltd", size=13, bold=True); line("Unit 4, Station Yard, London SE1", gap=28)
        line(f"Bill to: {ME}"); line("Invoice No. CH-5521"); line("Date: 3 November 2025", gap=28)
        line("Description: Taxi to client meeting", gap=26)
        line("Net amount    31.50"); line("VAT    6.30"); line("Invoice total    £37.80", bold=True)
        truth = {"kind": "bill", "party": "CityHop Taxis Ltd", "id": "CH-5521", "issue_date": "2025-11-03", "net": "31.50", "tax": "6.30", "gross": "37.80", "currency": "GBP"}
    else:
        line(ME, size=16, bold=True, gap=22); line("3 Harbour Lane, London E1", gap=30)
        line("Invoice #: INV-9001"); line("Dated 2026-01-20", gap=26)
        line("To: Kestrel Cycles Ltd", gap=28)
        line("Description                                              Amount", bold=True); line("Spring catalogue design                                £450.00", gap=30)
        line("Total                                                         £450.00", bold=True)
        truth = {"kind": "sales_invoice", "party": "Kestrel Cycles Ltd", "id": "INV-9001", "issue_date": "2026-01-20", "net": "450.00", "tax": "0.00", "gross": "450.00", "currency": "GBP"}
    c.save()
    return buffer.getvalue(), truth


def as_picture(pdf_bytes, tmp, worn=False):
    """The same page as a PNG, and as a PDF that holds only that picture. worn: tilted, blurred, speckled and saved as a poor JPEG."""
    from PIL import Image, ImageFilter
    src = pathlib.Path(tmp) / "p.pdf"
    src.write_bytes(pdf_bytes)
    subprocess.run(["pdftoppm", "-r", "150", "-png", "-singlefile", str(src), str(pathlib.Path(tmp) / "p")], check=True, capture_output=True)
    image = Image.open(pathlib.Path(tmp) / "p.png").convert("RGB")
    if worn:
        import random
        rng = random.Random(3)
        image = image.rotate(1.2, expand=True, fillcolor=(255, 255, 255)).filter(ImageFilter.GaussianBlur(0.8))
        px = image.load()
        for _ in range(6000):
            px[rng.randrange(image.width), rng.randrange(image.height)] = (rng.randrange(120, 200),) * 3
        out = io.BytesIO(); image.save(out, "JPEG", quality=45)
        return out.getvalue()
    png, only = io.BytesIO(), io.BytesIO()
    image.save(png, "PNG"); image.save(only, "PDF")
    return png.getvalue(), only.getvalue()


def fields_right(found, truth):
    return [f for f in truth if str(found.get(f)) == truth[f]]


def main():
    t0 = time.time()
    made = {k: pdf(k) for k in "ABC"}
    with tempfile.TemporaryDirectory() as tmp:
        # -- text PDFs in three layouts
        for k, (data, truth) in made.items():
            text, how = scans.text_of("pdf", data)
            found = scans.suggest(text, ME, how)
            right = fields_right(found, truth)
            check(f"text_pdf_layout_{k}", how == "text" and len(right) == len(truth), f"fields_right={len(right)}/{len(truth)}" + ("" if len(right) == len(truth) else f" wrong={sorted(set(truth) - set(right))} got={ {f: found.get(f) for f in set(truth) - set(right)} }"))
        # -- the same page as a picture: OCR
        png, picture_pdf = as_picture(made["A"][0], tmp)
        for label, kind, data in (("png", "png", png), ("picture_only_pdf", "pdf", picture_pdf)):
            text, how = scans.text_of(kind, data)
            found = scans.suggest(text, ME, how)
            right = fields_right(found, made["A"][1])
            check(f"ocr_{label}", how == "ocr" and len(right) == 8, f"fields_right={len(right)}/8" + ("" if len(right) == 8 else f" wrong={sorted(set(made['A'][1]) - set(right))}"))
        worn = as_picture(made["A"][0], tmp, worn=True)
        text, how = scans.text_of("jpg", worn)
        found = scans.suggest(text, ME, how)
        right = fields_right(found, made["A"][1])
        check("worn_photo_is_read_or_flagged", len(right) + len(found["missing"]) >= 6, f"fields_right={len(right)}/8 flagged_missing={len(found['missing'])}")

        # -- real PDFs published inside the found invoices: none is ours, so none may be suggested as ours
        real = []
        for path in sorted((ROOT / "data" / "found").rglob("*.xml")):
            for m in re.finditer(rb'mimeCode="application/pdf"[^>]*>([^<]+)<', path.read_bytes()):
                blob = base64.b64decode(m.group(1))
                if len(blob) > 1000:
                    real.append((path.name, blob))
        real = sorted(real, key=lambda r: len(r[1]))[:3]
        safe, stats = True, []
        for name, blob in real:
            t1 = time.time()
            text, how = scans.text_of("pdf", blob, pages=1)
            found = scans.suggest(text, ME, how) if text.strip() else {"kind": None, "missing": scans.FIELDS}
            safe = safe and found["kind"] is None and "kind" in found["missing"]
            stats.append(f"{how}:{len(text.strip())}chars:{8 - len(found['missing'])}of8:{time.time() - t1:.1f}s")
        check("real_found_pdfs_fail_safe", len(real) == 3 and safe, "read=" + ",".join(stats))

        # -- through the product: upload, held, confirm, in the books
        app = server.make_app(pathlib.Path(tmp) / "scan.db")
        jar = {}

        def call(who, method, path, body=None, raw=None, name=None):
            headers = {"Content-Type": "application/octet-stream" if raw is not None else "application/json", **jar.get(who, {})}
            if name:
                headers["X-Filename"] = name
            status, out, data = app.handle(method, path, headers, raw if raw is not None else json.dumps(body or {}).encode(), "1.1.1.1")
            parsed = json.loads(data) if out["Content-Type"] == "application/json" else data
            if "Set-Cookie" in out and isinstance(parsed, dict) and parsed.get("csrf"):
                jar[who] = {"Cookie": out["Set-Cookie"].split(";")[0], "X-CSRF": parsed["csrf"]}
            return status, parsed

        call("a", "POST", "/api/signup", {"email": "scan@example.com", "password": "scan long passphrase", "name": "Sky Scanner", "practice": "Scan & Co"})
        call("b", "POST", "/api/signup", {"email": "other@example.com", "password": "other long passphrase", "name": "Other", "practice": "Other"})
        cid = call("a", "POST", "/api/companies", {"name": ME, "period_from": "2025-04-01", "period_to": "2026-03-31", "employees": 1})[1]["id"]
        status, out = call("a", "POST", f"/api/companies/{cid}/documents", raw=made["A"][0], name="paperbark-october.pdf")
        check("pdf_upload_is_held_not_posted", status == 201 and out["counts"] == {"accepted": 0, "held": 1, "rejected": 0} and "Check the fields" in out["results"][0]["issues"][0])
        doc = call("a", "GET", f"/api/companies/{cid}/documents")[1]["documents"][0]
        check("suggested_fields_offered_for_checking", doc["kind"] == "Scanned invoice" and doc["scan"]["id"] == "PB-7001" and doc["scan"]["gross"] == "144.00" and doc["scan"]["missing"] == [])
        pack = call("a", "GET", f"/api/companies/{cid}/pack")[1]
        check("held_scan_is_not_in_the_figures", not any(r["account"] == "Office costs" for r in pack["trial_balance"]) and any(q["kind"] == "held_document" for q in pack["queries"]))
        fields = {**doc["scan"], "description": "Printer paper and toner"}
        check("confirm_refuses_sums_that_do_not_add_up", call("a", "POST", f"/api/documents/{doc['id']}/confirm", {**fields, "gross": "150.00"})[0] == 400)
        check("another_practice_cannot_confirm", call("b", "POST", f"/api/documents/{doc['id']}/confirm", fields)[0] == 404)
        status, out = call("a", "POST", f"/api/documents/{doc['id']}/confirm", fields)
        pack = call("a", "GET", f"/api/companies/{cid}/pack")[1]
        office = next((r["debit"] for r in pack["trial_balance"] if r["account"] == "Office costs"), None)
        check("confirmed_scan_goes_into_the_books", status == 200 and office == 144.0 and not any(q["kind"] == "held_document" for q in pack["queries"]), f"office_costs={office}")
        check("cannot_confirm_twice", call("a", "POST", f"/api/documents/{doc['id']}/confirm", fields)[0] == 409)
        trail = [e["action"] for e in call("a", "GET", "/api/audit")[1]["events"]]
        check("confirmation_is_in_the_activity_record", "scanned_invoice_confirmed" in trail)
        status, out = call("a", "POST", f"/api/companies/{cid}/documents", raw=png, name="photo.png")
        check("photo_upload_is_held", status == 201 and out["counts"]["held"] == 1)
        status, out = call("a", "POST", f"/api/companies/{cid}/documents", raw=b"%PDF-1.4 nothing useful here", name="empty.pdf")
        check("unreadable_pdf_rejected", out["counts"]["rejected"] == 1)
        status, out = call("a", "POST", f"/api/companies/{cid}/documents", raw=made["B"][0], name="taxi.png")
        check("pdf_named_as_png_rejected", out["counts"]["rejected"] == 1)
        # -- a PDF that carries its own figures inside (Factur-X): read exactly, and trusted like any structured invoice
        def with_data(xml):
            import pypdf
            writer = pypdf.PdfWriter(clone_from=io.BytesIO(made["B"][0]))
            writer.add_attachment("factur-x.xml", xml)
            out = io.BytesIO(); writer.write(out)
            return out.getvalue()

        cii = ('<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100" xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100" '
               'xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"><rsm:ExchangedDocument><ram:ID>FX-3001</ram:ID><ram:TypeCode>380</ram:TypeCode><ram:IssueDateTime>'
               '<udt:DateTimeString format="102">20251201</udt:DateTimeString></ram:IssueDateTime></rsm:ExchangedDocument><rsm:SupplyChainTradeTransaction><ram:IncludedSupplyChainTradeLineItem>'
               '<ram:SpecifiedTradeProduct><ram:Name>Web hosting</ram:Name></ram:SpecifiedTradeProduct><ram:SpecifiedLineTradeSettlement><ram:SpecifiedTradeSettlementLineMonetarySummation>'
               '<ram:LineTotalAmount>50.00</ram:LineTotalAmount></ram:SpecifiedTradeSettlementLineMonetarySummation></ram:SpecifiedLineTradeSettlement></ram:IncludedSupplyChainTradeLineItem>'
               '<ram:ApplicableHeaderTradeAgreement><ram:SellerTradeParty><ram:Name>Cloudshelf Hosting Ltd</ram:Name></ram:SellerTradeParty><ram:BuyerTradeParty><ram:Name>' + ME + '</ram:Name></ram:BuyerTradeParty>'
               '</ram:ApplicableHeaderTradeAgreement><ram:ApplicableHeaderTradeSettlement><ram:InvoiceCurrencyCode>GBP</ram:InvoiceCurrencyCode><ram:SpecifiedTradeSettlementHeaderMonetarySummation>'
               '<ram:LineTotalAmount>50.00</ram:LineTotalAmount><ram:TaxBasisTotalAmount>50.00</ram:TaxBasisTotalAmount><ram:TaxTotalAmount currencyID="GBP">10.00</ram:TaxTotalAmount>'
               '<ram:GrandTotalAmount>60.00</ram:GrandTotalAmount><ram:DuePayableAmount>60.00</ram:DuePayableAmount></ram:SpecifiedTradeSettlementHeaderMonetarySummation></ram:ApplicableHeaderTradeSettlement>'
               '</rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>')
        inside = scans.embedded_invoice(with_data(cii.encode()))
        check("embedded_data_read_exactly", bool(inside) and (inside["id"], inside["issue_date"], inside["supplier"], inside["net"], inside["tax"], inside["gross"]) == ("FX-3001", "2025-12-01", "Cloudshelf Hosting Ltd", 50.0, 10.0, 60.0))
        status, out = call("a", "POST", f"/api/companies/{cid}/documents", raw=with_data(cii.encode()), name="hosting-december.pdf")
        pack = call("a", "GET", f"/api/companies/{cid}/pack")[1]
        software = next((r["debit"] for r in pack["trial_balance"] if r["account"] == "Software and subscriptions"), None)
        check("pdf_with_data_goes_straight_into_the_books", out["counts"] == {"accepted": 1, "held": 0, "rejected": 0} and out["results"][0]["kind"] == "Bill" and software == 60.0, f"counts={out['counts']} software={software}")
        status, out = call("a", "POST", f"/api/companies/{cid}/documents", raw=with_data(cii.replace("60.00</ram:GrandTotalAmount>", "99.00</ram:GrandTotalAmount>").replace("FX-3001", "FX-3002").encode()), name="does-not-add-up.pdf")
        check("embedded_data_that_does_not_add_up_is_held", out["counts"]["held"] == 1 and "does not add up" in out["results"][0]["issues"][0])
        hostile = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>' + cii.replace("FX-3001", "FX-3003").encode()
        check("unsafe_embedded_data_ignored", scans.embedded_invoice(with_data(hostile)) is None)
        status, out = call("a", "POST", f"/api/companies/{cid}/documents", raw=with_data(hostile), name="unsafe-inside.pdf")
        check("pdf_with_unsafe_data_falls_back_to_the_page_and_is_held", out["counts"]["held"] == 1 and out["counts"]["accepted"] == 0)
        path = os.environ["PATH"]
        os.environ["PATH"] = tmp
        try:
            status, out = call("a", "POST", f"/api/companies/{cid}/documents", raw=made["C"][0], name="sales.pdf")
        finally:
            os.environ["PATH"] = path
        check("missing_reader_tools_explained", out["counts"]["rejected"] == 1 and "not installed" in out["results"][0]["issues"][0])

    # -- optional model help, against a stand-in server: fills only what the patterns missed, and never posts anything
    answers = {"mode": "good"}

    class Stub(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            content = {"good": json.dumps({"kind": "bill", "party": "Stub Supplies Ltd", "id": "ST-1", "issue_date": "2025-12-01", "net": "10", "tax": "2.00", "gross": "12.00", "currency": "GBP"}),
                       "garbage": "I could not find an invoice, sorry!", "hostile": json.dumps({"kind": "delete everything", "issue_date": "soon", "net": "lots", "id": None})}[answers["mode"]]
            body = json.dumps({"choices": [{"message": {"content": content}}], "usage": {}}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    stub = HTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    vague = "Thanks for your business!\nPlease pay twelve pounds within thirty days.\nRegards, the team"
    plain = scans.suggest(vague, ME)
    os.environ.update({"LLM_BASE_URL": f"http://127.0.0.1:{stub.server_address[1]}", "LLM_MODEL": "stand-in", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})
    try:
        helped = scans.suggest(vague, ME)
        check("model_fills_only_missing_fields", len(plain["missing"]) == 8 and helped["missing"] == [] and sorted(helped["by_model"]) == sorted(scans.FIELDS) and helped["net"] == "10.00")
        text, how = scans.text_of("pdf", made["A"][0])
        check("model_not_used_when_patterns_found_everything", scans.suggest(text, ME, how)["by_model"] == [])
        answers["mode"] = "garbage"
        check("model_nonsense_ignored", scans.suggest(vague, ME)["missing"] == plain["missing"])
        answers["mode"] = "hostile"
        check("model_bad_values_ignored", scans.suggest(vague, ME)["missing"] == plain["missing"])
        stub.shutdown()
        os.environ["LLM_BASE_URL"] = "http://127.0.0.1:1"
        check("model_server_down_changes_nothing", scans.suggest(vague, ME)["missing"] == plain["missing"])
    finally:
        os.environ.pop("LLM_BASE_URL", None); os.environ.pop("LLM_MODEL", None)
    print(f"scans status={'pass' if not bad else 'fail'} failed={bad} secs={time.time() - t0:.1f}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
