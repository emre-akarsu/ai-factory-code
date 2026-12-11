---
name: code-factory
stage: T0
parent: constitution
pass_threshold: 1.00
budget_usd: 0
---

# Goal: code factory, config first

The code repo (this one) holds goals, evals, agent logic, libraries and domain rules. The infra repo (`ai-factory-serverless`) holds the runtime. Decided by the owner on 11 December 2026.

## Objective

Every product is described by one config file, its infra profile is generated from that file, and every change to it is a tested, approved, reversible record.

## User

The owner, for each product the factory builds. The first product is the AI accountant.

## Done means

- A product config is checked against a fixed schema and a catalogue of allowed options.
- The infra profile is generated from the product config and uses only switches the infra repo has.
- A change is accepted only if it touches changeable keys, picks from the catalogue, carries a shadow result that is not worse, and has the approval its keys need.
- A change that touches evals, thresholds, budgets or guardrails is refused.
- An applied change can be rolled back to the previous config.
- The accountant's calculations exist as tested code, and a run shows which approved cases code alone can solve.

## Constraints

- Open source only: OSI-approved licences, no enterprise folders, no licence keys.
- No model-vendor dependency: every model call goes through one owned interface.
- Code never imports the infra repo or its deploy vendor. The two meet at the generated profile.
- No personal or client data. Synthetic cases only.
- The threshold is 1.00 because every case here is decided by code, not by a model.

## Kill criterion

Proposed, owner to confirm: if more than half of the first ten real changes to the accountant still need a code edit, the config has the wrong shape and is redesigned.

## Out of scope

- The build loop that improves a product automatically.
- Calling the infra service. The join stops at the generated profile.
- Stage T2 and T3 scaffolding and migrations.
- Any model run.
