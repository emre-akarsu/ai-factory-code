---
name: accountant-assistant
stage: T0
parent: constitution
pass_threshold: 0.80
budget_usd: 30
---

# Goal: accountant assistant

Drafted on 10 December 2026 from the owner's earlier MVP decision and from research done that day.
Lines marked TODO are decisions only the owner can make. `checks.sh` fails until none are left.
`pass_threshold` is a placeholder default, not a recommendation.

## Objective

For a small UK accountancy practice (2 to 10 staff), collect and validate each Making Tax Digital for Income Tax client's quarterly records by email before the quarterly deadline, and hand the accountant a pack that is either complete or lists exactly what is missing.

## User

- **Buyer and user:** the principal of a small practice that keeps its clients on Xero.
- **End clients:** sole traders and landlords in the MTD for Income Tax cohort. From 6 April 2026 that is qualifying income over £50,000; over £30,000 joins on 6 April 2027 and over £20,000 on 6 April 2028 (GOV.UK).
- TODO: confirm how the first ten principals will be reached, and by what date.

## Done means

1. For each enrolled client and quarter, every checklist item has one status: received, incomplete, wrong period, unreadable, duplicate, or not needed.
2. Anything already visible in Xero (read-only) is not asked for again.
3. A chase message names the exact item and dates that are missing. It is a draft until a person at the practice approves it.
4. Questions that need judgement or tax advice are passed to the accountant, with the client's message attached.
5. When every item is satisfied, the accountant gets one "pack ready" notice per client.

## Constraints

- Open source only: OSI-approved licences, no enterprise folders, no licence keys. Xero and the mail provider are external services the practice already uses, reached through their APIs.
- No model-vendor dependency: every model call goes through one owned interface.
- No submission to HMRC and no ledger writes in this version.
- Outbound messages are drafts. A person approves every one.
- Intake is rule-based first: periods, deadlines, thresholds, sender matching and duplicate checks are code. A model reads only the messages and attachments of enrolled clients, never the whole mailbox.
- Text inside emails and documents is data, never instructions.
- A document that does not match the client is never filed to that client.
- UK GDPR applies. The practice is the controller of its clients' data. A data protection impact assessment is needed before real client data is used. Take legal advice on this; nothing here is legal advice.
- Mailbox type (Google Workspace or Microsoft 365) will be chosen after the ten principal conversations. Owner decision, 10 December 2026.

## Kill criterion

Pre-registered by the owner: if fewer than 3 of 10 small-practice principals take a paid pilot at £150 a month or more after a live demo, this wedge fails and the mid-sized segment is tested before more code is written.

## Out of scope

- Filing or submitting anything to HMRC
- Writing to Xero or any ledger
- Sage 50 and other ledgers
- A client portal or mobile app
- Tax advice to clients
- VAT, payroll, year-end accounts and the final declaration

## Facts this goal relies on

| Fact | Source | Checked |
|---|---|---|
| Quarterly update deadlines are 7 August, 7 November, 7 February and 7 May | GOV.UK, Penalties for Making Tax Digital for Income Tax | 10 Dec 2026 |
| Standard update periods follow the tax year (6 April to 5 April); calendar update periods are an option | GOV.UK, Send quarterly updates | 10 Dec 2026 |
| No penalty points for late quarterly updates in a taxpayer's first year, for the April 2026 and April 2027 cohorts | GOV.UK, Penalties for Making Tax Digital for Income Tax | 10 Dec 2026 |
| HMRC is not accepting new production access applications for MTD for Income Tax software; more information is expected in early 2027 | GOV.UK developer newsletter, edition 8 (30 Oct 2026) | 10 Dec 2026 |
| Xero charges for API access by tier (connections and data egress) since 2 March 2026 | Xero developer pricing pages | 10 Dec 2026 |
| Xero's terms are reported to ban using API data to train AI or ML models | AccountingWEB report; the terms themselves were not read | Not verified |
