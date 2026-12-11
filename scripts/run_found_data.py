#!/usr/bin/env python3
"""Run found sample data through the code tools and compare with the source's own answer.

Found cases are not eval cases and are not owner-approved. They are an
independent check: the inputs and the answers come from outside this project.
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lib import accounting, ixbrl  # noqa: E402
from lib.scoring import compare  # noqa: E402


def run_case(case):
    inp = dict(case["input"])
    extra = {}
    if "from_file" in inp:
        sheet = ixbrl.balance_sheet(ROOT / inp.pop("from_file"))
        inp["filed"] = sheet["filed"]
        extra = {"entity_in_file": sheet["entity"], "period_end_as_written": sheet["period_end_as_written"], "filed": sheet["filed"]}
    tool, answer = accounting.solve(inp, case.get("facts", {}))
    failures = []
    compare(case.get("official") or {}, answer or {}, 0.01, "$", failures)
    return {"id": case["id"], "tool": tool, "agrees": not failures, "differences": failures, "answer": answer, **extra}


def run(goal_dir, write=True, quiet=False):
    goal_dir = pathlib.Path(goal_dir)
    cases = [json.loads(l) for l in (goal_dir / "evals" / "found_cases.jsonl").read_text().splitlines() if l.strip()]
    rows = []
    for case in cases:
        try:
            row = run_case(case)
        except Exception as err:
            row = {"id": case["id"], "tool": None, "agrees": False, "differences": [f"{type(err).__name__}: {err}"], "answer": None}
        rows.append(row)
        if not quiet:
            print(f"found={row['id']} tool={row['tool']} agrees={str(row['agrees']).lower()}"
                  + (f" first_difference=\"{row['differences'][0]}\"" if row["differences"] else ""))
    if write:
        (goal_dir / "evals" / "results.found.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--goal-dir", required=True)
    args = parser.parse_args()
    rows = run(args.goal_dir)
    print(f"found_cases={len(rows)} agree={sum(r['agrees'] for r in rows)} differ={sum(not r['agrees'] for r in rows)}")
