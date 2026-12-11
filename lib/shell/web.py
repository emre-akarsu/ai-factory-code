"""A small web server that enforces the shell's rules on every request.

Sign-in cookie, a second token on every change (so another site cannot act for
a signed-in user), request limits, size limits, safe headers, and one place
where errors become messages. A product adds its own routes with app.route().
"""
import ipaddress
import collections
import hmac
import json
import re
import secrets
import ssl
import sys
import threading
import time
import traceback
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import Refused, audit, identity, mail, store

HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
           "Cache-Control": "no-store", "Permissions-Policy": "camera=(), microphone=(), geolocation=()"}


OPEN_TO_UNVERIFIED = {"/api/verify", "/api/verify/resend", "/api/signout"}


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
    def __init__(self, db_path, cfg, schema="", page=None, secure_cookies=False, page_path="/", added=None, proxy_hops=0):
        self.db_path, self.cfg, self.page, self.secure, self.page_path = str(db_path), cfg, page, secure_cookies, page_path
        self.proxy_hops = max(0, int(proxy_hops or 0))
        self.routes, self.hits, self.lock = [], collections.defaultdict(collections.deque), threading.Lock()
        self.max_body = cfg.get("uploads", {}).get("max_zip_mb", 30) * 1024 * 1024
        self.new_columns = store.migrate(self.db_path, schema, added)
        _identity_routes(self)

    def route(self, method, pattern, auth=True, owner=False, client=False, operator=False, form=False):
        """client=True opens the route to outside people (role "client"). Everything else is for the practice's own staff."""
        def add(fn):
            self.routes.append((method, re.compile(pattern + r"\Z"), fn, auth, owner, client, operator, form))
            return fn
        return add

    def visitor(self, peer, headers):
        """The address limits are counted against. Directly served, that is the connection's own address.
        Behind proxies you run, each one adds the address it saw to the end of X-Forwarded-For, so with N proxies the visitor is the
        Nth entry from the end. Anything further left was typed by the visitor and is ignored. Set N too high and visitors can pick
        their own address; too low and all visitors share the proxy's."""
        if not self.proxy_hops:
            return peer
        chain = [part.strip() for part in ",".join(headers.get_all("X-Forwarded-For") or []).split(",") if part.strip()]
        if len(chain) < self.proxy_hops:
            return peer
        try:
            return str(ipaddress.ip_address(chain[-self.proxy_hops]))
        except ValueError:
            return peer

    def limited(self, ip):
        limit = self.cfg.get("requests_per_minute", 1200)
        now = time.time()
        with self.lock:
            if len(self.hits) > 20000:                   # forget addresses with nothing in the last minute
                for key in [k for k, v in self.hits.items() if not v or v[-1] < now - 60]:
                    del self.hits[key]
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
            if method == "GET" and path == self.page_path and self.page:
                nonce = secrets.token_urlsafe(16)
                csp = (f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self' data:; "
                       "connect-src 'self'; manifest-src 'self'; worker-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
                return 200, {**HEADERS, "Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": csp}, self.page(nonce).encode()
            seen = False
            for m, pattern, fn, auth, owner, client, operator, form in self.routes:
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
                kind = headers.get("Content-Type", "")
                if method != "GET" and "json" not in kind and "octet-stream" not in kind and not (form and "x-www-form-urlencoded" in kind):
                    raise Refused(415, "bad_content_type", "Send JSON or a file.")
                if auth:
                    if not req.session:
                        raise Refused(401, "sign_in", "Sign in first.")
                    if method != "GET" and not hmac.compare_digest(headers.get("X-CSRF", ""), req.session["csrf"]):
                        raise Refused(403, "bad_token", "This request did not come from the app. Reload and try again.")
                    if not req.session["verified"] and path not in OPEN_TO_UNVERIFIED:
                        raise Refused(403, "confirm_email", "Confirm your email address first.")
                    if operator and not (req.session["operator"] and req.session["totp_on"]):
                        raise Refused(403, "operator_only", "This is for the service's operator, signed in with two-step sign-in.")
                    if req.session["role"] == "client" and not client:
                        raise Refused(403, "staff_only", "This is for the practice's own staff.")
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
        secure = {"Strict-Transport-Security": "max-age=31536000"} if self.secure else {}
        return status, {**HEADERS, **secure, "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'", **extra}, data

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
                    status, headers, data = app.handle(self.command, self.path, self.headers, body, app.visitor(self.client_address[0], self.headers))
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

    def server(self, host, port, cert=None, key=None):
        """With a certificate and key the server speaks HTTPS itself. Without, put it behind something that does."""
        httpd = Server((host, port), self.handler())
        if cert:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(cert, key)
            httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
            self.secure = True
        return httpd

    def serve(self, host, port, cert=None, key=None):
        self.server(host, port, cert, key).serve_forever()


def _identity_routes(app):
    cfg = app.cfg
    age = cfg.get("session_hours", 12) * 3600

    def me(req):
        s = req.session
        return {"email": s["email"], "name": s["name"], "role": s["role"], "practice": s["org_name"], "plan": s["plan"],
                "csrf": s["csrf"], "limits": cfg.get("plans", {}).get(s["plan"], {}), "verified": bool(s["verified"]), "two_step": bool(s["totp_on"]),
                "email_on": mail.on(cfg), "scope": s["scope_id"], "accent": s["accent"], "operator": bool(s["operator"]), "trial_ends": s["trial_ends"]}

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
        token = identity.sign_in(req.db, cfg, b.get("email"), b.get("password"), b.get("code"))
        req.session = identity.session(req.db, token)
        return 200, me(req), {"Set-Cookie": app.cookie(token, age)}

    @app.route("POST", "/api/verify", client=True)
    def verify(req):
        identity.verify_email(req.db, req.session, req.json().get("code"))
        req.session = identity.session(req.db, req.token)
        return me(req)

    @app.route("POST", "/api/verify/resend", client=True)
    def resend(req):
        identity.send_verification(req.db, cfg, req.session["user_id"], req.session["email"])
        return {"ok": True}

    @app.route("POST", "/api/reset/request", auth=False)
    def reset_request(req):
        identity.request_reset(req.db, cfg, req.json().get("email"))
        return {"ok": True}

    @app.route("POST", "/api/reset/confirm", auth=False)
    def reset_confirm(req):
        b = req.json()
        identity.confirm_reset(req.db, cfg, b.get("email"), b.get("code"), b.get("password"))
        return {"ok": True}

    @app.route("POST", "/api/password", client=True)
    def password(req):
        b = req.json()
        identity.change_password(req.db, cfg, req.session, req.token, b.get("current"), b.get("new"))
        return {"ok": True}

    @app.route("POST", "/api/two-step/setup", client=True)
    def two_setup(req):
        return identity.two_step_setup(req.db, req.session)

    @app.route("POST", "/api/two-step/enable", client=True)
    def two_enable(req):
        return {"recovery_codes": identity.two_step_enable(req.db, req.session, req.json().get("code"))}

    @app.route("POST", "/api/two-step/disable", client=True)
    def two_disable(req):
        b = req.json()
        identity.two_step_disable(req.db, req.session, b.get("password"), b.get("code"))
        return {"ok": True}

    @app.route("POST", "/api/signout", client=True)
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
        role = req.json().get("role", "staff")
        if role == "client":
            raise Refused(400, "bad_role", "Invite a client from the client's own page.")
        return 201, {"code": identity.create_invite(req.db, req.session, role)}

    @app.route("DELETE", r"/api/members/(\d+)", owner=True)
    def remove(req):
        identity.remove_member(req.db, req.session, int(req.params[0]))
        return {"ok": True}

    @app.route("POST", "/api/practice", owner=True)
    def rename(req):
        return {"practice": identity.rename_org(req.db, req.session, req.json().get("name"))}

    @app.route("POST", "/api/practice/colour", owner=True)
    def colour(req):
        return {"accent": identity.set_accent(req.db, req.session, req.json().get("accent"))}

    @app.route("GET", "/api/audit", owner=True)
    def trail(req):
        return {"intact": audit.verify(req.db, req.session["org_id"]), "events": audit.recent(req.db, req.session["org_id"])}

    @app.route("POST", "/api/practice/delete", owner=True)
    def delete(req):
        identity.delete_org(req.db, req.session, req.json().get("password"))
        return 200, {"ok": True}, {"Set-Cookie": app.cookie("", 0)}
