#!/usr/bin/env python3
"""Config-first factory commands.

  factory.py validate PRODUCT.json
  factory.py generate PRODUCT.json          writes app.json beside it
  factory.py check    PRODUCT.json CHANGE.json
  factory.py apply    PRODUCT.json CHANGE.json
  factory.py rollback PRODUCT.json
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lib import change as ch, generate, manifest as mf  # noqa: E402


def main(argv):
    if len(argv) < 2 or argv[0] not in ("validate", "generate", "check", "apply", "rollback"):
        print(__doc__)
        return 2
    command, path = argv[0], pathlib.Path(argv[1])
    catalog, manifest = mf.load_catalog(ROOT), mf.load(path)
    errors = mf.validate(manifest, catalog, ROOT)
    if command == "validate" or errors:
        print(f"step=validate product={manifest.get('product')} status={'fail' if errors else 'pass'} errors={','.join(errors) or 'none'}")
        return 1 if errors else 0
    if command == "generate":
        out = generate.write_profile(path, manifest, catalog)
        on = [k for k, v in out["features"].items() if v]
        print(f"step=generate product={manifest['product']} stage={manifest['stage']} on={','.join(on) or 'none'} out={out['path']}")
        return 0
    if command == "rollback":
        out = ch.rollback(path, catalog, ROOT)
        print(f"step=rollback status={'done' if out['rolled_back'] else 'refused'} " + " ".join(f"{k}={v}" for k, v in out.items() if k != 'rolled_back'))
        return 0 if out["rolled_back"] else 1
    change = json.loads(pathlib.Path(argv[2]).read_text())
    if command == "check":
        accepted, reason = ch.check(manifest, change, catalog, ROOT)
        print(f"step=check change={change.get('id')} status={'accept' if accepted else 'refuse'} reason={reason or 'none'}")
        return 0 if accepted else 1
    out = ch.apply(path, change, catalog, ROOT)
    print(f"step=apply change={change.get('id')} status={'applied' if out['applied'] else 'refused'} " + " ".join(f"{k}={v}" for k, v in out.items() if k != 'applied'))
    return 0 if out["applied"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
