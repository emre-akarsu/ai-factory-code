# Build plan

Build one product through T0 and T1 first, then extract the factory from it.
Phases are in weekends because weekly hours are not yet decided. Halve or double as needed.

First product: the AI accountant, end to end (`goals/ai-accountant-e2e`). It supersedes the narrower accountant assistant (`goals/accountant-assistant`), which is paused and becomes one link in the chain.

| Phase | When | Build | Exit gate |
|---|---|---|---|
| 0 Decide | First week, about 2 hours | First idea, weekly hours, monthly budget, empty repo, licence | All five written in the README |
| 1 Discover (T0) | Weekend 1 | GOAL.md, options scan, hosted-builder benchmark, 15 evals, 3 negative cases | `checks.sh` passes, and the kill criterion in GOAL.md has been tested |
| 2 Spike (T1) | Weekends 2 to 3 | One agent, a small eval runner, cost cap, loop log | `STAGE=T1 checks.sh` passes and cost per task is known |
| Go or stop | End of weekend 3 | One decision | The spike beats the benchmark on something a buyer wants |
| 3 Tracer bullet (T2) | Weekends 4 to 7 | Postgres, gateway, tracing, basic guardrails, thin UI, holdout scoring in CI | 3 pilot users finish the task, and one commits to pay |
| 4 Extract | Weekends 8 to 9 | Copier templates from app one, contract tests on the three interfaces | App two reaches T1 faster than app one did |
| 5 Product (T3) | Only with a paying pilot | Temporal, red-team automation, regulatory layer, optimizer loop, graph memory | Release gates |

## Phase 1 steps

0. Answer the goal intake questions in INTAKE.md, starting with the ladder.
1. Fill in GOAL.md, including the kill criterion.
2. Scan what exists and record use, adapt or build in OPTIONS.md.
3. Build the idea once in a hosted builder as a throwaway, and note what it could not do.
4. Find realistic source data and record it in DATA.md: public data, then sandboxes, then synthetic. Nothing before T2 may depend on pilot data.
5. Write and approve the eval cases and negative cases before any agent code. Each eval case names its source.
6. Test the kill criterion with real buyers.

## Three numbers to track

- Hours from goal to first passing eval
- Cost per passed eval
- Owner minutes per week spent on decisions

## Not built until its phase

- Multi-agent teams, the learned router, semantic cache
- The learned profile and gamified review
- Stage-migration CI and the GPU layer

## Status

| Date | Phase | Result |
|---|---|---|
| 10 Dec 2026 | 1 Discover, accountant assistant | Goal, options, 15 eval drafts and 5 negative drafts written. Gate fails on owner actions only: see `goals/accountant-assistant/journal.jsonl` |
| 10 Dec 2026 | 1 Discover, accountant assistant | Evals, negatives and options approved by the owner. Then paused: use case judged too thin |
| 10 Dec 2026 | Goal intake added to the factory | INTAKE.md in the template; the T0 gate checks it |
| 10 Dec 2026 | Data register added to the factory | DATA.md in the template; the T0 gate checks it and that every eval case names a source. Seeded for the AI accountant with five unverified candidates |
| 10 Dec 2026 | 1 Discover, AI accountant end to end | T0 gate passes: 18 eval cases and 5 negative cases approved by the owner, data register filled, slice set to the default for the spike. One intake answer is recorded as not known |
| 10 Dec 2026 | 2 Spike (T1), tooling | `scripts/run_evals.py` added and tested against a stub server only. No real model has been run |
| 11 Dec 2026 | Code and infra split | This repo is code; `ai-factory-serverless` is infra. Product config, generated infra profile, change gate with rollback, and 14 accounting tools built. The code factory's own 17 cases and 8 negative cases all pass but wait for the owner's approval, so its T0 gate fails. Tools alone solve 16 of the accountant's 18 cases; 2 need a model. No model has been run. Nothing calls the infra service yet |
| 11 Dec 2026 | Accountant mobile app and found data | Single-page phone app built from the tools, with a local server and API. Twelve found cases from GOV.UK, Companies House records and sample filings: 11 agree with the source, 1 differs (a sample filing tags a negative figure as positive). Found data covers 5 of the 18 steps; the rest stay synthetic. UI rules and a browser checker added. All 10 local jobs pass in parallel. Still no model run, and the app is not on the infra runtime |
| 10 Dec 2026 | 1 Discover, AI accountant end to end | Legal envelope, task map, competitor scan and scored options drafted. Waiting on two owner picks: business model and first slice |
