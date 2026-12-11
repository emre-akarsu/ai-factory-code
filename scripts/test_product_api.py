#!/usr/bin/env python3
"""Many practices at once against a running server: each signs up, loads the sample company, uploads, reads its pack and decides a step.

  test_product_api.py --url http://127.0.0.1:8300/ --practices 12
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

WANT_TAX = 3741.23


def practice(base, n, stamp):
    jar = {}

    def call(method, path, body=None, raw=None, name=None):
        headers = {"Content-Type": "application/octet-stream" if raw is not None else "application/json", **jar}
        if name:
            headers["X-Filename"] = name
        req = urllib.request.Request(base + path, data=raw if raw is not None else (json.dumps(body or {}).encode() if method != "GET" else None), headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data, status, got = r.read(), r.status, r.headers
        except urllib.error.HTTPError as e:
            data, status, got = e.read(), e.code, e.headers
        if got.get("Set-Cookie"):
            jar["Cookie"] = got["Set-Cookie"].split(";")[0]
        try:
            return status, json.loads(data)
        except ValueError:
            return status, data

    problems, t0 = [], time.time()
    status, me = call("POST", "/api/signup", {"email": f"load{stamp}-{n}@example.com", "password": "load test passphrase", "name": f"Load {n}", "practice": f"Practice {n}"})
    if status != 201:
        return [f"signup {status}"], 0
    jar["X-CSRF"] = me["csrf"]
    status, sample = call("POST", "/api/sample")
    cid = sample.get("id") if status == 201 else None
    if not cid:
        return [f"sample {status}"], 0
    status, out = call("POST", f"/api/companies/{cid}/documents", raw=b"Month,Gross,Deductions,Net,Employer NI\n2026-04,100.00,10.00,90.00,5.00\n", name="payroll-next-year.csv")
    if status != 201 or out["counts"]["accepted"] != 1:
        problems.append(f"upload {status}")
    status, pack = call("GET", f"/api/companies/{cid}/pack")
    if status != 200 or abs(pack["kpis"]["corporation_tax"] - WANT_TAX) > 0.005 or pack["blockers"]:
        problems.append(f"pack {status} tax={pack.get('kpis', {}).get('corporation_tax')}")
    status, pack = call("POST", f"/api/companies/{cid}/steps/corporation_tax/decision", {"state": "approved"})
    if status != 200 or pack["approved"] != 1:
        problems.append(f"decision {status}")
    status, listing = call("GET", "/api/companies")
    if status != 200 or [c["id"] for c in listing["companies"]] != [cid]:
        problems.append(f"sees other practices' clients: {listing}")
    for other in range(max(1, cid - 3), cid + 4):
        if other != cid and call("GET", f"/api/companies/{other}/pack")[0] != 404:
            problems.append(f"read client {other} of another practice")
    status, _ = call("GET", f"/api/companies/{cid}/report.html")
    if status != 200:
        problems.append(f"report {status}")
    return problems, time.time() - t0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--practices", type=int, default=12)
    args = parser.parse_args()
    base, stamp = args.url.rstrip("/"), str(int(time.time() * 1000))[-8:]
    t0 = time.time()
    with ThreadPoolExecutor(args.practices) as pool:
        results = list(pool.map(lambda n: practice(base, n, stamp), range(args.practices)))
    problems = [p for r in results for p in r[0]]
    for p in problems[:8]:
        print(f"api problem=\"{p[:160]}\"")
    slowest = max(r[1] for r in results)
    print(f"api_load practices={args.practices} at_once={args.practices} problems={len(problems)} slowest_secs={slowest:.1f} wall_secs={time.time() - t0:.1f} status={'pass' if not problems else 'fail'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
