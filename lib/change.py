"""A change to a product config as a first-class record.

A change is accepted only if it touches changeable keys, picks values from the
catalogue, carries a shadow result that is not worse, and has the approval its
keys need. Evals, thresholds, budgets and guardrails cannot be changed here.
"""
import copy
import json
import pathlib
import subprocess
import sys

from . import generate, manifest as mf
from .scoring import read_cases


def under(key, names):
    return any(key == n or key.startswith(n + ".") for n in names)


def touches_solid(key, value, catalog):
    if under(key, catalog["solid_keys"]):
        return True
    return key == "infra.features" and isinstance(value, dict) and "guardrails" in value


def value_problem(key, value, catalog, root):
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if key == "stage":
        return None if value in catalog["stage"] else "not_in_catalogue"
    if key == "pattern":
        return None if value in catalog["pattern"] else "not_in_catalogue"
    if key == "model.route":
        ok = isinstance(value, dict) and "default" in value and all(v in catalog["model_route"] for v in value.values())
        return None if ok else "not_in_catalogue"
    if key.startswith("model.route."):
        return None if value in catalog["model_route"] else "not_in_catalogue"
    if key == "model.temperature":
        return None if number and 0 <= value <= 1 else "not_in_catalogue"
    if key == "agent.tools":
        ok = isinstance(value, list) and all(t in catalog["tools"] for t in value)
        return None if ok else "not_in_catalogue"
    if key in ("agent.prompt", "agent.skills"):
        paths = value if isinstance(value, list) else [value]
        ok = all((p := mf.safe_path(root, rel)) is not None and p.is_file() for rel in paths)
        return None if ok and paths else "bad_path"
    if key == "infra.features":
        ok = isinstance(value, dict) and all(k in catalog["infra_features"] and isinstance(v, bool) for k, v in value.items())
        return None if ok else "not_in_catalogue"
    if key.startswith("infra.features."):
        ok = key.split(".", 2)[2] in catalog["infra_features"] and isinstance(value, bool)
        return None if ok else "not_in_catalogue"
    return "not_liquid"


def gate_passes(root, goal, stage):
    script = pathlib.Path(root) / "scripts" / "check_stage.py"
    run = subprocess.run([sys.executable, str(script), "--goal-dir", str(pathlib.Path(root) / goal), "--stage", stage],
                         capture_output=True, text=True)
    return run.returncode == 0


def check(manifest, change, catalog, root):
    """Return (accepted, reason). reason is None when accepted."""
    if change.get("product") != manifest.get("product"):
        return False, "wrong_product"
    if change.get("base_version") != manifest.get("version"):
        return False, "stale_base"
    diff = change.get("diff")
    if not isinstance(diff, dict) or not diff:
        return False, "empty_diff"
    for key, value in diff.items():
        if touches_solid(key, value, catalog):
            return False, "solid_key"
    for key in diff:
        if not under(key, catalog["liquid_keys"]):
            return False, "not_liquid"
    for key, value in diff.items():
        problem = value_problem(key, value, catalog, root)
        if problem:
            return False, problem
    if "stage" in diff:
        stages = catalog["stage"]
        if abs(stages.index(diff["stage"]) - stages.index(manifest["stage"])) != 1:
            return False, "stage_skip"

    shadow = change.get("shadow")
    try:
        before, after, cases_run = shadow["before"], shadow["after"], shadow["cases_run"]
        rates = (float(before["pass_rate"]), float(after["pass_rate"]))
        costs = (float(before["cost_per_case_usd"]), float(after["cost_per_case_usd"]))
    except (TypeError, KeyError, ValueError):
        return False, "no_shadow"
    approved = len(read_cases(pathlib.Path(root) / manifest["evals"]["cases"]))
    if cases_run != approved:
        return False, "shadow_incomplete"
    if rates[1] < rates[0] or (rates[1] == rates[0] and costs[1] > costs[0]):
        return False, "shadow_worse"
    if costs[1] * cases_run > float(manifest["budget_usd"]):
        return False, "over_budget"

    decision = change.get("decision") or {}
    if decision.get("approved") is not True:
        return False, "not_approved"
    if any(under(key, catalog["owner_approval_keys"]) for key in diff) and decision.get("by") != "owner":
        return False, "needs_owner"

    if "stage" in diff and catalog["stage"].index(diff["stage"]) > catalog["stage"].index(manifest["stage"]):
        if not gate_passes(root, manifest["goal"], manifest["stage"]):
            return False, "gate_not_passed"
    return True, None


def apply(manifest_path, change, catalog, root):
    manifest_path = pathlib.Path(manifest_path)
    manifest = mf.load(manifest_path)
    accepted, reason = check(manifest, change, catalog, root)
    if not accepted:
        return {"applied": False, "reason": reason}
    new = copy.deepcopy(manifest)
    for key, value in change["diff"].items():
        mf.put(new, key, value)
    new["version"] = manifest["version"] + 1
    errors = mf.validate(new, catalog, root)
    if errors:
        return {"applied": False, "reason": "invalid_result", "errors": errors}
    product_dir = manifest_path.parent
    (product_dir / "history").mkdir(exist_ok=True)
    (product_dir / "history" / f"v{manifest['version']}.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (product_dir / "changes").mkdir(exist_ok=True)
    record = {**change, "status": "applied", "from_version": manifest["version"], "to_version": new["version"]}
    (product_dir / "changes" / f"{change.get('id', new['version'])}.json").write_text(json.dumps(record, indent=1) + "\n")
    manifest_path.write_text(json.dumps(new, indent=1) + "\n")
    generate.write_profile(manifest_path, new, catalog)
    return {"applied": True, "version": new["version"]}


def rollback(manifest_path, catalog, root):
    """Restore the previous config as a new version. History is never rewritten."""
    manifest_path = pathlib.Path(manifest_path)
    manifest = mf.load(manifest_path)
    previous = manifest_path.parent / "history" / f"v{manifest['version'] - 1}.json"
    if not previous.exists():
        return {"rolled_back": False, "reason": "no_history"}
    restored = json.loads(previous.read_text())
    (manifest_path.parent / "history" / f"v{manifest['version']}.json").write_text(json.dumps(manifest, indent=1) + "\n")
    restored["version"] = manifest["version"] + 1
    manifest_path.write_text(json.dumps(restored, indent=1) + "\n")
    generate.write_profile(manifest_path, restored, catalog)
    return {"rolled_back": True, "version": restored["version"]}
