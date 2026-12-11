# Worker agent

One agent, one job. This is the default pattern (single agent with tools) from the blueprint.

- **Reads:** `goals/ai-accountant-e2e/GOAL.md`, `goals/ai-accountant-e2e/RULES.md`
- **May not edit:** anything under `evals/` or `negative/`, or `checks.sh`
- **Caps:** set a token, step and spend cap before the first run (see `budget_usd` in GOAL.md)
- **Output:** a typed result that an eval case can check

Add a second agent only when this one's context is saturated and an eval shows it.

## T1 spike

The spike does not use agent.yaml. `scripts/run_evals.py` sends each eval case to the model with `prompt.md` as the system prompt and scores the reply in code. Change `prompt.md`, run again, and record what you learned in the goal's RULES.md.
