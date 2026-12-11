"""Read a UBL invoice or credit note. Standard library only. The file is parsed as data; nothing in it is run."""
import pathlib
import xml.etree.ElementTree as ET

NS = {"cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
      "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"}


def num(node, path):
    text = node.findtext(path, None, NS) if node is not None else None
    return None if text is None else float(text)


def read(source):
    """source is a path, or the file's bytes."""
    root = ET.fromstring(source) if isinstance(source, bytes) else ET.parse(pathlib.Path(source)).getroot()
    kind = root.tag.split("}")[-1]
    line_tag = "cac:CreditNoteLine" if kind == "CreditNote" else "cac:InvoiceLine"
    total = root.find("cac:LegalMonetaryTotal", NS)
    lines = []
    for line in root.findall(line_tag, NS):
        lines.append({"name": line.findtext("cac:Item/cbc:Name", "", NS), "amount": num(line, "cbc:LineExtensionAmount") or 0.0})
    party = lambda p: root.findtext(f"cac:{p}/cac:Party/cac:PartyName/cbc:Name", None, NS) or \
        root.findtext(f"cac:{p}/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName", "", NS)
    charges = sum((num(c, "cbc:Amount") or 0.0) * (1 if c.findtext("cbc:ChargeIndicator", "", NS) == "true" else -1)
                  for c in root.findall("cac:AllowanceCharge", NS))
    tax = root.find("cac:TaxTotal", NS)
    return {"kind": kind, "id": root.findtext("cbc:ID", "", NS), "issue_date": root.findtext("cbc:IssueDate", None, NS),
            "currency": root.findtext("cbc:DocumentCurrencyCode", None, NS),
            "supplier": party("AccountingSupplierParty"), "customer": party("AccountingCustomerParty"),
            "period": (root.findtext("cac:InvoicePeriod/cbc:StartDate", None, NS), root.findtext("cac:InvoicePeriod/cbc:EndDate", None, NS)),
            "delivered": root.findtext("cac:Delivery/cbc:ActualDeliveryDate", None, NS),
            "lines": lines, "document_charges": charges, "tax": num(tax, "cbc:TaxAmount") or 0.0,
            "line_total": num(total, "cbc:LineExtensionAmount"), "net": num(total, "cbc:TaxExclusiveAmount"),
            "gross": num(total, "cbc:TaxInclusiveAmount"), "payable": num(total, "cbc:PayableAmount"),
            "prepaid": num(total, "cbc:PrepaidAmount") or 0.0, "rounding": num(total, "cbc:PayableRoundingAmount") or 0.0}


def arithmetic(doc):
    """Check the document against its own totals. Returns a list of what does not add up."""
    out = []
    if doc["line_total"] is not None and abs(sum(l["amount"] for l in doc["lines"]) - doc["line_total"]) > 0.011:
        out.append("lines do not sum to the line total")
    if None not in (doc["line_total"], doc["net"]) and abs(doc["line_total"] + doc["document_charges"] - doc["net"]) > 0.011:
        out.append("line total and charges do not give the net amount")
    if None not in (doc["net"], doc["gross"]) and abs(doc["net"] + doc["tax"] - doc["gross"]) > 0.011:
        out.append("net plus tax does not give the gross amount")
    if None not in (doc["gross"], doc["payable"]) and abs(doc["gross"] - doc["prepaid"] + doc["rounding"] - doc["payable"]) > 0.011:
        out.append("gross less prepaid does not give the amount payable")
    return out
