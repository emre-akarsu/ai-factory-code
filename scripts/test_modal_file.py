#!/usr/bin/env python3
"""Run deploy/modal_app.py against a STAND-IN for the modal package.

This shows the file's own logic works: it starts the real server, copies the database to the
"volume" folder, and a second "container" starts from that copy. It shows nothing about Modal:
the stand-in accepts any argument, so a wrong parameter name would still pass here.
"""
import importlib
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
bad = 0

STAND_IN = '''
calls = {"commit": 0, "dirs": [], "cls": {}, "web_server": None, "concurrent": None}
class App:
    def __init__(self, name): self.name = name
    def cls(self, **kw):
        calls["cls"] = kw
        return lambda c: c
class Image:
    @staticmethod
    def debian_slim(**kw): return Image()
    def apt_install(self, *a): calls["apt"] = a; return self
    def pip_install(self, *a): calls["pip"] = a; return self
    def add_local_dir(self, local, remote, ignore=None): calls["dirs"].append((local, remote, ignore)); return self
class Volume:
    @staticmethod
    def from_name(name, **kw): calls["volume"] = (name, kw); return Volume()
    def commit(self): calls["commit"] += 1
def concurrent(**kw):
    calls["concurrent"] = kw
    return lambda c: c
def web_server(port, **kw):
    calls["web_server"] = (port, kw)
    return lambda f: f
def enter(): return lambda f: f
def exit(): return lambda f: f
'''


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"modal_file check={name} status={'pass' if ok else 'fail'} {detail}".rstrip(), flush=True)


def call(port, method, path, body=None, headers=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def up(port):
    end = time.time() + 20
    while time.time() < end:
        try:
            if call(port, "GET", "/api/health")[0] == 200:
                return True
        except OSError:
            time.sleep(0.1)
    return False


def main():
    port = int(os.environ.get("YEP_TEST_PORT", "8391"))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        (tmp / "stand_in" / "modal").mkdir(parents=True)
        (tmp / "stand_in" / "modal" / "__init__.py").write_text(STAND_IN)
        os.environ.update({"YEP_PORT": str(port), "YEP_CODE_DIR": str(ROOT), "YEP_VOLUME_DIR": str(tmp / "volume"), "YEP_LIVE_DIR": str(tmp / "live"), "YEP_CHECKPOINT_SECONDS": "1"})
        (tmp / "volume").mkdir()
        sys.path.insert(0, str(tmp / "stand_in")); sys.path.insert(0, str(ROOT / "deploy"))
        m = importlib.import_module("modal_app")
        calls = sys.modules["modal"].calls
        check("image_takes_folders_that_exist", len(calls["dirs"]) == 5 and all(pathlib.Path(local).is_dir() for local, _, _ in calls["dirs"]))
        ignore = calls["dirs"][0][2]
        check("image_leaves_out_databases_and_builds", ignore("apps/accountant/data/app.db") and ignore("apps/accountant/dist/index.html") and ignore("lib/__pycache__/x.pyc") and not ignore("apps/accountant/server.py"))
        check("one_container_only", calls["cls"].get("max_containers") == 1 and calls["cls"].get("min_containers") == 0)
        check("serves_many_requests_at_once", (calls["concurrent"] or {}).get("max_inputs", 0) > 1 and calls["web_server"][0] == port)

        first = m.Web(); first.restore()
        check("starts_empty_without_a_copy", not first.live.exists())
        first.serve()
        check("server_answers", up(port))
        status, me = call(port, "POST", "/api/signup", {"email": "o@example.com", "password": "a long enough passphrase", "name": "O", "practice": "Kept & Co"})
        check("signed_up", status == 201, f"got={status}")
        end = time.time() + 8
        while time.time() < end and not first.saved.exists():
            time.sleep(0.1)
        check("copied_to_the_volume_by_itself", first.saved.exists() and calls["commit"] >= 1)
        # Taking a copy can itself tidy the database's write-ahead file, which looks like one more change. So: it must settle, and quickly.
        quiet_since, commits, end = time.time(), calls["commit"], time.time() + 20
        while time.time() < end and time.time() - quiet_since < 3.5:
            if calls["commit"] != commits:
                quiet_since, commits = time.time(), calls["commit"]
            time.sleep(0.1)
        # What matters is that copying stops by itself. How many copies it takes depends on how slowly the sign-up's writes land:
        # 1 on a quiet machine, 4 seen with 29 test jobs on 2 cores. The cap only catches a loop that never ends.
        check("idle_settles_and_stops_copying", time.time() - quiet_since >= 3.5 and commits <= 10, f"copies={commits}")
        status, _ = call(port, "POST", "/api/signup", {"email": "late@example.com", "password": "a long enough passphrase", "name": "Late", "practice": "Late & Co"})
        first.save()                                                   # the container stops straight after a change
        check("server_stopped_on_exit", first.proc.poll() is not None)
        db = sqlite3.connect(first.saved)
        names = [r[0] for r in db.execute("SELECT name FROM orgs ORDER BY id")]
        check("last_change_is_in_the_copy", status == 201 and names == ["Kept & Co", "Late & Co"], f"orgs={names}")
        check("copy_is_whole", db.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and not first.saved.with_suffix(".part").exists())
        db.close()

        for old in (tmp / "live").glob("*"):                           # a new container has an empty disk
            old.unlink()
        second = m.Web(); second.restore(); second.serve()
        check("second_container_answers", up(port))
        status, back = call(port, "POST", "/api/signin", {"email": "o@example.com", "password": "a long enough passphrase"})
        check("second_container_has_the_account", status == 200 and back.get("practice") == "Kept & Co", f"got={status} practice={back.get('practice')!r}")

        saved_before = second.saved.read_bytes()                       # a copy that fails its check must not replace the good one
        broken = tmp / "live" / "not-a-database.db"; broken.write_bytes(b"this is not a database" * 100)
        try:
            m.checkpoint(broken, second.saved); refused = False
        except Exception:
            refused = True
        check("bad_copy_never_replaces_a_good_one", refused and second.saved.read_bytes() == saved_before)
        second.save()
    print(f"modal_file status={'fail' if bad else 'pass'} failed={bad} note=stand_in_for_modal_not_modal_itself", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
