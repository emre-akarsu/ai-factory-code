#!/usr/bin/env python3
"""Stage gate for one goal folder. Standard library only.

Exit 0 only when the goal folder meets the exit gate of the given stage.

  T0 Discover: INTAKE.md, GOAL.md, OPTIONS.md and DATA.md are filled in, the
               eval and negative cases exist in the required numbers, and
               every eval case names a source in the data register.
  T1 Spike:    everything in T0, plus evals/results.jsonl has a real (not
               mock) result for every approved case, a pass rate at or
               above pass_threshold, and a known cost per task.

This script never calls a model. A runner of your choice writes
evals/results.jsonl; this script only reads it.
"""
import argparse
import json
import pathlib
import re
import sys

REQUIRED_GOAL_HEADINGS = [
    "Objective",
    "User",
    "Done means",
    "Constraints",
    "Kill criterion",
]
MIN_EVAL_CASES = 15
MIN_NEGATIVE_CASES = 3
DECISIONS = {"use", "adapt", "build"}
MARKER = "TODO:"
RUNGS_USABLE_TODAY = {"1", "2", "3"}
ALL_RUNGS = {"1", "2", "3", "4"}


def front_matter(text):
    """Return the key: value pairs between the first two '---' lines."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if ":" in line:
            key, value = line.split(":", 1)
            out[key.strip()] = value.strip()
    return out


def read_jsonl(path, problems, label):
    rows = []
    if not path.exists():
        problems.append(f"{label}: missing file {path.name}")
        return rows
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as err:
            problems.append(f"{label}: line {n} is not valid JSON ({err.msg})")
    return rows


def check_cases(rows, minimum, problems, label):
    real = [r for r in rows if isinstance(r, dict) and not r.get("example")]
    approved = [r for r in real if r.get("owner_approved") is True]
    if len(approved) < minimum:
        problems.append(
            f"{label}: {len(approved)} owner-approved cases "
            f"({len(real)} drafted), need {minimum}"
        )
    ids = [r.get("id") for r in real]
    if len(ids) != len(set(ids)) or None in ids:
        problems.append(f"{label}: every case needs a unique id")
    for r in real:
        missing = [k for k in ("input", "expected") if k not in r]
        if missing:
            problems.append(f"{label}: case {r.get('id')} lacks {', '.join(missing)}")


def check_data_register(goal_dir, problems):
    """Return the source ids in DATA.md. Columns: ID, Source, Rung, Licence."""
    path = goal_dir / "DATA.md"
    if not path.exists():
        problems.append("DATA.md: missing (list the data the evals will rest on)")
        return None
    text = path.read_text()
    if MARKER in text:
        problems.append(f"DATA.md: {text.count(MARKER)} unfilled {MARKER} markers")
    ids, usable = set(), 0
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or cells[2] not in ALL_RUNGS:
            continue
        if not cells[0] or cells[0] in ids:
            problems.append("DATA.md: every source needs a unique id")
        if not cells[3]:
            problems.append(f"DATA.md: source {cells[0]} has no licence or terms")
        ids.add(cells[0])
        if cells[2] in RUNGS_USABLE_TODAY:
            usable += 1
    if usable == 0:
        problems.append("DATA.md: no source on rungs 1 to 3, so nothing is testable today")
    return ids


def check_case_sources(rows, source_ids, problems):
    real = [r for r in rows if isinstance(r, dict) and not r.get("example")]
    loose = [r.get("id") for r in real if r.get("data") not in source_ids]
    if loose:
        problems.append(
            f"evals: {len(loose)} cases name no source from DATA.md in 'data' "
            f"(first: {loose[0]})"
        )


def check_t0(goal_dir, problems):
    goal = goal_dir / "GOAL.md"
    if not goal.exists():
        problems.append("GOAL.md: missing")
    else:
        text = goal.read_text()
        if MARKER in text:
            problems.append(f"GOAL.md: {text.count(MARKER)} unfilled {MARKER} markers")
        for heading in REQUIRED_GOAL_HEADINGS:
            if not re.search(rf"^##\s+{re.escape(heading)}\s*$", text, re.M):
                problems.append(f"GOAL.md: missing heading '{heading}'")

    intake = goal_dir / "INTAKE.md"
    if not intake.exists():
        problems.append("INTAKE.md: missing (answer the goal intake questions first)")
    elif MARKER in intake.read_text():
        n = intake.read_text().count(MARKER)
        problems.append(f"INTAKE.md: {n} unanswered {MARKER} markers")

    options = goal_dir / "OPTIONS.md"
    if not options.exists():
        problems.append("OPTIONS.md: missing")
    else:
        text = options.read_text()
        if MARKER in text:
            problems.append(f"OPTIONS.md: {text.count(MARKER)} unfilled {MARKER} markers")
        decided = 0
        for line in text.splitlines():
            cells = [c.strip().lower() for c in line.strip().strip("|").split("|")]
            if line.strip().startswith("|") and any(c in DECISIONS for c in cells):
                decided += 1
        if decided == 0:
            problems.append("OPTIONS.md: no feature has a use, adapt or build decision")

    source_ids = check_data_register(goal_dir, problems)
    eval_rows = read_jsonl(goal_dir / "evals" / "cases.jsonl", problems, "evals")
    check_cases(eval_rows, MIN_EVAL_CASES, problems, "evals")
    if source_ids is not None:
        check_case_sources(eval_rows, source_ids, problems)
    check_cases(
        read_jsonl(goal_dir / "negative" / "cases.jsonl", problems, "negative"),
        MIN_NEGATIVE_CASES, problems, "negative",
    )


def check_t1(goal_dir, problems):
    goal = goal_dir / "GOAL.md"
    meta = front_matter(goal.read_text()) if goal.exists() else {}
    try:
        threshold = float(meta.get("pass_threshold", ""))
    except ValueError:
        problems.append("GOAL.md: pass_threshold is not a number")
        return
    rows = read_jsonl(goal_dir / "evals" / "results.jsonl", problems, "results")
    if not rows:
        problems.append("results: no results recorded")
        return
    if any("passed" not in r or "cost_usd" not in r for r in rows):
        problems.append("results: every row needs 'passed' and 'cost_usd'")
        return
    if any(r.get("mock") for r in rows):
        problems.append("results: mock rows found; run the cases against a real model")
        return
    cases = read_jsonl(goal_dir / "evals" / "cases.jsonl", problems, "evals")
    wanted = {c.get("id") for c in cases
              if isinstance(c, dict) and not c.get("example") and c.get("owner_approved") is True}
    missing = wanted - {r.get("id") for r in rows}
    if missing:
        problems.append(f"results: {len(missing)} approved cases have no result "
                        f"(first: {sorted(missing)[0]})")
        return
    rate = sum(1 for r in rows if r["passed"]) / len(rows)
    cost = sum(float(r["cost_usd"]) for r in rows) / len(rows)
    print(f"stage=T1 results={len(rows)} pass_rate={rate:.2f} "
          f"threshold={threshold:.2f} cost_per_task_usd={cost:.4f}")
    if rate < threshold:
        problems.append(f"results: pass rate {rate:.2f} is below {threshold:.2f}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--goal-dir", required=True)
    parser.add_argument("--stage", default="T0", choices=["T0", "T1"])
    args = parser.parse_args()
    goal_dir = pathlib.Path(args.goal_dir)

    problems = []
    check_t0(goal_dir, problems)
    if args.stage == "T1" and not problems:
        check_t1(goal_dir, problems)

    for p in problems:
        print(f"stage={args.stage} status=fail reason=\"{p}\"")
    if problems:
        return 1
    print(f"stage={args.stage} status=pass goal={goal_dir.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
