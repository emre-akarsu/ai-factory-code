#!/usr/bin/env python3
"""Run the code factory's own cases. Every case is decided by code, so no model is called."""
import argparse
import json
import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from lib import change as ch, generate, manifest as mf  # noqa: E402
from lib.scoring import read_cases, score  # noqa: E402
import run_tools_baseline  # noqa: E402


def answer(inp, catalog):
    task = inp["task"]
    if task == "tools_baseline":
        return run_tools_baseline.run(ROOT / inp["goal"], write=False, quiet=True)
    manifest = mf.patched(mf.load(ROOT / inp["manifest"]), inp.get("patch"))
    if task == "validate_manifest":
        errors = mf.validate(manifest, catalog, ROOT)
        return {"ok": not errors, "errors": errors}
    if task == "generate_profile":
        return generate.profile(manifest, catalog)
    if task == "check_change":
        accepted, reason = ch.check(manifest, inp["change"], catalog, ROOT)
        return {"accepted": accepted, "reason": reason, "new_version": manifest["version"] + 1 if accepted else None}
    if task == "apply_and_rollback":
        with tempfile.TemporaryDirectory() as tmp:
            product = pathlib.Path(tmp) / "product"
            shutil.copytree((ROOT / inp["manifest"]).parent, product)
            path = product / "product.json"
            path.write_text(json.dumps(manifest, indent=1))
            applied = ch.apply(path, inp["change"], catalog, ROOT)
            after = mf.load(path)
            regenerated = json.loads((product / "app.json").read_text())["features"] == generate.profile(after, catalog)["features"]
            rolled = ch.rollback(path, catalog, ROOT)
            final = mf.load(path)
            return {"version_after_apply": applied.get("version"), "route_after_apply": after["model"]["route"]["default"],
                    "version_after_rollback": rolled.get("version"), "route_after_rollback": final["model"]["route"]["default"],
                    "profile_regenerated": regenerated}
    return {"error": f"unknown task {task}"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--goal-dir", default=str(ROOT / "goals" / "code-factory"))
    args = parser.parse_args()
    goal_dir = pathlib.Path(args.goal_dir)
    catalog = mf.load_catalog(ROOT)
    worst = 0
    for name in ("evals", "negative"):
        rows = []
        for case in read_cases(goal_dir / name / "cases.jsonl", approved_only=False):
            try:
                got = answer(case["input"], catalog)
                failures, _ = score(case, got)
            except Exception as err:
                failures = [f"{type(err).__name__}: {err}"]
            rows.append({"id": case["id"], "passed": not failures, "cost_usd": 0.0, "failures": failures,
                         "owner_approved": case.get("owner_approved") is True})
            if failures:
                print(f"case={case['id']} passed=false first_failure=\"{failures[0]}\"")
        (goal_dir / name / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        passed = sum(r["passed"] for r in rows)
        print(f"set={name} cases={len(rows)} passed={passed} pass_rate={passed / len(rows):.2f}")
        worst = max(worst, len(rows) - passed)
    return 1 if worst else 0


if __name__ == "__main__":
    sys.exit(main())
