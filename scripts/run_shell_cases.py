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
from lib.shell import identity, store  # noqa: E402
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
        setup = case["input"].get("setup", [])
        path_db = pathlib.Path(tmp) / "case.db"
        cfg = {**server.CFG, "email": {**server.CFG["email"], "backend": "outbox"}} if "email" in setup else server.CFG
        app = server.make_app(path_db, cfg=cfg)
        jar, saved, pages = {}, {}, {}

        def mailed(address):
            db = store.connect(path_db)
            row = db.execute("SELECT body FROM outbox WHERE to_addr=? ORDER BY id DESC LIMIT 1", (address,)).fetchone()
            db.close()
            return row["body"].split("code is: ")[1].split()[0] if row and "code is: " in row["body"] else None

        def dig(value, dotted):
            for part in dotted.split("."):
                value = value[int(part)] if isinstance(value, list) else (value or {}).get(part)
            return value

        def call(who, method, path, body=b"", kind="application/json", name=None, csrf=True, cookie=None, x_request=None):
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
            if x_request:
                headers["X-Request"] = str(x_request)
            status, out, data = app.handle(method, path, headers, body, "10.0.0.1")
            parsed = json.loads(data) if out["Content-Type"] == "application/json" else None
            pages[len(pages)] = None if parsed is not None else data.decode("utf-8", "replace")
            return status, out, parsed

        def join(who, email, password, name, practice=None, invite=None):
            status, out, me = call(None, "POST", "/api/signup", json.dumps({"email": email, "password": password, "name": name, "practice": practice, "invite": invite}).encode())
            assert status == 201, me
            jar[who] = {"sid": out["Set-Cookie"].split(";")[0][4:], "csrf": me["csrf"]}
            if "email" in setup:
                assert call(who, "POST", "/api/verify", json.dumps({"code": mailed(email)}).encode())[0] == 200

        for who, (email, password, name, practice) in PEOPLE.items():
            join(who, email, password, name, practice)
        if "operator" in setup or "operator_without_two_step" in setup:      # what scripts/admin.py make-operator does, plus two-step sign-in
            if "operator" in setup:
                secret = call("bob", "POST", "/api/two-step/setup", b"{}")[2]["secret"]
                assert call("bob", "POST", "/api/two-step/enable", json.dumps({"code": identity.totp_now(secret)}).encode())[0] == 200
            db = store.connect(path_db); db.execute("UPDATE users SET operator=1 WHERE email='bob@example.com'"); db.close()
        if "sample" in setup:
            saved["client"] = call("amy", "POST", "/api/sample", b"{}")[2]["id"]
        if "staff" in setup:
            join("sam", "sam@example.com", "sam long passphrase", "Sam", invite=call("amy", "POST", "/api/invites", b"{}")[2]["code"])
        if "trial_over" in setup:
            db = store.connect(path_db); db.execute("UPDATE orgs SET trial_ends=? WHERE name='Amy and Co'", (1.0,)); db.close()
        statuses, bodies, texts = [], {}, {}
        for n, step in enumerate(case["input"]["steps"]):
            if "outbox" in step or "totp" in step:
                value = mailed(step["outbox"]) if "outbox" in step else identity.totp_now(saved[step["totp"]])
                saved[step["save"]] = value
                statuses.append(200 if value else 404)
                continue
            path = step["path"]
            for key, value in saved.items():
                path = path.replace("{" + key + "}", str(value))
            who = step["as"] if step["as"] in jar else None
            if "form" in step:
                import urllib.parse
                status, _, parsed = call(who, step["method"], path, urllib.parse.urlencode(step["form"]).encode(), "application/x-www-form-urlencoded", None, False)
                texts[str(n)] = pages[len(pages) - 1] or ""
            elif "file" in step:
                status, _, parsed = call(who, step["method"], path, payload(step["file"], files), "application/octet-stream", step["file"]["name"], step.get("csrf", True), step.get("cookie"),
                                         saved.get(step["x_request"]) if step.get("x_request") else None)
            else:
                text = json.dumps(step.get("json", {}))
                for key, value in saved.items():
                    text = text.replace("{" + key + "}", str(value))
                raw = step["raw"].encode() if "raw" in step else text.encode() if step["method"] != "GET" else b""
                status, out, parsed = call(who, step["method"], path, raw, "application/json", None, step.get("csrf", True), step.get("cookie"))
                if step.get("becomes") and "Set-Cookie" in out and (parsed or {}).get("csrf"):
                    jar[step["becomes"]] = {"sid": out["Set-Cookie"].split(";")[0][4:], "csrf": parsed["csrf"]}
            statuses.append(status)
            bodies[str(n)] = parsed
            texts.setdefault(str(n), pages[len(pages) - 1] or "")
            for key, field in step.get("save", {}).items():
                saved[key] = dig(parsed, field)
        exp = case["expected"]
        ok = statuses == exp["status"] and all(subset(want, bodies.get(n)) for n, want in exp.get("json", {}).items()) \
            and all(w in texts.get(n, "") for n, wants in exp.get("contains", {}).items() for w in wants) and not any(w in texts.get(n, "") for n, wants in exp.get("lacks", {}).items() for w in wants)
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
