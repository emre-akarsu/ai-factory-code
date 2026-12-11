#!/usr/bin/env python3
"""Read every found invoice (real published examples, not ours) with the same reader the product uses, and check each against its own totals."""
import collections
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lib import books, ubl  # noqa: E402
from lib.shell import Refused, uploads  # noqa: E402

KNOWN_ODD = {"not_validating_full_invoice_based_onTest_EeISI_300_CENfullmodel.ubl.xml"}   # the publisher's own name says it does not validate
LIMITS = {"types": ["xml"], "max_file_kb": 5120}


def main():
    stats, wrong = collections.Counter(), []
    for folder in ("en16931", "zugferd-ubl"):
        for path in sorted((ROOT / "data" / "found" / folder).glob("*.xml")):
            data = path.read_bytes()
            try:
                uploads.check(path.name, data, LIMITS)
                doc = ubl.read(data)
            except (Refused, Exception) as why:
                stats["unreadable"] += 1; wrong.append(f"{path.name}: {type(why).__name__}")
                continue
            issues = ubl.arithmetic(doc)
            stats["adds_up" if not issues else "differs"] += 1
            if bool(issues) != (path.name in KNOWN_ODD):
                wrong.append(f"{path.name}: {issues}")
            seen = books.read_document(path.name, data, {"name": doc["customer"] or "nobody", "vat_registered": True})
            stats["read_as_a_bill"] += seen["kind"] == "bill"
            stats["held_for_currency"] += any("Only pounds" in i for i in seen["issues"])
    ok = not wrong and stats["unreadable"] == 0 and stats["adds_up"] == 44 and stats["differs"] == 1
    for w in wrong[:5]:
        print(f"found_invoice problem=\"{w[:140]}\"")
    print(f"found_invoices files={sum(stats[k] for k in ('adds_up', 'differs', 'unreadable'))} adds_up={stats['adds_up']} differs={stats['differs']} unreadable={stats['unreadable']} "
          f"read_as_a_bill={stats['read_as_a_bill']} held_for_currency={stats['held_for_currency']} status={'pass' if ok else 'fail'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
