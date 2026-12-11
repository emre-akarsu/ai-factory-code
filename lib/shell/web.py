"""A small web server that enforces the shell's rules on every request.

Sign-in cookie, a second token on every change (so another site cannot act for
a signed-in user), request limits, size limits, safe headers, and one place
where errors become messages. A product adds its own routes with app.route().
"""
import collections
import hmac
import json
import re
import secrets
import sys
import threading
import time
import traceback
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import Refused, audit, identity, store

HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
           "Cache-Control": "no-store", "Permissions-Policy": "camera=(), microphone=(), geolocation=()"}


class Request:
    def __init__(self, app, db, method, path, query, headers, body, ip):
        self.app, self.db, self.method, self.path, self.query = app, db, method, path, query
        self.headers, self.body, self.ip, self.session, self.params, self.token = headers, body, ip, None, (), None

    def json(self):
        try:
            data = json.loads(self.body or b"{}")
        except ValueError:
            raise Refused(400, "bad_json", "Send JSON.")
        if not isinstance(data, dict):
            raise Refused(400, "bad_json", "Send a JSON object.")
        return data

    def log(self, action, detail=None):
        audit.log(self.db, self.session["org_id"], self.session["user_id"], action, detail)


class Server(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True


class App:
    def __init__(self, db_path, cfg, schema="", page=None, secure_cookies=False):
        self.db_path, self.cfg, self.page, self.secure = str(db_path), cfg, page, secure_cookies
        self.routes, self.hits, self.lock = [], collections.defaultdict(collections.deque), threading.Lock()
        self.max_body = cfg.get("uploads", {}).get("max_zip_mb", 30) * 1024 * 1024
        store.migrate(self.db_path, schema)
        _identity_routes(self)

    def route(self, method, pattern, auth=True, owner=False):
        def add(fn):
            self.routes.append((method, re.compile(pattern + r"\Z"), fn, auth, owner))
            return fn
        return add

    def limited(self, ip):
        limit = self.cfg.get("requests_per_minute", 1200)
        now = time.time()
        with self.lock:
            q = self.hits[ip]
            while q and q[0] < now - 60:
                q.popleft()
            if len(q) >= limit:
                return True
            q.append(now)
        return False

    def cookie(self, token, age):
        return f"sid={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}" + ("; Secure" if self.secure else "")

    def handle(self, method, raw_path, headers, body, ip):
        """Return (status, headers, bytes). Used by the server and directly by tests."""
        parts = urllib.parse.urlsplit(raw_path)
        path = parts.path
        if self.limited(ip):
            return self.reply(429, {"error": "slow_down", "message": "Too many requests. Wait a minute."})
        if len(body) > self.max_body:
            return self.reply(413, {"error": "file_too_large", "message": "The upload is too large."})
        db = store.connect(self.db_path)
        try:
            req = Request(self, db, method, path, dict(urllib.parse.parse_qsl(parts.query)), headers, body, ip)
            if method == "GET" and path in ("/", "/index.html") and self.page:
                nonce = secrets.token_urlsafe(16)
                csp = (f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self' data:; "
                       "connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
                return 200, {**HEADERS, "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": csp}, self.page(nonce).encode()
            seen = False
            for m, pattern, fn, auth, owner in self.routes:
                match = pattern.match(path)
                if not match:
                    continue
                seen = True
                if m != method:
                    continue
                req.params = match.groups()
                cookie = SimpleCookie(headers.get("Cookie", ""))
                req.token = cookie["sid"].value if "sid" in cookie else None
                req.session = identity.session(db, req.token)
                if method != "GET" and "json" not in headers.get("Content-Type", "") and "octet-stream" not in headers.get("Content-Type", ""):
                    raise Refused(415, "bad_content_type", "Send JSON or a file.")
                if auth:
                    if not req.session:
                        raise Refused(401, "sign_in", "Sign in first.")
                    if method != "GET" and not hmac.compare_digest(headers.get("X-CSRF", ""), req.session["csrf"]):
                        raise Refused(403, "bad_token", "This request did not come from the app. Reload and try again.")
                    if owner and req.session["role"] != "owner":
                        raise Refused(403, "owner_only", "Only the practice owner can do this.")
                out = fn(req)
                status, payload, extra = (out + ({},))[:3] if isinstance(out, tuple) else (200, out, {})
                return self.reply(status, payload, extra)
            raise Refused(405, "method_not_allowed", "Not allowed.") if seen else Refused(404, "not_found", "Not found.")
        except Refused as why:
            return self.reply(why.status, {"error": why.code, "message": why.message})
        except Exception:
            traceback.print_exc(file=sys.stderr)
            return self.reply(500, {"error": "server_error", "message": "Something went wrong on our side. Nothing was changed."})
        finally:
            db.close()

    def reply(self, status, payload, extra=None):
        extra = dict(extra or {})
        if isinstance(payload, (bytes, str)):
            data = payload if isinstance(payload, bytes) else payload.encode()
            extra.setdefault("Content-Type", "application/octet-stream")
        else:
            data = json.dumps(payload, separators=(",", ":")).encode()
            extra["Content-Type"] = "application/json"
        return status, {**HEADERS, "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'", **extra}, data

    def handler(app):
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            server_version, sys_version = "app", ""

            def log_message(self, *args):
                pass

            def serve(self):
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = -1
                if length < 0 or length > app.max_body:
                    status, headers, data = app.reply(413, {"error": "file_too_large", "message": "The upload is too large."})
                    headers["Connection"] = "close"
                    self.close_connection = True
                else:
                    body = self.rfile.read(length) if length else b""
                    status, headers, data = app.handle(self.command, self.path, self.headers, body, self.client_address[0])
                try:
                    self.send_response(status)
                    for key, value in headers.items():
                        self.send_header(key, value)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    self.close_connection = True          # the client went away; nothing to tell it

            do_GET = do_POST = do_DELETE = do_PUT = serve
        return Handler

    def serve(self, host, port):
        Server((host, port), self.handler()).serve_forever()


def _identity_routes(app):
    cfg = app.cfg
    age = cfg.get("session_hours", 12) * 3600

    def me(req):
        s = req.session
        return {"email": s["email"], "name": s["name"], "role": s["role"], "practice": s["org_name"], "plan": s["plan"],
                "csrf": s["csrf"], "limits": cfg.get("plans", {}).get(s["plan"], {})}

    @app.route("GET", "/api/health", auth=False)
    def health(req):
        return {"ok": True}

    @app.route("POST", "/api/signup", auth=False)
    def signup(req):
        b = req.json()
        if b.get("invite") and not cfg["features"].get("invites"):
            raise Refused(400, "bad_invite", "Invites are switched off.")
        identity.sign_up(req.db, cfg, b.get("email"), b.get("password"), b.get("name"), b.get("practice"), b.get("invite"))
        token = identity.sign_in(req.db, cfg, b.get("email"), b.get("password"))
        req.session = identity.session(req.db, token)
        return 201, me(req), {"Set-Cookie": app.cookie(token, age)}

    @app.route("POST", "/api/signin", auth=False)
    def signin(req):
        b = req.json()
        token = identity.sign_in(req.db, cfg, b.get("email"), b.get("password"))
        req.session = identity.session(req.db, token)
        return 200, me(req), {"Set-Cookie": app.cookie(token, age)}

    @app.route("POST", "/api/signout")
    def signout(req):
        identity.sign_out(req.db, req.token)
        req.log("signed_out")
        return 200, {"ok": True}, {"Set-Cookie": app.cookie("", 0)}

    @app.route("GET", "/api/me", auth=False)
    def whoami(req):
        return me(req) if req.session else {"signed_in": False}

    @app.route("GET", "/api/members")
    def members(req):
        return {"members": identity.members(req.db, req.session["org_id"])}

    @app.route("POST", "/api/invites", owner=True)
    def invite(req):
        return 201, {"code": identity.create_invite(req.db, req.session, req.json().get("role", "staff"))}

    @app.route("DELETE", r"/api/members/(\d+)", owner=True)
    def remove(req):
        identity.remove_member(req.db, req.session, int(req.params[0]))
        return {"ok": True}

    @app.route("GET", "/api/audit", owner=True)
    def trail(req):
        return {"intact": audit.verify(req.db, req.session["org_id"]), "events": audit.recent(req.db, req.session["org_id"])}

    @app.route("POST", "/api/practice/delete", owner=True)
    def delete(req):
        identity.delete_org(req.db, req.session, req.json().get("password"))
        return 200, {"ok": True}, {"Set-Cookie": app.cookie("", 0)}
