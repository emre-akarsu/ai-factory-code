# Eval rubric

This folder is read-only to agents. Only the owner changes it.

## Case format (cases.jsonl, one JSON object per line)

- `id`: unique string
- `input`: what the product receives
- `expected`: what a correct result must contain
- `tags`: list, for example `happy-path`, `edge`, `refusal`
- `example`: set to `true` only on placeholder rows; these are ignored by the gate
- `owner_approved`: `true` once the owner has read and accepted the case. Only approved cases count towards the gate. Agents may draft cases but may not set this flag.

The T0 gate needs 15 owner-approved cases. Write them before any agent code exists.

## Result format (results.jsonl, written by your runner)

- `id`: the case id
- `passed`: true or false
- `cost_usd`: cost of running that case

## How a case is judged

Prefer checks that code can decide: exact fields, required phrases, valid schema.
Use a model as judge only where code cannot decide, and check the judge against your own labels first.

## Holdout

Keep a separate set of cases outside this repo's agent sandbox. Score it in CI, not inside the loop.
