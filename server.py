"""gary-agent.space: Gary's landing page and the iPhone beta sign-up.

Static files from ./static, plus:

    POST /api/beta   {"email": "...", "note": "...", "website": ""}   (website is a honeypot)

and the theme marketplace (see README.md): GET/POST /api/themes, POST /api/themes/installed and
GET/POST /api/admin/themes. A theme is a small package in a public GitHub repo (gary-theme.json,
and the stylesheet and pictures it lists); this server checks all of it at the commit it read and
only keeps where it is, that commit and the checked theme. The files are never stored here.

Sign-ups and themes go to ./data/beta.db (SQLite). Solynex HQ reads that file for its Gary page.
Nothing else is stored: no cookies, no analytics, no IP addresses on disk (only an in-memory
rate limit).
"""

import http.client

import hmac
import json
import mimetypes
import os
import re
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")

try:
    import theme_schema
except ModuleNotFoundError:
    # The image the site is deployed in holds server.py and static/ only, so build.py keeps a
    # copy of the validator in static/ (it is public anyway: theme authors can run it).
    import sys

    sys.path.insert(0, STATIC)
    import theme_schema
ALIASES = {"/beta": "/ios-beta/index.html"}
DB = os.environ.get("GARY_SITE_DB") or os.path.join(ROOT, "data", "beta.db")
PORT = int(os.environ.get("GARY_SITE_PORT", "3077"))
HOST = os.environ.get("GARY_SITE_HOST", "127.0.0.1")
# Solynex HQ reads and manages the sign-ups through /api/admin/* with this token.
ADMIN_TOKEN = os.environ.get("GARY_SITE_ADMIN_TOKEN", "")
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}$")
# the themes: where GitHub is (tests point these at a fake), and whether new ones wait for an admin
GITHUB_API = os.environ.get("GARY_SITE_GITHUB_API") or "https://api.github.com"
GITHUB_RAW = os.environ.get("GARY_SITE_GITHUB_RAW") or "https://raw.githubusercontent.com"
THEMES_REVIEW = os.environ.get("GARY_SITE_THEMES_REVIEW") == "1"
OWNER = re.compile(r"^[A-Za-z0-9-]{1,39}$")
REPO = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
FOLDER = re.compile(r"^[A-Za-z0-9._-]{1,60}$")
SHA = re.compile(r"^[0-9a-f]{40}$")
FILE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")  # a file of a package (the schema checks the same)
# all the files of one package together, and how many packages are read at once (each can hold
# 8 MB in memory while it is checked)
PACKAGE_SECONDS = 40
PACKAGE_SLOTS = threading.BoundedSemaphore(4)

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
    con.execute(
        """CREATE TABLE IF NOT EXISTS themes (
            id TEXT PRIMARY KEY,
            repo TEXT NOT NULL,
            path TEXT NOT NULL DEFAULT '',
            sha TEXT NOT NULL,
            name TEXT NOT NULL,
            author TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            version TEXT NOT NULL,
            theme TEXT NOT NULL,
            installs INTEGER NOT NULL DEFAULT 0,
            hidden INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        )"""
    )
    return con


def limited(ip: str, bucket: str = "beta", most: int = 5) -> bool:
    """At most `most` tries per address per 10 minutes (5 sign-ups, 5 theme submissions)."""
    now = time.time()
    key = f"{bucket}|{ip}"
    with _lock:
        recent = [t for t in _hits.get(key, []) if now - t < 600]
        if len(recent) >= most:
            _hits[key] = recent
            return True
        recent.append(now)
        _hits[key] = recent
        if len(_hits) > 5000:
            _hits.clear()
        return False


# ---------------------------------------------------------------- the theme marketplace

class ThemeError(Exception):
    """Something to tell the person who submitted: `status` is 400 or 502."""

    def __init__(self, message, status=400, errors=None):
        super().__init__(message)
        self.message, self.status, self.errors = message, status, errors or []


def parse_link(text: str) -> tuple[str, str, str]:
    """A pasted GitHub link or `owner/repo[/folder]` -> (owner, repo, folder).

    Only github.com is accepted, and only the three checked parts go on to be fetched: nothing
    the visitor typed is ever used as a URL. The branch in a /tree/ or /blob/ link is ignored,
    the head of the default branch is what gets listed.
    """
    s = text.strip() if isinstance(text, str) else ""
    bad = ThemeError("That is not a link to a GitHub repository. Use https://github.com/owner/repo.")
    if not s or len(s) > 300 or any(c.isspace() or ord(c) < 32 for c in s):
        raise bad
    try:
        if "://" in s:
            u = urlparse(s)
            if u.scheme != "https" or u.netloc.lower() not in ("github.com", "www.github.com"):
                raise ThemeError("Only github.com links work. Use https://github.com/owner/repo.")
            path = u.path
        else:
            path = s.split("?")[0].split("#")[0]
            if path.lower().startswith("github.com/"):
                path = path[len("github.com/"):]
    except ValueError:
        raise bad from None
    parts = path.strip("/").split("/")
    if len(parts) < 2:
        raise bad
    owner, repo, rest = parts[0], parts[1], parts[2:]
    if "://" in s and rest:
        if rest[0] not in ("tree", "blob") or len(rest) < 2:
            raise bad
        rest = rest[2:]  # the branch
    if rest and rest[-1] == theme_schema.FILE_NAME:
        rest = rest[:-1]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not OWNER.match(owner) or not REPO.match(repo) or repo in (".", ".."):
        raise bad
    if len(rest) > 4 or any(not FOLDER.match(f) or f in (".", "..") for f in rest):
        raise ThemeError("The folder in that link is not one a theme can live in.")
    if any(f != f.lower() for f in rest):
        # a theme's id is lower case, and a folder on GitHub is case sensitive: the id alone
        # must say where the file is, so the Gary apps can fetch it
        raise ThemeError("The folder's name must be in lower case. Rename it and paste the link again.")
    return owner, repo, "/".join(rest)


def theme_id(owner: str, repo: str, folder: str) -> str:
    return "/".join(p for p in (owner, repo, folder) if p).lower()


def github_get(base: str, path: str, limit: int, headers: dict, deadline: float | None = None) -> tuple[int, bytes]:
    """One GET, no redirects, 6 s a read, at most `limit` bytes of the body (and the `deadline`,
    a time.monotonic() value, when there is one). Only to the configured host."""
    u = urlparse(base)
    conn_class = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    slow = ThemeError("GitHub is too slow. Try again in a minute.", 502)
    conn = conn_class(u.hostname, u.port, timeout=6)
    try:
        conn.request("GET", u.path.rstrip("/") + path, headers={"User-Agent": "gary-site", **headers})
        r = conn.getresponse()
        parts, got = [], 0
        while got < limit:
            if deadline is not None and time.monotonic() > deadline:
                raise slow
            piece = r.read(min(65536, limit - got))
            if not piece:
                break
            parts.append(piece)
            got += len(piece)
        return r.status, b"".join(parts)
    except (OSError, http.client.HTTPException):
        raise ThemeError("GitHub did not answer. Try again in a minute.", 502) from None
    finally:
        conn.close()


def moved() -> ThemeError:
    return ThemeError("GitHub sent us somewhere else, and we do not follow that. If the repository moved, paste its new link.")


def problems(errors: list) -> ThemeError:
    n = len(errors)
    return ThemeError(
        f"The theme has {n} problem{'' if n == 1 else 's'}. Fix {'it' if n == 1 else 'them'} and paste the link again.",
        errors=errors,
    )


def fetch_files(owner: str, repo: str, sha: str, folder: str, theme: dict, data: dict) -> None:
    """Read the stylesheet and the pictures a valid theme lists, from the same folder at the same
    commit, and check them with the validator (`validate_package`). Nothing is kept: the files
    live in memory while they are checked. Raises ThemeError with a line for each problem."""
    names = theme_schema.package_files(theme)
    if not names:
        return
    errors: list[str] = []
    files: dict[str, bytes] = {}
    deadline = time.monotonic() + PACKAGE_SECONDS
    total = 0
    with PACKAGE_SLOTS:
        for name in names:
            if not FILE.match(name):  # the validator has checked this; it is the last thing before a URL
                raise ThemeError("The theme lists a file name that cannot be fetched.")
            is_css = name == theme["css"]
            cap = theme_schema.CSS_MAX_BYTES if is_css else theme_schema.ASSET_MAX_BYTES
            where = "/".join(p for p in (owner, repo, sha, folder, name) if p)
            status, body = github_get(GITHUB_RAW, "/" + where, cap + 1, {}, deadline)
            if status in (301, 302, 307, 308):
                raise moved()
            if status == 404:
                errors.append(f"{name}: the theme lists it, but the repository has no such file")
            elif status != 200:
                raise ThemeError("GitHub did not answer as expected. Try again in a minute.", 502)
            elif len(body) > cap:
                errors.append(f"{name}: larger than {cap // 1024} KB" if is_css else f"{name}: larger than {cap // (1024 * 1024)} MB")
            else:
                files[name] = body
                if not is_css:
                    total += len(body)
                if total > theme_schema.ASSETS_MAX_TOTAL:
                    break  # enough: the check below says so, and nothing more is read
    # one check for what was read, the same code the Gary daemon runs when it installs. A file that
    # was missing or too big is already in `errors`, and the ones after a break were never asked for.
    _, found = theme_schema.validate_package(data, files)
    told = {e.split(":")[0] for e in errors}
    for e in found:
        if e.endswith(": the file is not there") and (e.split(":")[0] in told or total > theme_schema.ASSETS_MAX_TOTAL):
            continue
        errors.append(e)
    if errors:
        raise problems(errors)


def fetch_theme(owner: str, repo: str, folder: str) -> tuple[str, dict]:
    """The commit at the head of the default branch and the validated theme in it, with the
    stylesheet and pictures it lists checked too."""
    headers = {"Accept": "application/vnd.github.sha"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    status, body = github_get(GITHUB_API, f"/repos/{owner}/{repo}/commits/HEAD", 100, headers)
    if status in (301, 302, 307, 308):
        raise moved()
    if status in (404, 422):
        raise ThemeError("GitHub has no public repository with that name.")
    if status == 409:
        raise ThemeError("That repository is empty.")
    sha = body.decode("ascii", "replace").strip().lower()
    if status != 200 or not SHA.match(sha):
        raise ThemeError("GitHub did not answer as expected. Try again in a minute.", 502)

    where = "/".join(p for p in (owner, repo, sha, folder, theme_schema.FILE_NAME) if p)
    status, body = github_get(GITHUB_RAW, "/" + where, theme_schema.MAX_BYTES + 1, {})
    if status in (301, 302, 307, 308):
        raise moved()
    if status == 404:
        place = f"the folder {folder}" if folder else "the top of the repository"
        raise ThemeError(f"There is no {theme_schema.FILE_NAME} in {place}.")
    if status != 200:
        raise ThemeError("GitHub did not answer as expected. Try again in a minute.", 502)
    if len(body) > theme_schema.MAX_BYTES:
        raise ThemeError(f"{theme_schema.FILE_NAME} is bigger than {theme_schema.MAX_BYTES // 1024} kB.")
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):  # UnicodeDecodeError is a ValueError
        raise ThemeError(f"{theme_schema.FILE_NAME} is not valid JSON.") from None
    theme, errors = theme_schema.validate(data)  # a bad file costs no other request
    if theme is None:
        raise problems(errors)
    fetch_files(owner, repo, sha, folder, theme, data)
    return sha, theme


THEME_COLUMNS = "id, repo, path, sha, name, author, description, version, theme, installs, hidden, created_at, updated_at"


def theme_row(row, admin: bool = False) -> dict:
    id_, repo, path, sha, name, author, description, version, theme, installs, hidden, created, updated = row
    url = f"https://github.com/{repo}" + (f"/tree/{sha}/{path}" if path else "")
    # where the theme's pictures are, at the commit that was checked (the browser loads them from
    # there; this site never holds them). Always ends with a slash.
    files_url = f"{GITHUB_RAW.rstrip('/')}/{repo}/{sha}/" + (path + "/" if path else "")
    out = {
        "id": id_, "repo": repo, "path": path, "sha": sha, "url": url, "files_url": files_url, "name": name,
        "author": author, "description": description, "version": version,
        "theme": json.loads(theme), "installs": installs, "created_at": created, "updated_at": updated,
    }
    if admin:
        out["hidden"] = bool(hidden)
    return out


def themes_list(q: str, sort: str, limit: int, offset: int) -> dict:
    where, args = "hidden = 0", {}
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where += " AND (name LIKE :q ESCAPE '\\' OR author LIKE :q ESCAPE '\\' OR description LIKE :q ESCAPE '\\')"
        args = {"q": like}
    order = "installs DESC, created_at DESC, rowid DESC" if sort == "top" else "created_at DESC, rowid DESC"
    con = db()
    try:
        total = con.execute(f"SELECT COUNT(*) FROM themes WHERE {where}", args).fetchone()[0]
        rows = con.execute(
            f"SELECT {THEME_COLUMNS} FROM themes WHERE {where} ORDER BY {order} LIMIT {int(limit)} OFFSET {int(offset)}", args
        ).fetchall()
    finally:
        con.close()
    return {"themes": [theme_row(r) for r in rows], "total": total}


def themes_all() -> list[dict]:
    con = db()
    try:
        rows = con.execute(f"SELECT {THEME_COLUMNS} FROM themes ORDER BY created_at DESC, rowid DESC").fetchall()
    finally:
        con.close()
    return [theme_row(r, admin=True) for r in rows]


def themes_store(tid, owner, repo, folder, sha, theme) -> tuple[dict, bool, bool]:
    """Insert or update. Returns (the stored theme, was it new, did the commit change)."""
    now = int(time.time())
    with _lock:
        con = db()
        try:
            with con:
                old = con.execute("SELECT sha FROM themes WHERE id = ?", (tid,)).fetchone()
                if old is None:
                    con.execute(
                        "INSERT INTO themes (id, repo, path, sha, name, author, description, version, theme, hidden, created_at, updated_at)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (tid, f"{owner}/{repo}".lower(), folder, sha, theme["name"], theme["author"], theme["description"],
                         theme["version"], json.dumps(theme), 1 if THEMES_REVIEW else 0, now, now),
                    )
                elif old[0] != sha:
                    con.execute(
                        "UPDATE themes SET path=?, sha=?, name=?, author=?, description=?, version=?, theme=?, updated_at=? WHERE id=?",
                        (folder, sha, theme["name"], theme["author"], theme["description"], theme["version"],
                         json.dumps(theme), now, tid),
                    )
            row = con.execute(f"SELECT {THEME_COLUMNS} FROM themes WHERE id = ?", (tid,)).fetchone()
        finally:
            con.close()
    return theme_row(row), old is None, old is not None and old[0] != sha


class H(BaseHTTPRequestHandler):
    server_version = "gary-site"
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype, cache="no-cache", extra=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        for k, v in extra:
            self.send_header(k, v)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        # the demo's artifact pages open in a sandboxed frame inside the demo itself
        same = self.path.startswith("/demo/raw/")
        self.send_header("X-Frame-Options", "SAMEORIGIN" if same else "DENY")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, code, obj, cache="no-cache", extra=()):
        self.send(code, json.dumps(obj).encode(), "application/json", cache, extra)

    def no_content(self, extra=()):
        self.send_response(204)  # no body, and so no Content-Length
        self.send_header("Cache-Control", "no-cache")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()

    def body_json(self, most=4096):
        """The request body as a JSON object, or None after answering with the error."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n < 0 or n > most:
                self.close_connection = True  # the body is left unread
                self.json(413 if n > most else 400, {"error": "too long" if n > most else "bad request"})
                return None
            data = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, TypeError, RecursionError):
            self.json(400, {"error": "bad request"})
            return None
        if not isinstance(data, dict):
            self.json(400, {"error": "bad request"})
            return None
        return data

    def client_ip(self):
        return self.headers.get("CF-Connecting-IP") or self.client_address[0]

    def themes_get(self):
        qs = parse_qs(urlparse(self.path).query)

        def one(key, default=""):
            return (qs.get(key) or [default])[0]

        def number(key, default, low, high):
            try:
                return min(max(int(one(key)), low), high)
            except ValueError:
                return default

        out = themes_list(one("q").strip()[:100], "top" if one("sort") == "top" else "new",
                          number("limit", 60, 1, 100), number("offset", 0, 0, 1_000_000))
        return self.json(200, out, "public, max-age=60", (("Access-Control-Allow-Origin", "*"),))

    def themes_submit(self):
        data = self.body_json()
        if data is None:
            return
        if str(data.get("website") or "").strip():  # a bot filled the hidden field
            return self.json(200, {"ok": True})
        try:
            owner, repo, folder = parse_link(data.get("url"))
            if limited(self.client_ip(), "themes", 5):
                return self.json(429, {"error": "Too many tries. Wait a few minutes.", "errors": []})
            sha, theme = fetch_theme(owner, repo, folder)
        except ThemeError as e:
            return self.json(e.status, {"error": e.message, "errors": e.errors})
        stored, new, changed = themes_store(theme_id(owner, repo, folder), owner, repo, folder, sha, theme)
        if new:
            return self.json(201, {"theme": stored})
        return self.json(200, {"theme": stored, "updated": changed})

    def themes_installed(self):
        cors = (("Access-Control-Allow-Origin", "*"),)
        data = self.body_json()
        if data is None:
            return
        tid = str(data.get("id") or "").strip().lower()[:300]
        if tid and not limited(self.client_ip(), "installed", 30):
            with _lock:
                con = db()
                try:
                    with con:
                        con.execute("UPDATE themes SET installs = installs + 1 WHERE id = ?", (tid,))
                finally:
                    con.close()
        return self.no_content(cors)

    def themes_admin_change(self):
        data = self.body_json()
        if data is None:
            return
        tid, action = str(data.get("id") or "").strip().lower(), str(data.get("action") or "")
        if action not in ("hide", "show", "delete"):
            return self.json(400, {"error": "unknown action"})
        with _lock:
            con = db()
            try:
                with con:
                    if action == "delete":
                        cur = con.execute("DELETE FROM themes WHERE id = ?", (tid,))
                    else:
                        cur = con.execute("UPDATE themes SET hidden = ? WHERE id = ?", (1 if action == "hide" else 0, tid))
            finally:
                con.close()
        if cur.rowcount == 0:
            return self.json(404, {"error": "no such theme"})
        return self.json(200, {"themes": themes_all()})

    def do_OPTIONS(self):
        # the apps may call the install counter from a web view
        if urlparse(self.path).path == "/api/themes/installed":
            return self.no_content((
                ("Access-Control-Allow-Origin", "*"),
                ("Access-Control-Allow-Methods", "POST, OPTIONS"),
                ("Access-Control-Allow-Headers", "Content-Type"),
                ("Access-Control-Max-Age", "86400"),
            ))
        return self.json(404, {"error": "not found"})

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
        if path == "/api/themes":
            return self.themes_submit()
        if path == "/api/themes/installed":
            return self.themes_installed()
        if path == "/api/admin/themes":
            return self.themes_admin_change() if self.admin_ok() else self.json(401, {"error": "unauthorized"})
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
        if path == "/api/themes":
            return self.themes_get()
        if path == "/api/admin/themes":
            return self.json(200, {"themes": themes_all()}) if self.admin_ok() else self.json(401, {"error": "unauthorized"})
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
