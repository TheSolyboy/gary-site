"""gary-agent.space: Gary's landing page and the iPhone beta sign-up.

Static files from ./static, plus one endpoint:

    POST /api/beta   {"email": "...", "note": "...", "website": ""}   (website is a honeypot)

Sign-ups go to ./data/beta.db (SQLite). Solynex HQ reads that file for its Gary page. Nothing
else is stored: no cookies, no analytics, no IP addresses on disk (only an in-memory rate limit).
"""

import hmac
import json
import mimetypes
import os
import re
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")
ALIASES = {"/beta": "/ios-beta/index.html"}
DB = os.environ.get("GARY_SITE_DB") or os.path.join(ROOT, "data", "beta.db")
PORT = int(os.environ.get("GARY_SITE_PORT", "3077"))
HOST = os.environ.get("GARY_SITE_HOST", "127.0.0.1")
# Solynex HQ reads and manages the sign-ups through /api/admin/* with this token.
ADMIN_TOKEN = os.environ.get("GARY_SITE_ADMIN_TOKEN", "")
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}$")

_lock = threading.Lock()
_hits: dict[str, list[float]] = {}


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=10)
    con.execute(
        """CREATE TABLE IF NOT EXISTS signups (
            id INTEGER PRIMARY KEY,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            note TEXT NOT NULL DEFAULT '',
            created_at INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'new'
        )"""
    )
    return con


def limited(ip: str) -> bool:
    """At most 5 sign-ups per address per 10 minutes."""
    now = time.time()
    with _lock:
        recent = [t for t in _hits.get(ip, []) if now - t < 600]
        if len(recent) >= 5:
            _hits[ip] = recent
            return True
        recent.append(now)
        _hits[ip] = recent
        if len(_hits) > 5000:
            _hits.clear()
        return False


class H(BaseHTTPRequestHandler):
    server_version = "gary-site"
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype, cache="no-cache"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        # the demo's artifact pages open in a sandboxed frame inside the demo itself
        same = self.path.startswith("/demo/raw/")
        self.send_header("X-Frame-Options", "SAMEORIGIN" if same else "DENY")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, code, obj):
        self.send(code, json.dumps(obj).encode(), "application/json")

    def admin_ok(self):
        h = self.headers.get("Authorization", "")
        return bool(ADMIN_TOKEN) and hmac.compare_digest(h, "Bearer " + ADMIN_TOKEN)

    def admin_list(self):
        con = db()
        try:
            cols = ("id", "email", "note", "created_at", "status")
            rows = [dict(zip(cols, r)) for r in con.execute(
                "SELECT id, email, note, created_at, status FROM signups ORDER BY created_at DESC")]
        finally:
            con.close()
        return self.json(200, {"signups": rows})

    def admin_change(self):
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 4096)
            data = json.loads(self.rfile.read(n) or b"{}")
            sid, action = int(data["id"]), str(data["action"])
        except (ValueError, KeyError, TypeError):
            return self.json(400, {"error": "bad request"})
        with _lock:
            con = db()
            try:
                with con:
                    if action in ("new", "invited"):
                        con.execute("UPDATE signups SET status=? WHERE id=?", (action, sid))
                    elif action == "delete":
                        con.execute("DELETE FROM signups WHERE id=?", (sid,))
                    else:
                        return self.json(400, {"error": "unknown action"})
            finally:
                con.close()
        return self.admin_list()

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/admin/signups":
            return self.admin_change() if self.admin_ok() else self.json(401, {"error": "unauthorized"})
        if path != "/api/beta":
            return self.json(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 4096:
                return self.json(413, {"error": "too long"})
            data = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, TypeError):
            return self.json(400, {"error": "bad request"})
        if not isinstance(data, dict):
            return self.json(400, {"error": "bad request"})
        if str(data.get("website") or "").strip():  # a bot filled the hidden field
            return self.json(200, {"ok": True})
        email = str(data.get("email") or "").strip()
        note = str(data.get("note") or "").strip()[:500]
        if len(email) > 254 or not EMAIL.match(email):
            return self.json(400, {"error": "That doesn't look like an email address."})
        ip = self.headers.get("CF-Connecting-IP") or self.client_address[0]
        if limited(ip):
            return self.json(429, {"error": "Too many tries. Wait a few minutes."})
        with _lock:
            con = db()
            try:
                with con:
                    cur = con.execute(
                        "INSERT OR IGNORE INTO signups (email, note, created_at) VALUES (?, ?, ?)",
                        (email, note, int(time.time())),
                    )
                    already = cur.rowcount == 0
            finally:
                con.close()
        return self.json(200, {"ok": True, "already": already})

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/healthz":
            return self.send(200, b"ok", "text/plain")
        if path == "/api/admin/signups":
            return self.admin_list() if self.admin_ok() else self.json(401, {"error": "unauthorized"})
        # short links straight to a page (200, no redirect, so X caches the card under this URL)
        if path.rstrip("/") in ALIASES:
            path = ALIASES[path.rstrip("/")]
        if path.endswith("/"):
            path += "index.html"
        elif "." not in os.path.basename(path):
            # /ios-beta -> /ios-beta/index.html
            if os.path.isfile(os.path.join(STATIC, path.lstrip("/"), "index.html")):
                self.send_response(301)
                self.send_header("Location", path + "/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        target = os.path.normpath(os.path.join(STATIC, path.lstrip("/")))
        if not target.startswith(STATIC + os.sep) or not os.path.isfile(target):
            body = open(os.path.join(STATIC, "404.html"), "rb").read()
            return self.send(404, body, "text/html; charset=utf-8")
        ctype = mimetypes.guess_type(target)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
            ctype += "; charset=utf-8"
        cache = "public, max-age=604800" if "/assets/" in target else "no-cache"
        with open(target, "rb") as f:
            self.send(200, f.read(), ctype, cache)


if __name__ == "__main__":
    mimetypes.add_type("image/webp", ".webp")
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    db().close()
    srv = ThreadingHTTPServer((HOST, PORT), H)
    srv.daemon_threads = True
    srv.serve_forever()
