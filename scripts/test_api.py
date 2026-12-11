#!/usr/bin/env python3
"""End-to-end test of the app's server under parallel load: page, pack and every case through the API."""
import argparse
import json
import pathlib
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lib.scoring import read_cases, score  # noqa: E402


def call(base, path, body=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, data), timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()
    base = args.url.rstrip("/")
    cases = read_cases(ROOT / "goals" / "ai-accountant-e2e" / "evals" / "cases.jsonl")
    problems = []

    def one_case(case):
        status, body = call(base, "/api/run", {"id": case["id"]})
        if status != 200:
            return f"{case['id']}: status {status}"
        out = json.loads(body)
        if out["status"] == "needs_model":
            return None if case["id"] in ("e2e-003", "e2e-018") else f"{case['id']}: no tool"
        failures, _ = score(case, out["answer"])
        return f"{case['id']}: {failures[0]}" if failures else None

    with ThreadPoolExecutor(args.workers) as pool:
        runs = list(pool.map(one_case, cases * args.rounds))
        packs = list(pool.map(lambda _: call(base, "/api/pack"), range(args.rounds * 2)))
        pages = list(pool.map(lambda _: call(base, "/"), range(args.rounds * 2)))
    problems += [r for r in runs if r]
    first = json.loads(packs[0][1])
    if any(s != 200 or json.loads(b)["counts"] != first["counts"] for s, b in packs):
        problems.append("pack: answers differ between parallel calls")
    if any(s != 200 or b"pack-data" not in b or b"Year-end pack review" not in b for s, b in pages):
        problems.append("page: not served whole")
    if call(base, "/api/run", {"id": "nope"})[0] != 404:
        problems.append("unknown case should be 404")
    if call(base, "/api/run", raw=b"{not json")[0] != 400:
        problems.append("bad JSON should be 400")
    if call(base, "/api/health")[1] != b'{"ok": true}':
        problems.append("health")
    print(f"api requests={len(runs) + len(packs) + len(pages) + 3} workers={args.workers} cases={len(cases)} rounds={args.rounds} "
          f"problems={len(problems)}" + (f" first=\"{problems[0]}\"" if problems else ""))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
