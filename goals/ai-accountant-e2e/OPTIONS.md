# Options: AI accountant, end to end

Two picks come before any component choice. The scored tables, the task map and the competitor scan are in the review pack: https://claude.ai/artifact/VdeNyHRRmYqW5mNxdfeqzL

## Pick 1: business model

| Option | Regulated firm | Raw | Adjusted |
|---|---|---|---|
| D. Partner practice as the regulated front | The partner | 8.5 | 7 |
| B. Own AI-native practice | You | 8 | 5.5 |
| A. AI employee sold to practices | Each customer | 7 | 5 |
| C. Software direct to businesses | Nobody; the business self-files | 6 | 3.5 |

**Owner's pick, 10 December 2026: D.** See `PARTNER.md`.

## Pick 2: first end-to-end slice

| Option | Raw | Adjusted |
|---|---|---|
| 1. Micro limited company, annual cycle | 8 | 6.5 |
| 2. Sole trader or landlord, MTD year | 7.5 | 5.5 |
| 3. Sage 50 month-end integrity | 7 | 5.5 |
| 4. Bookkeeping and month-end on Xero | 6 | 4.5 |

Owner's pick for the T1 spike, 10 December 2026: option 1, by approving its eval cases. To be reconfirmed with the partner practice before T2, because the choice depends on the partner's client mix. Fallback: option 2.

## Components

Carried over from the earlier goal and already confirmed by the owner on 10 December 2026:

| Feature | What exists | Licence | Decision | Reason |
|---|---|---|---|---|
| Document parsing | Docling | MIT | use | Already chosen in the blueprint |
| Typed agent | Pydantic AI | MIT | use | No-vendor rule |
| Ledger access | Xero API | Proprietary, paid tiers | use | No open alternative; AI terms still to be read |
| Tax and filing rules | GOV.UK guidance | Crown copyright | build | Must be exact; belongs in code |

Further components are chosen after the slice is picked.
