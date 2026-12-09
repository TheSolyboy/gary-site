"""A tiny stand-in for GitHub's API and raw host, for the tests and for examples/seed runs.

    gh = FakeGitHub(port)
    gh.add("sol/teal-night", theme_dict)               # the file at the top of the repo
    gh.add("sol/pack", theme_dict, folder="themes/a")  # a file in a folder
    gh.repos["sol/pack"]["commit_status"] = 302       # make it misbehave

It answers the two requests the site makes, and records every request in `gh.log`.
"""

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def fake_sha(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()


class FakeGitHub:
    def __init__(self, port: int):
        self.repos: dict[str, dict] = {}
        self.log: list[tuple[str, dict]] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def reply(self, status, body=b"", headers=()):
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                for k, v in headers:
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                fake.log.append((self.path, dict(self.headers)))
                parts = self.path.lstrip("/").split("/")
                if parts[0] == "elsewhere":  # where the redirects point: must never be asked
                    return self.reply(200, b"{}")
                if parts[0] == "repos" and len(parts) == 5 and parts[3:] == ["commits", "HEAD"]:
                    repo = fake.repos.get(f"{parts[1]}/{parts[2]}".lower())
                    if repo is None:
                        return self.reply(404, b'{"message":"Not Found"}')
                    if repo.get("commit_status", 200) != 200:
                        return self.reply(repo["commit_status"], b"", [("Location", "/elsewhere/commit")])
                    return self.reply(200, repo["sha"].encode(), [("Content-Type", "text/plain")])
                if len(parts) >= 4 and parts[0] != "repos":
                    repo = fake.repos.get(f"{parts[0]}/{parts[1]}".lower())
                    if repo is None or parts[-1] != "gary-theme.json":
                        return self.reply(404, b"404: Not Found")
                    if repo.get("raw_status", 200) != 200:
                        return self.reply(repo["raw_status"], b"", [("Location", "/elsewhere/raw")])
                    body = repo["files"].get((parts[2], "/".join(parts[3:-1])))
                    if body is None:
                        return self.reply(404, b"404: Not Found")
                    return self.reply(200, body)
                return self.reply(404, b"")

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def add(self, repo: str, theme, folder: str = "", raw: bytes | None = None, sha: str | None = None):
        """Put a theme (a dict, or `raw` bytes) in `repo` and make that the new head commit."""
        body = raw if raw is not None else json.dumps(theme).encode()
        entry = self.repos.setdefault(repo.lower(), {"files": {}})
        old = entry.get("sha")
        entry["sha"] = sha or fake_sha(repo + folder + body.decode("utf-8", "replace") + str(len(entry["files"])))
        for (at, where), kept in list(entry["files"].items()):  # a new commit keeps the other files
            if at == old:
                entry["files"][(entry["sha"], where)] = kept
        entry["files"][(entry["sha"], folder)] = body
        return entry["sha"]

    def requests(self) -> list[str]:
        return [p for p, _ in self.log]
