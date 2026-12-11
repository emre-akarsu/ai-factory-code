#!/usr/bin/env python3
"""Serve the accountant's mobile app and a small API. Standard library only.

  python3 apps/pack-review/server.py            # http://127.0.0.1:8200
  python3 apps/pack-review/server.py --host 0.0.0.0   # open it from a phone on the same network

GET  /            the app, with the pack computed at request time
GET  /api/health  {"ok": true}
GET  /api/pack    the pack as JSON
POST /api/run     {"id": "e2e-005"} runs that case through its code tool
"""
import argparse
import json
import pathlib
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build  # noqa: E402
from lib import accounting  # noqa: E402
from lib.scoring import read_cases  # noqa: E402


class Server(ThreadingHTTPServer):
    # The default backlog of 5 drops connections when many clients arrive at once.
    request_queue_size = 128
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send(200, build.page().encode(), "text/html; charset=utf-8")
        elif self.path == "/favicon.ico":
            self.send(204, b"", "image/x-icon")
        elif self.path == "/api/health":
            self.send(200, {"ok": True})
        elif self.path == "/api/pack":
            self.send(200, build.pack())
        else:
            self.send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/run":
            return self.send(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except ValueError:
            return self.send(400, {"error": "send JSON"})
        cases = {c["id"]: c for c in read_cases(build.GOAL / "evals" / "cases.jsonl")}
        case = cases.get(body.get("id"))
        if case is None:
            return self.send(404, {"error": "unknown case"})
        facts = json.loads((build.GOAL / "evals" / "fixtures.json").read_text())
        inp = case["input"]
        tool, answer = accounting.solve(inp, facts.get(inp.get("company_override", inp.get("company")), {}))
        self.send(200, {"id": case["id"], "tool": tool, "status": "prepared" if tool else "needs_model", "answer": answer})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8200)
    args = parser.parse_args()
    print(f"step=serve app=accountant url=http://{args.host}:{args.port}")
    Server((args.host, args.port), Handler).serve_forever()
