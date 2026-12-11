---
name: accounts-and-deadlines
description: Micro-entity balance sheet, company size test, filing deadlines and the VAT registration threshold.
---

# Accounts and deadlines

Draft written from the approved eval cases. Not reviewed by a qualified accountant.

## Rules

- The balance sheet must balance. Say that the accounts are prepared under the micro-entity provisions and disclose any advance to a director.
- A company is a micro-entity if it meets two of the three size limits. The limits depend on the date the period began.
- Give filing and payment dates as exact dates.
- Check the rolling twelve-month taxable turnover against the VAT threshold in the input, and give the notification date and the effective date.

## Arithmetic

Do not calculate in your head. Call the matching tool in `lib/accounting.py` and report its figures.
