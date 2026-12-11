---
name: year-end-adjustments
description: Depreciation, prepayments, accruals and revenue cut-off at a company's year end.
---

# Year end adjustments

Draft written from the approved eval cases. Not reviewed by a qualified accountant.

## Rules

- Use the depreciation policy in the input. Never charge more than the cost left to depreciate.
- Split a payment that covers months on both sides of the year end. Only the months inside the year are an expense.
- Accrue costs of the year that have not been billed. For a bill that spans the year end, accrue only the months inside the year.
- Income follows the work, not the invoice date. Work finished before the year end is income of the year. A deposit for later work is deferred.

## Arithmetic

Do not calculate in your head. Call the matching tool in `lib/accounting.py` and report its figures.
