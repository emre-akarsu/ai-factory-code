#!/usr/bin/env python3
"""Run the product shell's cases. Each case gets a fresh database and three invented people:
amy (owner of one practice), sam (her invited colleague, when the case asks) and bob (owner of another)."""
import argparse
import base64
import io
import json
import pathlib
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "apps" / "accountant"))
import make_company  # noqa: E402
import server  # noqa: E402

PEOPLE = {"amy": ("amy@example.com", "amy long passphrase", "Amy", "Amy and Co"), "bob": ("bob@example.com", "bob long passphrase", "Bob", "Bob Ltd")}


def subset(want, got):
    if isinstance(want, dict):
        return isinstance(got, dict) and all(k in got and subset(v, got[k]) for k, v in want.items())
    if isinstance(want, list):
        return isinstance(got, list) and len(want) == len(got) and all(subset(w, g) for w, g in zip(want, got))
    return want == got


def payload(spec, files):
    if "text" in spec:
        return spec["text"].encode()
    if "base64" in spec:
        return base64.b64decode(spec["base64"])
    if "repeat" in spec:
        return spec["repeat"][0].encode() * spec["repeat"][1]
    if "zip" in spec:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            for name, text in spec["zip"].items():
                z.writestr(name, text)
        return buffer.getvalue()
    return {"other_company": files["problem-files/other-company.xml"], "truncated": files["problem-files/truncated.xml"]}[spec["make"]]


def run_case(case, files):
    with tempfile.TemporaryDirectory() as tmp:
        app = server.make_app(pathlib.Path(tmp) / "case.db")
        jar, saved = {}, {}

        def call(who, method, path, body=b"", kind="application/json", name=None, csrf=True, cookie=None):
            headers = {"Content-Type": kind}
            s = jar.get(who)
            if cookie or s:
                headers["Cookie"] = cookie or "sid=" + s["sid"]
            if csrf is True and s:
                headers["X-CSRF"] = s["csrf"]
            elif isinstance(csrf, str):
                headers["X-CSRF"] = csrf
            if name:
                headers["X-Filename"] = name
            status, out, data = app.handle(method, path, headers, body, "10.0.0.1")
            parsed = json.loads(data) if out["Content-Type"] == "application/json" else None
            return status, out, parsed

        def join(who, email, password, name, practice=None, invite=None):
            status, out, me = call(None, "POST", "/api/signup", json.dumps({"email": email, "password": password, "name": name, "practice": practice, "invite": invite}).encode())
            assert status == 201, me
            jar[who] = {"sid": out["Set-Cookie"].split(";")[0][4:], "csrf": me["csrf"]}

        for who, (email, password, name, practice) in PEOPLE.items():
            join(who, email, password, name, practice)
        setup = case["input"].get("setup", [])
        if "sample" in setup:
            saved["client"] = call("amy", "POST", "/api/sample", b"{}")[2]["id"]
        if "staff" in setup:
            join("sam", "sam@example.com", "sam long passphrase", "Sam", invite=call("amy", "POST", "/api/invites", b"{}")[2]["code"])
        statuses, bodies = [], {}
        for n, step in enumerate(case["input"]["steps"]):
            path = step["path"]
            for key, value in saved.items():
                path = path.replace("{" + key + "}", str(value))
            who = step["as"] if step["as"] in jar else None
            if "file" in step:
                status, _, parsed = call(who, step["method"], path, payload(step["file"], files), "application/octet-stream", step["file"]["name"], step.get("csrf", True), step.get("cookie"))
            else:
                raw = step["raw"].encode() if "raw" in step else json.dumps(json.loads(json.dumps(step.get("json", {})).replace("{code}", str(saved.get("code", ""))))).encode() if step["method"] != "GET" else b""
                status, _, parsed = call(who, step["method"], path, raw, "application/json", None, step.get("csrf", True), step.get("cookie"))
            statuses.append(status)
            bodies[str(n)] = parsed
            for key, field in step.get("save", {}).items():
                saved[key] = (parsed or {}).get(field)
        exp = case["expected"]
        ok = statuses == exp["status"] and all(subset(want, bodies.get(n)) for n, want in exp.get("json", {}).items())
        return case["id"], ok, statuses, {n: bodies.get(n) for n in exp.get("json", {})}


def run(goal, quiet=False):
    files, _ = make_company.generate(7)
    bad = 0
    for label, rel in (("evals", "evals/cases.jsonl"), ("negative", "negative/cases.jsonl")):
        cases = [json.loads(l) for l in (goal / rel).read_text().splitlines() if l.strip()]
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda c: run_case(c, files), cases))
        passed = sum(ok for _, ok, _, _ in results)
        bad += len(results) - passed
        for cid, ok, statuses, got in results:
            if not ok and not quiet:
                want = next(c for c in cases if c["id"] == cid)["expected"]
                print(f"case={cid} status=fail got_status={statuses} want_status={want['status']} got={json.dumps(got)[:300]}")
        print(f"set={label} cases={len(results)} passed={passed} pass_rate={passed / len(results):.2f}")
    return bad


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--goal-dir", default=str(ROOT / "goals" / "product-shell"))
    sys.exit(1 if run(pathlib.Path(parser.parse_args().goal_dir)) else 0)
