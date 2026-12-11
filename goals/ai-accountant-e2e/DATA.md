# Data register: AI accountant, end to end

Researched 10 December 2026. Nothing here is legal advice. Terms were read on the pages linked; no account was registered and no file was downloaded, so access itself is untested.

## Data ladder

1. Public data, as the floor.
2. Official sandboxes, for realistic API behaviour.
3. Synthetic data shaped by rungs 1 and 2, for volume and edge cases.
4. Consented pilot data, as the golden set. Only this rung proves the product.

Stages T0 and T1 must be testable on rungs 1 to 3. Nothing before T2 may depend on rung 4.

## Sources

| ID | Source | Rung | Licence or terms | Personal data | Feeds |
|---|---|---|---|---|---|
| d1 | Companies House accounts data product: accounts filed electronically, as iXBRL or XBRL, free daily and monthly ZIP files | 1 | Companies House sets no rules on how register information is used; page content is under OGL v3.0 unless stated otherwise; data protection and copyright law remain the user's duty | Yes in the raw files (names of directors who sign). Names are removed before a case is written, so none enters the eval set | Output checks: format and figures of prepared accounts (tag accounts-output). Shapes d4 |
| d2 | Xero demo company, through the Xero API | 2 | Xero Developer Platform Terms (updated 4 December 2025): API data must not be used to train, fine tune, adapt or enhance AI models, and must not be passed to a third party without the user's consent. Use of a model at inference is not expressly covered | None: fictional data, reset about every 28 days | No eval cases until Xero answers the inference question. API behaviour only, from T2 |
| d3 | HMRC Developer Hub sandbox, with dummy test users | 2 | HMRC Developer Hub terms of use; sandbox credentials work only in the sandbox; a sandbox application unused for 12 months is deleted | None: test users are dummy IDs | Submission-format cases for the fallback slice (tag mtd-format). Nothing is filed |
| d4 | Synthetic ledgers, bank feeds and invoices from our own rule-based generator, shaped by d1 and public UK bookkeeping conventions, not by Xero API data | 3 | Own | None | All T1 input cases: bookkeeping, reconciliation, year-end adjustments, planted errors. To be generated at T1; nothing exists yet |
| d5 | Partner practice's closed client files (PARTNER.md, stage 0) | 4 | Written data processing agreement and DPIA required; neither is in place, and no data moves before both | Yes. The practice, as controller, records the lawful basis | Golden set and holdout, from T2 |
| d6 | Worked examples and rules on GOV.UK: VAT registration, Marginal Relief limits, director's loans | 1 | Open Government Licence v3.0 | None | Found cases 001 to 003 and 007, with the official answer |
| d7 | Public Companies House records of three real companies: next accounts date and due date | 1 | Public register; Companies House sets no rules on how register information is used | None: company-level dates only | Found cases 004 to 006, with the official due date |
| d8 | Five sample accounts in inline XBRL from the open-source ixbrl-parse test set, copied to data/found | 1 | MIT | None: the company names are made up by that project | Found cases 008 to 012: does a filed balance sheet add up |

## What the research changed

- **Public data gives the answer, not the books.** Filed micro company accounts are the end of the work. They do not contain the ledger, bank feed or invoices the work starts from. Realistic inputs before the pilot therefore come from d4.
- **Electronic filings only.** d1 covers accounts filed electronically, about three quarters of all accounts by the GOV.UK page's figure. Daily files stay up for a short window (the page says 7 days), so downloads must be scheduled.
- **Xero's training ban is confirmed in Xero's own terms.** It was marked unverified before. It also bars adapting or enhancing a model with API data, so API data stays out of eval sets, prompt tuning and the synthetic generator.
- **HMRC sandbox excludes XML APIs.** It fits the fallback slice (MTD). Whether it covers anything the default slice needs is open.

## Open points before T2

- [ ] Written answer from Xero: may API data be sent to a model at inference, and does a self-hosted model change the answer?
- [ ] Whether a practice's own export from Xero (not through our app) falls outside the developer terms
- [ ] Which HMRC and Companies House test services cover Corporation Tax and accounts filing formats for the default slice
- [ ] How far back the Companies House monthly accounts files go
- [ ] Register on the HMRC Developer Hub and confirm the sandbox opens while production access for MTD Income Tax is paused

## Sources read

- https://www.gov.uk/guidance/companies-house-data-products (updated 3 December 2026)
- https://download.companieshouse.gov.uk/en_accountsdata.html
- https://developer.xero.com/xero-developer-platform-terms-conditions (updated 4 December 2025)
- https://developer.xero.com/faq/getting-started
- https://www.tax.service.gov.uk/api-documentation/docs/testing
- https://www.tax.service.gov.uk/api-documentation/docs/terms-of-use
- https://www.tax.service.gov.uk/api-documentation/docs/api/service/api-platform-test-user/1.0

## Rules

- Record the licence before use. Many public datasets are research-only.
- Anything with personal data needs a lawful basis before it enters an eval set.
- Each eval case carries `"data": "<ID>"` naming its source.
- A source you could not verify stays marked for follow-up, with what is missing.
