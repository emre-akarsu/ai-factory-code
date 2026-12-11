# AI Factory

A goal goes in, tested agent software comes out. This repo starts with the smallest part of that: one goal folder, its evals, and a gate that fails until the goal is properly defined.

**Status: design plus a T0 starter. No agent has been run yet.**

## Layout

```
docs/blueprint.md            Full design (AI Factory Blueprint v6), exported 10 Dec 2026 (doc revision 33)
docs/diagrams/               Diagrams from the blueprint and the interface spec, as PNG
docs/specs/                  Pointers to specs kept as live docs (hybrid MCP + own interface)
PLAN.md                      Build plan and status
goals/_template/             Blank goal folder: copy it to start a product
goals/ai-accountant-e2e/     First product, at T0: waiting on two owner picks
goals/accountant-assistant/  Paused; becomes the record-collection link of the wider goal
  INTAKE.md                  Goal intake questions (template and ai-accountant-e2e)
  GOAL.md                    Objective, user, done means, constraints, kill criterion
  OPTIONS.md                 Reuse before build: use, adapt or build, per feature
  DATA.md                    Data register: each source, its rung, licence and the evals it feeds
  evals/cases.jsonl          Eval cases (read-only to agents)
  evals/rubric.md            Case and result formats
  negative/cases.jsonl       Negative specs: what the product must refuse or survive
  checks.sh                  Exits 0 only when the stage gate is met
  RULES.md                   The ratchet: lessons written as rules
  steps/, journal.jsonl      Competitor scan and run log
agents/worker/               One draft agent spec and its notes
scripts/check_stage.py       The stage gate (standard library only, calls no model)
scripts/run_evals.py         T1 eval runner (standard library only, any OpenAI-compatible endpoint)
scripts/factory.py           Validate a product config, generate its infra profile, check, apply and roll back changes
scripts/run_code_cases.py    Runs the code factory's own cases (no model)
scripts/run_tools_baseline.py  Runs approved cases through the code tools alone (not the T1 spike)
lib/                         Scoring, model client, config checks, profile generator, change gate, accounting tools
catalog/options.json         Allowed options, changeable keys and owner-only keys
products/                    One config per product, plus its generated infra profile
PROFILE.md                   Learned owner profile (empty)
```

## Start here

For the AI accountant goal, the research and drafts exist. What is left is the owner's part:

1. Pick the business model and the first slice in `goals/ai-accountant-e2e/OPTIONS.md`.
2. Resolve the TODO lines in `INTAKE.md`, `GOAL.md` and `DATA.md`.
3. Approve the eval cases once they are drafted for the picked slice. Only cases with `owner_approved` set to `true` count.
4. Run `goals/ai-accountant-e2e/checks.sh`. That is the T0 gate.
5. Build the spike, have your runner write `evals/results.jsonl`, then run `STAGE=T1 goals/ai-accountant-e2e/checks.sh`. It passes when the pass rate meets `pass_threshold`, and it prints the cost per task.

## Code and infra

This repo is the code side: goals, evals, agent logic, libraries and domain rules. The runtime lives in a separate infra repo (`ai-factory-serverless`). Code never imports infra. The two meet at a generated profile.

- `products/<name>/product.json` is the one config for a product: stage, agent pattern, prompt, skills, tools, model route, eval sets and budget.
- `products/<name>/app.json` is the infra profile, generated from it. Do not edit it by hand.
- `catalog/options.json` lists the values a config may pick, which keys a change may touch, and which keys only the owner may edit.
- A change is a small JSON record with the keys it changes, a shadow test result and a decision. It is refused if it touches evals, thresholds, budgets or guardrails.

```bash
python3 scripts/factory.py validate products/ai-accountant/product.json
python3 scripts/factory.py generate products/ai-accountant/product.json
python3 scripts/factory.py check    products/ai-accountant/product.json CHANGE.json
python3 scripts/factory.py apply    products/ai-accountant/product.json CHANGE.json
python3 scripts/factory.py rollback products/ai-accountant/product.json
python3 scripts/run_code_cases.py                                   # the code factory's own 25 cases
python3 scripts/run_tools_baseline.py --goal-dir goals/ai-accountant-e2e   # which cases code alone solves
```

## The accountant product

Sign in, add a client company, upload its documents, read the checks, review and approve the year-end pack, download the report.

```bash
python3 apps/accountant/server.py                 # website at http://127.0.0.1:8300, product at /app
python3 apps/accountant/server.py --host 0.0.0.0  # open it from a phone on the same network
python3 scripts/make_company.py --out /tmp/harbour-lane   # the sample company's 340 files, as folders and one zip
python3 scripts/test_all.py                        # every check, in parallel
python3 scripts/demo_practice.py --out /tmp/demo   # one invented practice, its team and a client, through every function; writes screenshots, a film and route coverage
```

Who the screens are for: the practice's own screens are designed for a desktop browser first, and its clients' screens for a phone first (`catalog/uiux.json`, "surfaces"). `scripts/test_workflow_ui.py` runs the practice at desktop size in `--full`, `--security`, `--business`, `--client` and `--demo`, and the client on a phone in `--client`; `scripts/demo_practice.py` does the same. Each side is also checked at the other size: the practice at phone width by the short default run, the client's home on a desktop screen in `--client`.

- `lib/shell/` is the product shell: accounts, sign-in, practices, roles, invites, safe uploads, audit trail, limits. A product switches it on under `shell` in its `product.json`. Its cases are in `goals/product-shell/`.
- `lib/books.py` turns documents into the pack with fixed rules and the tools in `lib/accounting.py`. No model is called.
- It reads invoices and bills as UBL XML, and bank statements, a payroll summary and opening balances as CSV. PDFs that carry their own data (Factur-X, ZUGFeRD) are read exactly (needs pypdf). Other PDFs and photos are read by patterns and OCR (needs poppler-utils and tesseract) and wait for a person to check and confirm them.
- VAT-registered companies: standard scheme only. Returns are not prepared or filed.
- Sign-in: email confirmation and password reset when `shell.email` is switched on, two-step sign-in with an authenticator app, HTTPS with `--cert` and `--key`.
- Clients of a practice get their own side: requests and checklists, threads, uploads, approval of the accounts, and links that need no sign-in. The same app works on a phone, installs to the home screen, and uses a side bar on wide screens.
- The public website is at `/` (home, pricing, help, legal drafts, contact) and the product at `/app`. A new practice gets a 30-day trial, a getting-started list, help and a support form; the operator's screen answers support and plan requests.
- `scripts/admin.py` is the operator's tool: change a practice's plan, issue a reset code, take a backup.
- `deploy/` holds container files that have not been run. `docs/legal/` holds drafts that are not legal advice.
- If `LLM_BASE_URL` and `LLM_MODEL` are set, a model is asked for the fields the patterns miss on a scanned invoice. This has only been tested against a stand-in server.
- `apps/accountant/build_demo.py` builds a read-only demo page with the sample company built in.
- `apps/pack-review/` is the earlier page that shows the eval cases and the found-data comparisons.

Not ready for real clients: it is not hosted; no real model has been run; the sign-in code is home-made and unreviewed; the rules have not been checked by a qualified accountant; nothing takes payment; the legal documents are drafts.

## Run the T1 spike

Needs Python 3 and any server that speaks the OpenAI-compatible chat API in front of an open model (for example vLLM, llama.cpp server or Ollama). No package to install.

```bash
export LLM_BASE_URL=http://localhost:8000/v1   # your server
export LLM_MODEL=your-model-id
# export LLM_API_KEY=...                       # only if the server needs one
# export LLM_PRICE_IN=0 LLM_PRICE_OUT=0        # US dollars per million tokens

goals/ai-accountant-e2e/checks.sh                                # T0 gate
python3 scripts/run_evals.py --goal-dir goals/ai-accountant-e2e   # writes evals/results.jsonl
STAGE=T1 goals/ai-accountant-e2e/checks.sh                       # T1 gate: pass rate and cost
python3 scripts/run_evals.py --goal-dir goals/ai-accountant-e2e --set negative   # not gated; read it
```

- The runner scores numbers, dates, booleans and labels in code. Text checks are copied to each result row under `review` for you to read.
- The run stops when spend reaches `budget_usd` in GOAL.md.
- To improve the score, edit `agents/worker/prompt.md` only. Do not edit the cases.
- The runner tells the model which output fields are wanted, including how many items a list has. That is a known weakness of this spike.

## Stages

| Stage | Question | Gate in this repo |
|---|---|---|
| T0 Discover | Is it worth building, and what already exists? | `checks.sh` (intake, goal, options, data register, approved cases that each name a source) |
| T1 Spike | Can a model do the core job? | `STAGE=T1 checks.sh` |
| T2 Tracer bullet | Does it work end to end for a real person? | Not built |
| T3 Product | Can it run safely at scale? | Not built |

## Keep, defer, cut

**Keep now**

- GOAL.md, 15 to 20 evals, one agent, a cost cap, the options scan
- Spec Kit or OpenSpec for the spec format, instead of a home-made one

**Defer until a trigger fires**

- Gateway, tracing, Postgres, DBOS, guardrails, the optimizer loop, template CI

**Defer until a paying pilot**

- Temporal, graph memory, regulatory layer, learned profile, learned router

**Cut unless proven**

- Semantic cache, GPU layer, proprietary decision models, gamification beyond a checklist

## Rules

- Open source only: OSI-approved licences, no enterprise folders, no licence keys.
- No model-vendor dependency: every model call goes through one owned interface.
- Agents may not edit `evals/`, `negative/` or `checks.sh`.
- The score that counts is produced outside the agent's sandbox.

## Not in this repo yet

- An eval runner. `check_stage.py` only reads results; it does not produce them.
- Any T2 or T3 component.
- A licence file. Choose one before making the repo public.
