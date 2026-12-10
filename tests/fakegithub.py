"""A tiny stand-in for GitHub's API and raw host, for the tests and for local runs of the site.

    gh = FakeGitHub(port)
    gh.add("sol/teal-night", theme_dict)               # the file at the top of the repo
    gh.add("sol/pack", theme_dict, folder="themes/a")  # a file in a folder
    gh.add("sol/dusk", theme_dict, files={"theme.css": b"...", "bg.png": png_bytes})  # a package
    gh.repos["sol/pack"]["commit_status"] = 302       # make it misbehave
    gh.repos["sol/dusk"]["file_status"] = {"bg.png": 404}  # one file of a repo misbehaves
    gh.repos["sol/dusk"]["drip"] = {"bg.png": 0.2}    # one file arrives slowly (seconds per kB)

It answers what the site asks for (the commit at HEAD, and a file at a commit: gary-theme.json or
one of the files the theme lists) and records every request in `gh.log`.

    python3 tests/fakegithub.py --port 3189 --examples examples

serves every folder of examples/ as the repo thesolyboy/gary-site, folder examples/<name>, which
is where the real links of examples/seed.py point. Used to run the site locally with the
examples in it (`python3 examples/seed.py --site http://127.0.0.1:3179 --spread`).
"""

import argparse
import hashlib
import json
import pathlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

JSON_NAME = "gary-theme.json"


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

            def reply(self, status, body=b"", headers=(), drip=0.0):
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                for k, v in headers:
                    self.send_header(k, v)
                self.end_headers()
                try:
                    if drip:
                        for i in range(0, len(body), 1024):
                            self.wfile.write(body[i : i + 1024])
                            self.wfile.flush()
                            time.sleep(drip)
                    else:
                        self.wfile.write(body)
                except OSError:  # the site gave up, which is what a test of a slow file wants
                    pass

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
                    if repo is None:
                        return self.reply(404, b"404: Not Found")
                    name = parts[-1]
                    status = repo.get("file_status", {}).get(name) or repo.get("raw_status", 200)
                    if status != 200:
                        return self.reply(status, b"", [("Location", "/elsewhere/raw")])
                    body = repo["files"].get((parts[2], "/".join(parts[3:-1]), name))
                    if body is None:
                        return self.reply(404, b"404: Not Found")
                    return self.reply(200, body, drip=repo.get("drip", {}).get(name, 0.0))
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

    def add(
        self,
        repo: str,
        theme,
        folder: str = "",
        raw: bytes | None = None,
        sha: str | None = None,
        files: dict[str, bytes] | None = None,
    ):
        """Put a theme (a dict, or `raw` bytes) in `repo`, with `files` next to it, and make that
        the new head commit. A new commit keeps the files of every other folder; this folder is
        replaced by what is given."""
        body = raw if raw is not None else json.dumps(theme).encode()
        entry = self.repos.setdefault(repo.lower(), {"files": {}})
        old = entry.get("sha")
        extra = "".join(f"{k}{len(v)}" for k, v in sorted((files or {}).items()))
        entry["sha"] = sha or fake_sha(repo + folder + body.decode("utf-8", "replace") + extra + str(len(entry["files"])))
        for (at, where, name), kept in list(entry["files"].items()):
            if at == old and where != folder:
                entry["files"][(entry["sha"], where, name)] = kept
        entry["files"][(entry["sha"], folder, JSON_NAME)] = body
        for name, data in (files or {}).items():
            entry["files"][(entry["sha"], folder, name)] = data
        return entry["sha"]

    def requests(self) -> list[str]:
        return [p for p, _ in self.log]


def load_examples(gh: FakeGitHub, examples: pathlib.Path, repo: str = "thesolyboy/gary-site") -> None:
    """Every folder of `examples` (one with a gary-theme.json) as a folder of `repo`, one commit."""
    entry = gh.repos.setdefault(repo, {"files": {}})
    entry["sha"] = fake_sha(repo + "examples")
    for folder in sorted(p for p in examples.iterdir() if (p / JSON_NAME).is_file()):
        for f in sorted(p for p in folder.iterdir() if p.is_file()):
            entry["files"][(entry["sha"], f"{examples.name}/{folder.name}", f.name)] = f.read_bytes()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=3189)
    ap.add_argument("--examples", type=pathlib.Path, default=pathlib.Path(__file__).parent.parent / "examples")
    args = ap.parse_args()
    server = FakeGitHub(args.port)
    load_examples(server, args.examples)
    server.start()
    print(f"fake GitHub on 127.0.0.1:{args.port}, serving {args.examples}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        server.stop()
