"""Generate the infra profile (app.json) from a product config.

The profile uses only the switches the infra repo has. Their names are kept in
the catalogue, read from the infra repo's source. This module imports nothing
from the infra repo.
"""
import json
import pathlib


def profile(manifest, catalog):
    names = catalog["infra_features"]
    overrides = manifest.get("infra", {}).get("features", {})
    if any(k not in names or not isinstance(v, bool) for k, v in overrides.items()):
        return {"ok": False, "errors": ["bad_value:infra.features"]}
    stage = manifest.get("stage")
    if stage not in catalog["stage_features"]:
        return {"ok": False, "errors": ["bad_value:stage"]}
    on = set(catalog["stage_features"][stage])
    features = {name: name in on for name in names}
    features.update(overrides)
    if stage != "T0":
        features["guardrails"] = True
    return {"ok": True, "features": features}


def write_profile(manifest_path, manifest, catalog):
    result = profile(manifest, catalog)
    if not result["ok"]:
        return result
    out = pathlib.Path(manifest_path).parent / "app.json"
    out.write_text(json.dumps({"features": result["features"]}, separators=(",", ":")) + "\n")
    return {**result, "path": str(out)}
