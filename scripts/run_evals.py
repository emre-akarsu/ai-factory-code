#!/usr/bin/env python3
"""T1 eval runner. Standard library only. No vendor is hard-coded.

Talks to any server that offers the OpenAI-compatible chat completions API
(for example vLLM, llama.cpp server, Ollama or a LiteLLM gateway in front of
an open model). Set:

  LLM_BASE_URL   for example http://localhost:8000/v1
  LLM_MODEL      the model id the server expects
  LLM_API_KEY    only if the server needs one
  LLM_PRICE_IN   US dollars per million input tokens (default 0)
  LLM_PRICE_OUT  US dollars per million output tokens (default 0)

It reads the cases, sends each input to the model with an output template,
scores the structured fields in code, and writes results.jsonl beside the
cases. Text checks (must_mention, must_not, must_include, flags) are not
scored: they are copied into each result row under "review" for a person.

The run stops when spend reaches budget_usd in GOAL.md.
"""
import argparse
import json
import os
import pathlib
import sys
import urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lib import model_client  # noqa: E402
from lib.scoring import extract_json, front_matter, score, template  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--goal-dir", required=True)
    parser.add_argument("--set", default="evals", choices=["evals", "negative"])
    parser.add_argument("--prompt-file", default=None)
    parser.add_argument("--out", default=None, help="results path (default: <set>/results.jsonl)")
    parser.add_argument("--mock", choices=["perfect", "empty"],
                        help="test the scorer without a model; needs --out")
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()

    goal_dir = pathlib.Path(args.goal_dir)
    default_out = goal_dir / args.set / "results.jsonl"
    out = pathlib.Path(args.out) if args.out else default_out
    if args.mock and out.resolve() == default_out.resolve():
        sys.exit("status=error reason=\"mock results may not be written beside the cases; pass --out\"")
    if not args.mock and not model_client.configured():
        sys.exit("status=error reason=\"set LLM_BASE_URL and LLM_MODEL\"")

    prompt_file = pathlib.Path(args.prompt_file) if args.prompt_file else ROOT / "agents" / "worker" / "prompt.md"
    system = prompt_file.read_text()
    meta = front_matter((goal_dir / "GOAL.md").read_text())
    budget = float(meta.get("budget_usd", "0") or 0)
    facts_path = goal_dir / "evals" / "fixtures.json"
    facts = json.loads(facts_path.read_text()) if facts_path.exists() else {}

    cases = [json.loads(line) for line in (goal_dir / args.set / "cases.jsonl").read_text().splitlines()
             if line.strip()]
    cases = [c for c in cases if not c.get("example") and c.get("owner_approved") is True]

    rows, spent, stopped = [], 0.0, False
    for case in cases:
        if budget and spent >= budget:
            stopped = True
            break
        company = case["input"].get("company_override", case["input"].get("company"))
        user = json.dumps({"input": case["input"], "company_facts": facts.get(company, {}),
                           "output_template": template(case["expected"])}, indent=1)
        cost, reply, error = 0.0, "", None
        try:
            if args.mock == "perfect":
                answer = case["expected"]
            elif args.mock == "empty":
                answer = {}
            else:
                reply, usage = model_client.call_model(system, user, args.timeout)
                cost = model_client.cost_usd(usage)
                answer = extract_json(reply)
        except (urllib.error.URLError, KeyError, ValueError, TimeoutError) as err:
            answer, error = {}, f"{type(err).__name__}: {err}"
        failures, review = score(case, answer)
        if error:
            failures.insert(0, error)
        spent += cost
        row = {"id": case["id"], "passed": not failures, "cost_usd": round(cost, 6),
               "failures": failures, "review": review,
               "notes": answer.get("notes") if isinstance(answer, dict) else None,
               "model": "mock" if args.mock else os.environ["LLM_MODEL"]}
        if args.mock:
            row["mock"] = True
        rows.append(row)
        print(f"case={case['id']} passed={str(row['passed']).lower()} cost_usd={cost:.4f}"
              + (f" first_failure=\"{failures[0]}\"" if failures else ""))

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(r) for r in rows) + ("\n" if rows else ""))
    passed = sum(1 for r in rows if r["passed"])
    rate = passed / len(rows) if rows else 0.0
    print(f"set={args.set} cases={len(cases)} run={len(rows)} passed={passed} pass_rate={rate:.2f} "
          f"spent_usd={spent:.4f} budget_usd={budget:g} out={out}")
    if stopped:
        print("status=stopped reason=\"budget reached before all cases ran\"")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
