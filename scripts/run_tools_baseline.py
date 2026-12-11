#!/usr/bin/env python3
"""Run the approved cases through the code tools alone, with no model.

This is not the T1 spike. It shows which cases arithmetic can settle and which
need a model. Results go to evals/results.tools.jsonl, never to results.jsonl.
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lib import accounting  # noqa: E402
from lib.scoring import read_cases, score  # noqa: E402


def run(goal_dir, write=True, quiet=False):
    goal_dir = pathlib.Path(goal_dir)
    facts_path = goal_dir / "evals" / "fixtures.json"
    facts = json.loads(facts_path.read_text()) if facts_path.exists() else {}
    rows = []
    for case in read_cases(goal_dir / "evals" / "cases.jsonl"):
        inp = case["input"]
        company = facts.get(inp.get("company_override", inp.get("company")), {})
        try:
            tool, answer = accounting.solve(inp, company)
            error = None
        except Exception as err:  # a tool crash is a tool failure, not a pass
            tool, answer, error = accounting.pick_tool(inp), None, f"{type(err).__name__}: {err}"
        if tool is None:
            rows.append({"id": case["id"], "status": "needs_model", "tool": None, "failures": []})
        else:
            failures, _ = score(case, answer or {})
            if error:
                failures.insert(0, error)
            rows.append({"id": case["id"], "status": "solved" if not failures else "tool_failure",
                         "tool": tool, "failures": failures})
        if not quiet:
            row = rows[-1]
            print(f"case={row['id']} status={row['status']} tool={row['tool']}"
                  + (f" first_failure=\"{row['failures'][0]}\"" if row["failures"] else ""))
    summary = {"cases": len(rows), "solved_by_tools": sum(r["status"] == "solved" for r in rows),
               "needs_model": sum(r["status"] == "needs_model" for r in rows),
               "tool_failures": sum(r["status"] == "tool_failure" for r in rows)}
    if write:
        (goal_dir / "evals" / "results.tools.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--goal-dir", required=True)
    args = parser.parse_args()
    s = run(args.goal_dir)
    print(" ".join(f"{k}={v}" for k, v in s.items()))
    sys.exit(1 if s["tool_failures"] else 0)
