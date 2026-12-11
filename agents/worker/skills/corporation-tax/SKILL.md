---
name: corporation-tax
description: Corporation Tax computation for a UK company, including marginal relief and associated companies.
---

# Corporation tax

Draft written from the approved eval cases. Not reviewed by a qualified accountant.

## Rules

- Use only the rates, limits and fraction given in the input.
- Start from profit before tax, add back what is not allowed, and deduct capital allowances.
- Divide the limits by one plus the number of associated companies, and scale them for a short period.
- State the payment date and the return date.

## Arithmetic

Do not calculate in your head. Call the matching tool in `lib/accounting.py` and report its figures.
