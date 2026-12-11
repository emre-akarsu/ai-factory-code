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
| d9 | 17 example invoices in UBL from the EN 16931 validation artefacts (github.com/ConnectingEurope/eInvoicing-EN16931, commit b17b269), copied to data/found/en16931 | 1 | EUPL 1.2, licence file alongside. It is a copyleft licence: check before shipping these files inside a product | None seen: example companies | The invoice reader: does each document add up by its own totals |
| d10 | 28 example invoices in UBL from the ZUGFeRD corpus (github.com/ZUGFeRD/corpus, commit 02d4b56), copied to data/found/zugferd-ubl | 1 | Apache 2.0, licence file alongside | None seen: example companies | The invoice reader, as d9 |
| d11 | One invented company's year: 340 files from scripts/make_company.py (144 sales invoices, 176 bills, 12 bank statements with 366 lines, payroll, opening balances, 7 problem files), shaped on the UBL format of d9 and d10 and on UK bank CSV layouts | 3 | Own | None: every name is invented | The documents-to-pack engine, the app's sample data, the end-to-end tests |
| d12 | The same year for a second invented company registered for VAT, from `scripts/make_company.py --vat` | 3 | Own | None: every name is invented | VAT in the engine: charged, reclaimed, blocked, paid, owed |
| d13 | Invoices as PDFs in three layouts, the same pages as pictures and as a worn photo, made in `scripts/test_scans.py` | 3 | Own | None | The PDF and photo reader. Same author as the patterns, so it shows the pipeline works, not coverage |
| d14 | Three real PDFs carried inside the d9 and d10 example invoices | 1 | As d9 and d10 | None seen | Whether the reader fails safely on invoices it was not written for: it found 1 of 8 fields in each and offered none as ours |
| d15 | 11 real PDF invoices with the fields their own tests expect, from invoice2data (github.com/invoice-x/invoice2data, commit 389c683, `tests/compare`) | 1 | MIT. Read where fetched; not copied here, because they are real suppliers' invoices | Possibly: real invoices | An honest score for the PDF reader: invoice number 1 of 11, date 2 of 11, total 3 of 10, currency 9 of 11; one wrong value offered for each of number, date and total |
| d16 | 78 real PDF invoices that carry their own data as an attached XML file, from the ZUGFeRD corpus (commit 02d4b56, `ZUGFeRDv2/correct`) | 1 | Apache 2.0. Read where fetched; not copied here (43 MB) | None seen: example companies | The same score on mostly German and French invoices: number 2 of 78, date 0 of 78, total 2 of 78, currency 76 of 78 |

## Looked at on 11 December 2026 and not used

Free accounting data in public repositories is almost all invoices in e-invoicing formats, mostly European and in euros. No public repository held a UK small company's ledger, bank feed and invoices together, so volume comes from d11.

| Source | What it holds | Why not used |
|---|---|---|
| hledger examples (GPL 3) | Bank CSV samples and import rules for many banks, including Monzo | GPL; used only to shape the mocked bank statements |
| GnuCash account templates, en_GB (GPL) | UK charts of accounts, including a UK VAT one | GPL; read for account names only |
| beancount examples (GPL 2), ERPNext demo data (GPL 3), ofxtools test files (GPL) | Example ledgers, demo customers, OFX statements | GPL, and not UK |
| Peppol BIS Billing 3 examples | 11 UBL invoices | No licence file in the part fetched |
| invoice2data test outputs (MIT) | Expected fields for PDF invoices | The PDFs themselves were not fetched; PDF reading is out of scope so far |
| Sets a web search turned up on Mendeley Data, Zenodo, Hugging Face and one UK research archive | Invoice images, generated invoices, synthetic bank statements, UK cloud accounting records | Not reachable from the build workspace, and no licence was checked. The UK archive is described as research-only access. Leads, not sources |

## What the found invoices changed

- One real example invoice carries an attachment and is 3.3 MB. The upload limit was 2 MB and refused it. The limit is now 5 MB.
- All 45 are in euros or Nordic currencies, so the product holds every one back as foreign currency. That path is tested on real files.
- 44 add up by their own totals. The one that does not is named by its publisher as not validating.

## What the real PDFs showed

`scripts/run_found_pdfs.py` reads both sets and compares with the published answers. The pattern reader is close to useless on real invoices it was not written for: it finds the currency and little else, and now and then offers a wrong number. That is why every PDF waits for a person, and why a model is the next step for this part. The ZUGFeRD files carry exact data inside the PDF. That attachment is now read directly: all 78 give a whole invoice, and 69 of the 78 add up by their own totals (the other 9 are held). Few UK invoices are made this way.

## What the research changed

- **Public data gives the answer, not the books.** Filed micro company accounts are the end of the work. They do not contain the ledger, bank feed or invoices the work starts from. Realistic inputs before the pilot therefore come from d4.
- **Electronic filings only.** d1 covers accounts filed electronically, about three quarters of all accounts by the GOV.UK page's figure. Daily files stay up for a short window (the page says 7 days), so downloads must be scheduled.
- **Xero's training ban is confirmed in Xero's own terms.** It was marked unverified before. It also bars adapting or enhancing a model with API data, so API data stays out of eval sets, prompt tuning and the synthetic generator.
- **HMRC sandbox excludes XML APIs.** It fits the fallback slice (MTD). Whether it covers anything the default slice needs is open.

## Open points before T2

- [ ] PDFs and photos are now read by patterns and OCR and held for a person to confirm. On three real foreign PDFs the patterns found 1 of 8 fields. A model is the next step, and none has been run
- [ ] No real UK PDF invoice has been tried. Ask the first partner practice for twenty
- [ ] Decide whether EUPL-licensed example files may stay in the repo once it has a licence of its own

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
