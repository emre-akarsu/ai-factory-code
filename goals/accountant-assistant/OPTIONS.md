# Options: reuse before build

Drafted on 10 December 2026. The owner confirmed all ten decisions as proposed on the same day.

| Feature | What exists | Licence | Decision | Reason |
|---|---|---|---|---|
| Mail intake from the practice mailbox | Gmail API, Microsoft Graph | Provider APIs | use | The practice already has the mailbox; intake rules sit on top |
| Document parsing | Docling | MIT | use | Already chosen in the blueprint |
| Typed agent | Pydantic AI | MIT | use | Replaces the earlier Claude Agent SDK choice under the no-vendor rule |
| Ledger read | Xero API, read-only | Proprietary, paid tiers | use | No open alternative; cost and AI terms need checking first |
| MTD rules: periods, deadlines, thresholds | GOV.UK guidance | Crown copyright | build | Small, must be exact, belongs in code and not in a model |
| Checklist and status per client and quarter | GatherGate (new, unverified), PracticeNudge (hosted) | MIT; proprietary | build | Core of the product; read GatherGate as a reference first |
| Targeted chase drafts | None open that checks period coverage | n/a | build | This is the differentiating step |
| HMRC obligations lookup | HMRC MTD sandbox APIs | HMRC terms | use | Sandbox only; production access is paused |
| Client upload link as a fallback to email | GatherGate | MIT | adapt | Deferred until email proves insufficient |
| Eval data | Public document sets from the validation-data registry, plus synthetic packs | Varies; to verify | adapt | No real client data before a DPIA |

## What changed since the August 2026 MVP decision

- **A suite vendor now ships most of this job.** Bright announced a Document Collection agent in August 2026. As reported, it proposes the documents, waits for approval, checks coverage and period, and sends targeted follow-ups. It works inside Bright's own suite.
- **Sage has an MTD agent** inside Sage Copilot for practices on Sage for Accountants.
- **A cheap tracker exists.** PracticeNudge chases MTD records with checklists and upload links at £39 or £89 a month per practice. Its page does not claim validation, Xero integration or AI.
- **HMRC paused new production access** for MTD for Income Tax software. This product does not submit, so the pause supports the "no submission" scope and rules out adding submission soon.
- **Xero API access is no longer free**, and its terms on AI need reading before any Xero data reaches a model.
- **Kuzu is archived** and the Claude Agent SDK breaks the vendor rule, so the earlier architecture spec needs both replaced. Neither is needed at T1.

## Where the gap still is

1. Practices on Xero that are not inside the Bright or Sage suites.
2. Email-native collection with no portal for the client to learn.
3. Not asking for what the ledger already shows.
4. A record of every check, which the trackers do not offer.

The gap is narrower than it was in August. Price is the pressure point: the kill criterion tests £150 a month against a £39 tracker and a suite agent that may be bundled.

## Benchmark

Before building, try the same idea once in a hosted app builder as a throwaway. Keep nothing from it.

- TODO: what the benchmark produced in one sitting
- TODO: what it could not do (this is the gap the product must fill)
