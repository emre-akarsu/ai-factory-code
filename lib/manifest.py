"""Product config: load, patch and check against the fixed schema and the catalogue."""
import copy
import json
import pathlib

NUMBER = (int, float)
TOP = {"schema": int, "product": str, "goal": str, "version": int, "stage": str, "pattern": str,
       "agent": dict, "model": dict, "evals": dict, "budget_usd": NUMBER, "infra": dict, "shell": dict, "site": dict}
OPTIONAL_TOP = {"shell", "site"}
SUB = {
    "agent": {"prompt": str, "skills": list, "tools": list},
    "model": {"route": dict, "temperature": NUMBER},
    "evals": {"cases": str, "negative": str, "facts": str, "pass_threshold": NUMBER},
    "infra": {"features": dict},
}
OPTIONAL = {"evals.facts"}
FILES = ["agent.prompt", "agent.skills", "evals.cases", "evals.negative", "evals.facts"]


def load(path):
    return json.loads(pathlib.Path(path).read_text())


def load_catalog(root):
    return json.loads((pathlib.Path(root) / "catalog" / "options.json").read_text())


def get(obj, dotted, default=None):
    for part in dotted.split("."):
        if not isinstance(obj, dict) or part not in obj:
            return default
        obj = obj[part]
    return obj


def put(obj, dotted, value):
    parts = dotted.split(".")
    for part in parts[:-1]:
        obj = obj.setdefault(part, {})
    obj[parts[-1]] = value


def drop(obj, dotted):
    parts = dotted.split(".")
    for part in parts[:-1]:
        obj = obj.get(part, {})
    obj.pop(parts[-1], None)


def patched(manifest, patch):
    out = copy.deepcopy(manifest)
    for key in (patch or {}).get("delete", []):
        drop(out, key)
    for key, value in (patch or {}).get("set", {}).items():
        put(out, key, value)
    return out


def safe_path(root, rel):
    """Return the resolved path if it stays inside the repo, else None."""
    if not isinstance(rel, str) or not rel or pathlib.PurePosixPath(rel).is_absolute():
        return None
    root = pathlib.Path(root).resolve()
    target = (root / rel).resolve()
    return target if target == root or root in target.parents else None


def is_bool_number(value):
    return isinstance(value, bool)


def shell_errors(shell, catalog):
    """The product shell: sign-in, organisations, uploads, audit. Optional, but never half on."""
    errors = set()
    if not isinstance(shell, dict):
        return errors
    features = shell.get("features")
    if not isinstance(features, dict) or any(k not in catalog["shell_features"] or not isinstance(v, bool) for k, v in features.items()):
        return {"bad_value:shell.features"}
    on = {k for k, v in features.items() if v}
    if any(k not in on for k in catalog["shell_always_on"]):
        errors.add("bad_value:shell.features")
    if any(need not in on for k in on for need in catalog["shell_requires"].get(k, [])):
        errors.add("bad_value:shell.features")
    floors = catalog["shell_floors"]
    number = lambda v: isinstance(v, NUMBER) and not isinstance(v, bool)
    if not number(shell.get("password_min_length")) or shell["password_min_length"] < floors["password_min_length"]:
        errors.add("bad_value:shell.password_min_length")
    if not number(shell.get("signin_attempts")) or not 1 <= shell["signin_attempts"] <= floors["signin_attempts_max"]:
        errors.add("bad_value:shell.signin_attempts")
    if not number(shell.get("session_hours")) or not 0 < shell["session_hours"] <= floors["session_hours_max"]:
        errors.add("bad_value:shell.session_hours")
    if "uploads" in on:
        up = shell.get("uploads")
        if not isinstance(up, dict) or not up.get("types") or any(t not in catalog["upload_types"] for t in up["types"]) \
                or not all(number(up.get(k)) and up[k] > 0 for k in ("max_file_kb", "max_zip_mb", "max_zip_entries")):
            errors.add("bad_value:shell.uploads")
    if "email" in on and (not isinstance(shell.get("email"), dict) or shell["email"].get("backend") not in catalog["email_backends"]):
        errors.add("bad_value:shell.email")
    if "plans" in on and (not isinstance(shell.get("plans"), dict) or "trial" not in shell["plans"]):
        errors.add("bad_value:shell.plans")
    return errors


def validate(manifest, catalog, root):
    errors = set()
    for key, kind in TOP.items():
        if key not in manifest:
            if key not in OPTIONAL_TOP:
                errors.add(f"missing:{key}")
        elif not isinstance(manifest[key], kind) or (kind in (int, NUMBER) and is_bool_number(manifest[key])):
            errors.add(f"bad_value:{key}")
    for key in manifest:
        if key not in TOP:
            errors.add(f"unknown_key:{key}")
    for section, fields in SUB.items():
        block = manifest.get(section)
        if not isinstance(block, dict):
            continue
        for key, kind in fields.items():
            dotted = f"{section}.{key}"
            if key not in block:
                if dotted not in OPTIONAL:
                    errors.add(f"missing:{dotted}")
            elif not isinstance(block[key], kind) or (kind is NUMBER and is_bool_number(block[key])):
                errors.add(f"bad_value:{dotted}")
        for key in block:
            if key not in fields:
                errors.add(f"unknown_key:{section}.{key}")

    if isinstance(manifest.get("stage"), str) and manifest["stage"] not in catalog["stage"]:
        errors.add("bad_value:stage")
    if isinstance(manifest.get("pattern"), str) and manifest["pattern"] not in catalog["pattern"]:
        errors.add("bad_value:pattern")
    tools = get(manifest, "agent.tools")
    if isinstance(tools, list) and any(t not in catalog["tools"] for t in tools):
        errors.add("bad_value:agent.tools")
    route = get(manifest, "model.route")
    if isinstance(route, dict) and ("default" not in route or any(v not in catalog["model_route"] for v in route.values())):
        errors.add("bad_value:model.route")
    temperature = get(manifest, "model.temperature")
    if isinstance(temperature, NUMBER) and not isinstance(temperature, bool) and not 0 <= temperature <= 1:
        errors.add("bad_value:model.temperature")
    threshold = get(manifest, "evals.pass_threshold")
    if isinstance(threshold, NUMBER) and not isinstance(threshold, bool) and not 0 < threshold <= 1:
        errors.add("bad_value:evals.pass_threshold")
    budget = manifest.get("budget_usd")
    if isinstance(budget, NUMBER) and not isinstance(budget, bool) and budget < 0:
        errors.add("bad_value:budget_usd")
    features = get(manifest, "infra.features")
    if isinstance(features, dict) and any(k not in catalog["infra_features"] or not isinstance(v, bool)
                                           for k, v in features.items()):
        errors.add("bad_value:infra.features")

    errors |= shell_errors(manifest.get("shell"), catalog)

    for dotted in FILES + ["goal"]:
        value = get(manifest, dotted)
        if value is None:
            continue
        for rel in value if isinstance(value, list) else [value]:
            target = safe_path(root, rel)
            if target is None:
                errors.add(f"bad_path:{dotted}")
            elif not target.exists():
                errors.add(f"missing_file:{dotted}")
    return sorted(errors)
