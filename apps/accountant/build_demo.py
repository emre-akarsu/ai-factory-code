#!/usr/bin/env python3
"""Build a read-only demo of the app as one self-contained page, with the sample company's data built in.

The demo runs the real server code once, in memory, on the invented company's
documents, and freezes the answers into the page. Sign-in and uploads need the server.
"""
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import server  # noqa: E402


def demo_data():
    with tempfile.TemporaryDirectory() as tmp:
        app = server.make_app(pathlib.Path(tmp) / "demo.db")
        state = {}

        def call(method, path, body=None):
            headers = {"Content-Type": "application/json", **state}
            status, out, data = app.handle(method, path, headers, json.dumps(body or {}).encode(), "demo")
            assert status < 300, (path, status, data[:200])
            if "Set-Cookie" in out:
                state["Cookie"] = out["Set-Cookie"].split(";")[0]
            return json.loads(data)

        me = call("POST", "/api/signup", {"email": "reviewer@example.com", "password": "not a real account", "name": "Sample Reviewer", "practice": "Sample Practice"})
        state["X-CSRF"] = me["csrf"]
        cid = call("POST", "/api/sample")["id"]
        return {"me": {**me, "csrf": ""}, "companies": call("GET", "/api/companies")["companies"], "work": call("GET", "/api/work"),
                "documents": call("GET", f"/api/companies/{cid}/documents")["documents"], "pack": call("GET", f"/api/companies/{cid}/pack")}


if __name__ == "__main__":
    data = demo_data()
    page = (HERE / "template.html").read_text().replace(' nonce="__NONCE__"', "").replace('<link rel="manifest" href="/manifest.webmanifest">\n', "").replace("/*DEMO*/null", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
    out = HERE / "dist"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(page)
    p = data["pack"]
    print(f"step=build_demo documents={len(data['documents'])} steps={len(p['steps'])} checks={len(p['queries'])} status={p['status']} bytes={len(page)} out={out / 'index.html'}")
