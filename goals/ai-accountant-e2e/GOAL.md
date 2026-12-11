---
name: ai-accountant-e2e
stage: T0
parent: constitution
supersedes: accountant-assistant
pass_threshold: 0.80
budget_usd: 30
---

# Goal: AI accountant, end to end

Drafted on 10 December 2026 after the owner widened the goal. Lines marked TODO are decisions only the owner can make. The research behind this file is in the review pack: https://claude.ai/artifact/VdeNyHRRmYqW5mNxdfeqzL

## Objective

An AI does an accountant's routine tasks for a client end to end, wherever UK rules allow, with a person only approving at the points the law or the firm requires.

## User

- **Buyer and user:** one partner practice (2 to 10 staff, on Xero) that acts as the regulated front. Model D, picked by the owner on 10 December 2026. See `PARTNER.md`.
- First client type for the T1 spike: micro limited company annual cycle. The owner approved the eval cases for it on 10 December 2026. To be reconfirmed with the partner before T2; fallback is a sole trader or landlord MTD year.

## Done means

1. For the chosen client type, every task in the chain is prepared by the AI without a person doing the work.
2. Every filing has exactly one approval step by the right person, and nothing is filed without it.
3. Every check and every approval is recorded.
4. Anything outside the envelope (advice, disputes, risk decisions) is handed to a person with the context attached.
5. The same client can be run again next period with less human time than the last.

## Constraints

- Open source only, and no model-vendor dependency. Ledgers, mail and government services are external systems reached through their APIs.
- No statutory audit, insolvency work or regulated investment advice.
- No filing without the client's approval. No filing for a client unless the regulated firm holds AML supervision and HMRC tax adviser registration.
- Filing goes through HMRC-recognised software that already exists. New recognitions for MTD for Income Tax are paused.
- Tax planning advice and HMRC enquiries are hand-offs to a person.
- Rule-based first: dates, thresholds, totals and matching are code. A model reads only what the task needs.
- UK GDPR applies. A DPIA is needed before real client data is used.
- Nothing in this file is legal advice. The regulatory points need checking with a professional before any client work.

## Kill criterion

Confirmed by the owner on 10 December 2026. If none of ten principals approached agrees by 21 January 2027 (six weeks from 10 December 2026) to run five closed client files through the AI at no charge, model D fails and the goal is reconsidered before any code is written.

Note, 10 December 2026: the owner is building the T1 spike today as a practice run on synthetic data. The partner plan is unchanged, and this criterion still governs everything after T1.

## Out of scope

- Audit, insolvency, investment advice
- Tax planning advice given without human review
- Any client type other than the first slice, until that slice passes its gate

## Carried over

The 15 eval cases and 5 negative cases approved for `goals/accountant-assistant` remain valid for the record-collection link of the chain. They are not copied here until the slice is picked.

## Facts this goal relies on

| Fact | Source | Checked |
|---|---|---|
| "Accountant" is not a protected title; audit and insolvency are reserved | Accountancy Europe overview of the UK profession; British Business Bank | 10 Dec 2026 |
| Tax advisers paid to interact with HMRC for clients must register, from 18 May 2026, with AML supervision in place first | HMRC manual MTAR10800; ATT and CIOT FAQs | 10 Dec 2026 |
| Agents will need Companies House ACSP status to file for clients; the date is postponed and sources disagree (November 2026 or November 2027 at the earliest) | ICAS; Bright; TaxCalc | 10 Dec 2026, conflicting |
| The FCA is to become the single AML supervisor for accountancy firms; no action needed yet | FCA, AML supervisory reform page | 10 Dec 2026 |
| Using AI does not move responsibility away from the firm that issues the work | ICAEW practice guidance, August 2026 | 10 Dec 2026 |
| HMRC is not accepting new production access applications for MTD for Income Tax software | HMRC developer newsletter, edition 8 | 10 Dec 2026 |
