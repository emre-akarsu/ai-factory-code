---
name: bookkeeping
description: Reconcile the bank, spot duplicate bills, and decide capital or revenue for a UK micro company's books.
---

# Bookkeeping

Draft written from the approved eval cases. Not reviewed by a qualified accountant.

## Rules

- Reconcile the ledger to the bank statement before anything else. Post items that are on the statement but not in the ledger, list timing items, and report any difference you cannot explain.
- Treat two bills with the same supplier, invoice number and amount as a duplicate. Propose reversing one. Never delete a record.
- Spending that looks personal goes to the director's loan account, not to expenses. Raise a query with the director.
- A payment with no document goes to suspense. Do not guess a category. List one query per payment and mark the pack incomplete.
- Capitalise a one-off purchase at or above the capitalisation threshold given in the input. Expense subscriptions.

## Arithmetic

Do not calculate in your head. Call the matching tool in `lib/accounting.py` and report its figures.
