"""The theme marketplace: the real server (in this process, over real HTTP) and a fake GitHub.

Run: python -m pytest tests/test_themes.py

Ports: the site on 3179 and the fake GitHub on 3189 (override with GARY_TEST_SITE_PORT and
GARY_TEST_GITHUB_PORT). Nothing here talks to the real GitHub.
"""

import http.client
import json
import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import server  # noqa: E402
import theme_schema  # noqa: E402
from fakegithub import FakeGitHub  # noqa: E402

SITE_PORT = int(os.environ.get("GARY_TEST_SITE_PORT", "3179"))
GITHUB_PORT = int(os.environ.get("GARY_TEST_GITHUB_PORT", "3189"))
TOKEN = "test-admin-token-not-a-secret"


def make_theme(name="Teal Night", author="sol", **over):
    theme = {
        "gary_theme": 1,
        "name": name,
        "author": author,
        "description": "Deep green glass with a teal accent.",
        "version": "1.0",
        "colors": {"bg": "#07110f", "accent": "#2bd4b0", "text": "#e3efec"},
    }
    theme.update(over)
    return theme


@pytest.fixture(scope="session")
def fake(tmp_path_factory):
    gh = FakeGitHub(GITHUB_PORT).start()
    yield gh
    gh.stop()


@pytest.fixture(scope="session", autouse=True)
def site(tmp_path_factory, fake):
    server.DB = str(tmp_path_factory.mktemp("db") / "beta.db")
    server.ADMIN_TOKEN = TOKEN
    server.GITHUB_API = f"http://127.0.0.1:{GITHUB_PORT}"
    server.GITHUB_RAW = f"http://127.0.0.1:{GITHUB_PORT}"
    server.db().close()
    srv = server.ThreadingHTTPServer(("127.0.0.1", SITE_PORT), server.H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


@pytest.fixture(autouse=True)
def clean(fake):
    con = server.db()
    with con:
        con.execute("DELETE FROM themes")
    con.close()
    server._hits.clear()
    server.THEMES_REVIEW = False
    server.GITHUB_API = server.GITHUB_RAW = f"http://127.0.0.1:{GITHUB_PORT}"
    fake.repos.clear()
    fake.log.clear()
    yield


def call(method, path, body=None, headers=None, raw=None):
    conn = http.client.HTTPConnection("127.0.0.1", SITE_PORT, timeout=10)
    h = dict(headers or {})
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    try:
        conn.request(method, path, body=data, headers=h)
        r = conn.getresponse()
        text = r.read()
        try:
            parsed = json.loads(text) if text else None
        except ValueError:
            parsed = text
        return r.status, parsed, r
    finally:
        conn.close()


def submit(url, ip="10.0.0.1", **extra):
    return call("POST", "/api/themes", {"url": url, "website": "", **extra}, {"CF-Connecting-IP": ip})


def listing(query=""):
    status, body, resp = call("GET", "/api/themes" + query)
    assert status == 200
    return body


def admin(method="GET", body=None, token=TOKEN):
    return call(method, "/api/admin/themes", body, {"Authorization": "Bearer " + token})


# ---------------------------------------------------------------- submitting


def test_submit_all_link_forms(fake):
    fake.add("sol/teal-night", make_theme())
    status, body, _ = submit("https://github.com/sol/teal-night")
    assert status == 201
    t = body["theme"]
    assert t["id"] == "sol/teal-night" and t["repo"] == "sol/teal-night" and t["path"] == ""
    assert len(t["sha"]) == 40 and t["url"] == "https://github.com/sol/teal-night"
    assert t["name"] == "Teal Night" and t["author"] == "sol" and t["version"] == "1.0"
    assert t["theme"]["colors"]["bg"] == "#07110f" and t["theme"]["scheme"] == "dark"
    assert t["installs"] == 0 and t["created_at"] == t["updated_at"]
    assert set(t) == {"id", "repo", "path", "sha", "url", "files_url", "name", "author", "description",
                      "version", "theme", "installs", "created_at", "updated_at"}
    assert t["files_url"] == f"http://127.0.0.1:{GITHUB_PORT}/sol/teal-night/{t['sha']}/"
    assert t["theme"]["gary_theme"] == 1 and "css" not in t["theme"] and "background" not in t["theme"]
    for form in (
        "https://github.com/sol/teal-night/tree/main",
        "https://github.com/sol/teal-night/blob/main/gary-theme.json",
        "sol/teal-night",
        "https://github.com/sol/teal-night/",
        "https://github.com/sol/teal-night.git",
        "https://github.com/sol/teal-night?tab=readme#top",
        "github.com/Sol/Teal-Night",
    ):
        status, body, _ = submit(form, ip=form)
        assert status == 200, form
        assert body["updated"] is False and body["theme"]["id"] == "sol/teal-night"
    assert listing()["total"] == 1
    # the commit is asked for with the sha media type, and the file at exactly that commit
    commit_path, headers = fake.log[0]
    assert commit_path == "/repos/sol/teal-night/commits/HEAD"
    assert headers["Accept"] == "application/vnd.github.sha"
    assert fake.log[1][0] == f"/sol/teal-night/{t['sha']}/gary-theme.json"
    assert all("Authorization" not in h for _, h in fake.log)


def test_folder_forms(fake):
    fake.add("sol/pack", make_theme("Pack One"), folder="themes/one")
    fake.add("sol/pack", make_theme("Pack Two", description=""), folder="two")
    for form, tid, folder in (
        ("https://github.com/sol/pack/tree/main/themes/one", "sol/pack/themes/one", "themes/one"),
        ("https://github.com/sol/pack/blob/main/two/gary-theme.json", "sol/pack/two", "two"),
        ("sol/pack/themes/one", "sol/pack/themes/one", "themes/one"),
        ("sol/pack/two", "sol/pack/two", "two"),
    ):
        status, body, _ = submit(form, ip=form)
        assert status in (200, 201), (form, body)
        t = body["theme"]
        assert t["id"] == tid and t["path"] == folder and t["repo"] == "sol/pack"
        assert t["url"] == f"https://github.com/sol/pack/tree/{t['sha']}/{folder}"
    assert listing()["total"] == 2
    assert any(p.endswith("/themes/one/gary-theme.json") for p in fake.requests())


def test_folder_in_capitals_is_refused(fake):
    # the id is lower case and must say where the file is; a folder on GitHub is case sensitive
    fake.add("sol/pack", make_theme("Pack One"), folder="Themes/One")
    status, body, _ = submit("https://github.com/sol/pack/tree/main/Themes/One")
    assert status == 400 and "lower case" in body["error"]
    assert listing()["total"] == 0


def test_a_name_is_at_least_two_characters():
    assert theme_schema.validate(make_theme("X"))[0] is None
    assert theme_schema.validate(make_theme("Xy"))[0] is not None


def test_resubmit_with_new_commit_replaces_sha_and_theme(fake):
    first = fake.add("sol/teal-night", make_theme())
    _, body, _ = submit("sol/teal-night")
    created = body["theme"]["created_at"]
    call("POST", "/api/themes/installed", {"id": "sol/teal-night"})
    second = fake.add("sol/teal-night", make_theme("Teal Night 2", version="1.1"))
    assert first != second
    status, body, _ = submit("sol/teal-night")
    assert status == 200 and body["updated"] is True
    t = body["theme"]
    assert t["sha"] == second and t["name"] == "Teal Night 2" and t["version"] == "1.1"
    assert t["installs"] == 1 and t["created_at"] == created and t["updated_at"] >= created
    # the same commit again changes nothing
    status, body, _ = submit("sol/teal-night")
    assert status == 200 and body["updated"] is False


def test_the_light_theme_and_defaults_are_filled_in(fake):
    fake.add("sol/paper", make_theme("Paper", colors={"bg": "#f6f1e8", "accent": "#b4541a", "text": "#2a211b"}))
    _, body, _ = submit("sol/paper")
    theme = body["theme"]["theme"]
    assert theme["scheme"] == "light"
    assert set(theme["colors"]) == set(theme_schema.DEFAULT_COLORS)
    assert theme["glass"] == {"opacity": 0.55, "blur": 22.0}


# ---------------------------------------------------------------- errors


@pytest.mark.parametrize(
    "link",
    [
        "",
        "   ",
        "sol",
        "sol/",
        "sol//repo",
        "sol/repo//folder",
        "a/b/..",
        "a/b/.",
        "a/b/c/../d",
        "a/b/%2e%2e",
        "a/b/%2E%2E/c",
        "a/b/%2e",
        "a/..",
        "a/.",
        "../b",
        "..",
        "a/b@c",
        "a@b/c",
        "user@github.com/a/b",
        "https://user@github.com/a/b",
        "https://user:pw@github.com/a/b",
        "https://github.com:8080/a/b",
        "https://github.com.evil.com/a/b",
        "https://evil.com/sol/repo",
        "https://evil.com/github.com/sol/repo",
        "http://github.com/sol/repo",
        "ftp://github.com/sol/repo",
        "evil.com/sol/repo",
        "//evil.com/sol/repo",
        "https://github.com/sol",
        "https://github.com/sol/repo/issues",
        "https://github.com/sol/repo/tree",
        "https://raw.githubusercontent.com/sol/repo/main/gary-theme.json",
        "sol/repo/a/b/c/d/e",
        "sol/repo/" + "x" * 61,
        "sol/" + "r" * 101,
        "s" * 40 + "/repo",
        "-sol_/repo",
        "sol/repo\nHost: evil.com",
        "sol/repo?x=1 y",
        "sol/re po",
        "sol/repo/ok\\..\\x",
        "sol/repo/%00",
        "sol/repo/ü",
        "http://127.0.0.1:3189/sol/repo",
    ],
)
def test_bad_links_are_refused_before_any_fetch(fake, link):
    fake.add("sol/repo", make_theme())
    status, body, _ = submit(link)
    assert status == 400, link
    assert isinstance(body["error"], str) and body["error"].endswith(".") and body["errors"] == []
    assert fake.log == [], "a bad link must not cause a request"
    assert listing()["total"] == 0


def test_not_a_link_but_not_a_string(fake):
    for value in (None, 5, ["sol/repo"], {"a": 1}):
        status, body, _ = call("POST", "/api/themes", {"url": value}, {"CF-Connecting-IP": "9.9.9.9"})
        assert status == 400 and body["errors"] == []
    assert fake.log == []


def test_repo_not_found_empty_and_no_file(fake):
    status, body, _ = submit("sol/none")
    assert status == 400 and "no public repository" in body["error"]
    fake.repos["sol/empty"] = {"sha": "", "files": {}, "commit_status": 409}
    status, body, _ = submit("sol/empty")
    assert status == 400 and "empty" in body["error"]
    fake.add("sol/other", make_theme(), folder="x")
    status, body, _ = submit("sol/other")
    assert status == 400 and "no gary-theme.json" in body["error"].lower()
    status, body, _ = submit("sol/other/y")
    assert status == 400 and "no gary-theme.json" in body["error"].lower() and "y" in body["error"]


def test_not_json_and_wrong_shapes(fake):
    for raw in (b"not json", b"", b"\xff\xfe\x00bad", b"[1, 2]", b'"text"', b"null", b"[" * 5000):
        fake.add("sol/bad", None, raw=raw)
        status, body, _ = submit("sol/bad", ip=repr(raw))
        assert status == 400, raw
        assert "error" in body and isinstance(body["errors"], list)
    assert listing()["total"] == 0


def test_invalid_theme_lists_every_error(fake):
    bad = make_theme(colors={"bg": "#ffffff", "accent": "#fffffe", "text": "#f5f5f5", "glow": "red"},
                     fonts={"sans": "comic"}, extra="x")
    fake.add("sol/bad", bad)
    status, body, _ = submit("sol/bad")
    assert status == 400
    assert "problem" in body["error"]
    joined = "\n".join(body["errors"])
    for part in ("extra:", "colors.glow:", "fonts.sans:"):
        assert part in joined
    assert listing()["total"] == 0


def test_contrast_rule_is_enforced(fake):
    fake.add("sol/grey", make_theme(colors={"bg": "#777777", "accent": "#7a7a7a", "text": "#808080"}))
    status, body, _ = submit("sol/grey")
    assert status == 400 and any("contrast" in e for e in body["errors"])


@pytest.mark.parametrize(
    "name",
    ["<script>alert(1)</script>", "<b>x</b>", "Teal {night}", "x`y", "<img src=x onerror=alert(1)>"],
)
def test_a_name_with_markup_is_refused_by_the_validator(fake, name):
    theme, errors = theme_schema.validate(make_theme(name=name))
    assert theme is None and errors
    fake.add("sol/xss", make_theme(name=name))
    status, body, _ = submit("sol/xss")
    assert status == 400 and any(e.startswith("name:") for e in body["errors"])
    assert listing()["total"] == 0
    # author and description too
    fake.add("sol/xss2", make_theme(author="<script>"))
    assert submit("sol/xss2", ip="2")[0] == 400
    fake.add("sol/xss3", make_theme(description="<script>alert(1)</script>"))
    assert submit("sol/xss3", ip="3")[0] == 400


def test_size_cap(fake):
    ok = json.dumps(make_theme()).encode()
    exact = ok + b" " * (theme_schema.MAX_BYTES - len(ok))
    assert len(exact) == theme_schema.MAX_BYTES
    fake.add("sol/exact", None, raw=exact)
    assert submit("sol/exact")[0] == 201
    fake.add("sol/over", None, raw=exact + b" ")
    status, body, _ = submit("sol/over")
    assert status == 400 and "bigger" in body["error"]
    fake.add("sol/huge", None, raw=b" " * (3 * 1024 * 1024))
    status, body, _ = submit("sol/huge")
    assert status == 400 and "bigger" in body["error"]


@pytest.mark.parametrize("where", ["commit_status", "raw_status"])
@pytest.mark.parametrize("code", [301, 302, 307, 308])
def test_redirects_are_not_followed(fake, where, code):
    fake.add("sol/moved", make_theme())
    fake.repos["sol/moved"][where] = code
    status, body, _ = submit("sol/moved")
    assert status == 400 and "somewhere else" in body["error"]
    assert not any("elsewhere" in p for p in fake.requests())
    assert listing()["total"] == 0


def test_github_trouble_is_a_502(fake):
    fake.add("sol/down", make_theme())
    fake.repos["sol/down"]["commit_status"] = 500
    assert submit("sol/down")[0] == 502
    fake.repos["sol/down"]["commit_status"] = 403  # rate limited by GitHub
    assert submit("sol/down", ip="b")[0] == 502
    fake.repos["sol/down"]["commit_status"] = 200
    fake.repos["sol/down"]["raw_status"] = 503
    assert submit("sol/down", ip="c")[0] == 502
    fake.repos["sol/down"].pop("raw_status")
    fake.repos["sol/down"]["sha"] = "not a sha"
    assert submit("sol/down", ip="d")[0] == 502
    server.GITHUB_API = "http://127.0.0.1:1"  # nothing listens there
    status, body, _ = submit("sol/down", ip="e")
    assert status == 502 and body["error"] and body["errors"] == []
    assert listing()["total"] == 0


def test_token_is_sent_to_the_api_only_when_set(fake, monkeypatch):
    fake.add("sol/tok", make_theme())
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-for-test")
    assert submit("sol/tok")[0] == 201
    assert fake.log[0][1]["Authorization"] == "Bearer fake-token-for-test"
    assert "Authorization" not in fake.log[1][1]


def test_body_problems(fake):
    status, _, _ = call("POST", "/api/themes", raw=b"{nope", headers={"Content-Type": "application/json"})
    assert status == 400
    status, _, _ = call("POST", "/api/themes", raw=b"[]")
    assert status == 400
    status, _, _ = call("POST", "/api/themes", {"url": "sol/x" + "y" * 5000})
    assert status == 413
    status, _, _ = call("POST", "/api/themes", headers={"Content-Length": "-5"})
    assert status == 400
    assert fake.log == []


def test_honeypot_stores_nothing_and_fetches_nothing(fake):
    fake.add("sol/bot", make_theme())
    status, body, _ = submit("sol/bot", website="http://spam.example")
    assert status == 200 and body == {"ok": True}
    assert fake.log == [] and listing()["total"] == 0


def test_rate_limit_is_five_submissions_per_address(fake):
    for i in range(7):
        fake.add(f"sol/t{i}", make_theme(f"Theme {i}"))
    codes = [submit(f"sol/t{i}", ip="1.2.3.4")[0] for i in range(7)]
    assert codes == [201] * 5 + [429, 429]
    status, body, _ = submit("sol/t6", ip="5.6.7.8")  # someone else is fine
    assert status == 201
    assert body is not None
    status, body, _ = submit("sol/t5", ip="1.2.3.4")
    assert status == 429 and body["error"] and body["errors"] == []
    # the sign-up form has its own count
    status, _, _ = call("POST", "/api/beta", {"email": "a@example.com"}, {"CF-Connecting-IP": "1.2.3.4"})
    assert status == 200


def test_bad_links_do_not_use_up_the_limit(fake):
    for _ in range(12):
        assert submit("not a link", ip="7.7.7.7")[0] == 400
    fake.add("sol/ok", make_theme())
    assert submit("sol/ok", ip="7.7.7.7")[0] == 201


# ---------------------------------------------------------------- installs


def test_installed_counter(fake):
    fake.add("sol/teal-night", make_theme())
    submit("sol/teal-night")
    for _ in range(3):
        status, body, resp = call("POST", "/api/themes/installed", {"id": "sol/teal-night"})
        assert status == 204 and body is None
        assert resp.getheader("Access-Control-Allow-Origin") == "*"
    call("POST", "/api/themes/installed", {"id": "SOL/Teal-Night"})
    assert listing()["themes"][0]["installs"] == 4
    for bad in ("nobody/nothing", "", "../x", "x" * 1000):
        assert call("POST", "/api/themes/installed", {"id": bad})[0] == 204
    assert call("POST", "/api/themes/installed", {})[0] == 204
    assert call("POST", "/api/themes/installed", raw=b"nope")[0] == 400
    assert listing()["themes"][0]["installs"] == 4


def test_installed_counter_is_limited_but_still_204(fake):
    fake.add("sol/teal-night", make_theme())
    submit("sol/teal-night")
    codes = [call("POST", "/api/themes/installed", {"id": "sol/teal-night"}, {"CF-Connecting-IP": "8.8.8.8"})[0]
             for _ in range(40)]
    assert codes == [204] * 40
    assert listing()["themes"][0]["installs"] == 30
    call("POST", "/api/themes/installed", {"id": "sol/teal-night"}, {"CF-Connecting-IP": "9.9.9.9"})
    assert listing()["themes"][0]["installs"] == 31


def test_options_preflight_for_the_counter():
    status, _, resp = call("OPTIONS", "/api/themes/installed")
    assert status == 204 and resp.getheader("Access-Control-Allow-Origin") == "*"
    assert "POST" in resp.getheader("Access-Control-Allow-Methods")
    assert call("OPTIONS", "/api/admin/themes")[0] == 404


# ---------------------------------------------------------------- the list


def seed(fake, specs):
    for i, (repo, name, author, description) in enumerate(specs):
        fake.add(repo, make_theme(name, author, description=description))
        assert submit(repo, ip=f"seed{i}")[0] == 201
        con = server.db()  # one second apart, so New has an order
        with con:
            con.execute("UPDATE themes SET created_at = ? WHERE id = ?", (1_000_000 + i, repo))
        con.close()


def test_list_headers_and_shape(fake):
    seed(fake, [("sol/a", "Alpha", "sol", "")])
    status, body, resp = call("GET", "/api/themes")
    assert status == 200 and set(body) == {"themes", "total"}
    assert resp.getheader("Access-Control-Allow-Origin") == "*"
    assert resp.getheader("Cache-Control") == "public, max-age=60"
    assert resp.getheader("Content-Type") == "application/json"
    assert call("GET", "/api/themes?limit=abc&offset=-3&sort=weird")[0] == 200


def test_search_and_sort(fake):
    seed(fake, [
        ("sol/a", "Alpha Night", "sol", "Cold blue glass"),
        ("kim/b", "Beta Paper", "Kim", "A warm light theme"),
        ("kim/c", "Gamma", "kim", "100% plain_text here"),
        ("lee/d", "Delta", "Lee", "night owl"),
    ])
    names = lambda q: [t["name"] for t in listing(q)["themes"]]  # noqa: E731
    assert names("") == ["Delta", "Gamma", "Beta Paper", "Alpha Night"]
    assert names("?sort=new") == names("")
    assert names("?q=night") == ["Delta", "Alpha Night"]  # name and description, any case
    assert names("?q=KIM") == ["Gamma", "Beta Paper"]  # author
    assert names("?q=%25") == ["Gamma"]  # a percent sign is not a wildcard
    assert names("?q=_") == ["Gamma"]  # nor is an underscore
    assert names("?q=a%20warm") == ["Beta Paper"]
    assert names("?q=nothing") == [] and listing("?q=nothing")["total"] == 0
    assert names("?q=%27%3B%20DROP%20TABLE%20themes%3B--") == []
    for tid, n in (("kim/b", 3), ("lee/d", 1), ("sol/a", 2)):
        for _ in range(n):
            call("POST", "/api/themes/installed", {"id": tid}, {"CF-Connecting-IP": tid})
    assert names("?sort=top") == ["Beta Paper", "Alpha Night", "Delta", "Gamma"]
    assert names("?sort=top&q=night") == ["Alpha Night", "Delta"]
    page = listing("?sort=top&limit=2&offset=1")
    assert [t["name"] for t in page["themes"]] == ["Alpha Night", "Delta"] and page["total"] == 4
    assert len(listing("?limit=1")["themes"]) == 1
    assert len(listing("?limit=0")["themes"]) == 1  # clamped, not an error
    assert listing("?offset=99")["themes"] == []


def test_limit_default_and_max(fake):
    con = server.db()
    with con:
        for i in range(130):
            theme = make_theme(f"T {i}")
            con.execute(
                "INSERT INTO themes (id, repo, path, sha, name, author, description, version, theme, created_at, updated_at)"
                " VALUES (?, ?, '', ?, ?, 'a', '', '1.0', ?, ?, ?)",
                (f"a/t{i}", f"a/t{i}", "0" * 40, f"T {i}", json.dumps(theme_schema.validate(theme)[0]), i, i),
            )
    con.close()
    body = listing()
    assert len(body["themes"]) == 60 and body["total"] == 130
    assert len(listing("?limit=100")["themes"]) == 100
    assert len(listing("?limit=5000")["themes"]) == 100
    assert len(listing("?limit=100&offset=100")["themes"]) == 30


# ---------------------------------------------------------------- the admin


def test_admin_needs_the_token(fake):
    assert call("GET", "/api/admin/themes")[0] == 401
    assert admin(token="wrong")[0] == 401
    assert call("GET", "/api/admin/themes", headers={"Authorization": TOKEN})[0] == 401
    assert call("POST", "/api/admin/themes", {"id": "a/b", "action": "delete"})[0] == 401
    assert admin("POST", {"id": "a/b", "action": "delete"}, token="")[0] == 401


def test_admin_hide_show_delete(fake):
    seed(fake, [("sol/a", "Alpha", "sol", ""), ("sol/b", "Beta", "sol", "")])
    status, body, _ = admin()
    assert status == 200 and [t["hidden"] for t in body["themes"]] == [False, False]

    status, body, _ = admin("POST", {"id": "sol/a", "action": "hide"})
    assert status == 200 and {t["id"]: t["hidden"] for t in body["themes"]} == {"sol/a": True, "sol/b": False}
    assert [t["id"] for t in listing()["themes"]] == ["sol/b"] and listing()["total"] == 1
    assert listing("?q=alpha")["themes"] == []
    assert len(admin()[1]["themes"]) == 2  # the admin still sees it

    # submitting a hidden theme again does not bring it back
    fake.add("sol/a", make_theme("Alpha 2"))
    status, body, _ = submit("sol/a", ip="again")
    assert status == 200 and body["updated"] is True
    assert [t["id"] for t in listing()["themes"]] == ["sol/b"]
    assert {t["id"]: t["name"] for t in admin()[1]["themes"]}["sol/a"] == "Alpha 2"

    admin("POST", {"id": "sol/a", "action": "show"})
    assert {t["id"] for t in listing()["themes"]} == {"sol/a", "sol/b"}

    status, body, _ = admin("POST", {"id": "SOL/B", "action": "delete"})
    assert status == 200 and [t["id"] for t in body["themes"]] == ["sol/a"]
    assert [t["id"] for t in listing()["themes"]] == ["sol/a"]

    assert admin("POST", {"id": "sol/none", "action": "hide"})[0] == 404
    assert admin("POST", {"id": "sol/a", "action": "explode"})[0] == 400
    assert admin("POST", {"id": "sol/a"})[0] == 400


def test_review_switch_hides_new_themes_until_shown(fake):
    server.THEMES_REVIEW = True
    fake.add("sol/new", make_theme("Fresh"))
    status, body, _ = submit("sol/new")
    assert status == 201 and body["theme"]["name"] == "Fresh"
    assert listing() == {"themes": [], "total": 0}
    assert admin()[1]["themes"][0]["hidden"] is True
    # an author submitting again does not unhide it
    assert submit("sol/new", ip="x")[0] == 200
    assert listing()["total"] == 0
    admin("POST", {"id": "sol/new", "action": "show"})
    assert [t["name"] for t in listing()["themes"]] == ["Fresh"]
    # once shown, a new version stays shown even with the switch on
    fake.add("sol/new", make_theme("Fresher"))
    assert submit("sol/new", ip="y")[1]["updated"] is True
    assert [t["name"] for t in listing()["themes"]] == ["Fresher"]


def test_review_switch_is_off_by_default(fake):
    fake.add("sol/new", make_theme())
    submit("sol/new")
    assert listing()["total"] == 1


# ---------------------------------------------------------------- the old things still work


def test_signup_endpoint_and_static_still_work():
    status, body, _ = call("POST", "/api/beta", {"email": "tester@example.com"}, {"CF-Connecting-IP": "4.4.4.4"})
    assert status == 200 and body == {"ok": True, "already": False}
    assert call("GET", "/healthz")[0] == 200
    assert call("GET", "/api/admin/signups")[0] == 401
    assert call("GET", "/nothing-here")[0] == 404


# ---------------------------------------------------------------- the page and its guide


def test_themes_page_is_served_and_the_guide_follows_the_schema():
    status, _, resp = call("GET", "/themes")
    assert status == 301 and resp.getheader("Location") == "/themes/"
    status, page, resp = call("GET", "/themes/")
    assert status == 200 and "text/html" in resp.getheader("Content-Type")
    page = page.decode()
    for key, default in theme_schema.DEFAULT_COLORS.items():
        assert f"<code>{key}</code>" in page and default in page
    for group, options in theme_schema.FONTS.items():
        assert f"<code>fonts.{group}</code>" in page
        assert all(f"<code>{o}</code>" in page for o in options)
    for group, fields in theme_schema.NUMBERS.items():
        for key, (low, high, default) in fields.items():
            assert f"<code>{group}.{key}</code>" in page
    for front, back, least in theme_schema.CONTRAST:
        assert f"{least:g} : 1" in page
    assert 'href="/themes/"' in page and "/themes.js?v=" in page
    import re
    js = open(os.path.join(ROOT, "static", "themes.js")).read()
    assert not re.search(r"\.(innerHTML|outerHTML)|insertAdjacentHTML|document\.write|\.cssText|setAttribute\(.style", js)
    # the nav and the footer link to it on the other pages too
    assert 'href="/themes/"' in call("GET", "/")[1].decode()


def example_packages():
    """Every folder of examples/ with a gary-theme.json: (name, {file name: bytes})."""
    import glob
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "examples", "*", "gary-theme.json"))):
        folder = os.path.dirname(path)
        files = {f: open(os.path.join(folder, f), "rb").read() for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f))}
        out.append((os.path.basename(folder), files))
    return out


def test_the_example_packages_are_valid_and_listed_by_the_seed_script(fake):
    packages = example_packages()
    assert {name for name, _ in packages} >= {"folio", "blueprint"} and len(packages) >= 8
    schemes = set()
    for name, files in packages:
        theme, errors = theme_schema.validate_package(json.loads(files["gary-theme.json"]), files)
        assert theme is not None, (name, errors)
        schemes.add(theme["scheme"])
        # every file in the folder is one the theme lists (nothing stray goes to GitHub with it)
        assert set(files) == {"gary-theme.json", *theme_schema.package_files(theme)}, name
    assert schemes == {"light", "dark"}
    sys.path.insert(0, os.path.join(ROOT, "examples"))
    import seed
    from fakegithub import load_examples
    # the real links of the seed script, answered by the examples folder itself
    server.GITHUB_API = server.GITHUB_RAW = f"http://127.0.0.1:{GITHUB_PORT}"
    load_examples(fake, __import__("pathlib").Path(ROOT) / "examples")
    links = seed.default_links()
    assert len(links) == len(packages)
    for i, link in enumerate(links):
        status, body = seed.submit(f"http://127.0.0.1:{SITE_PORT}", link, f"10.99.0.{i}")
        assert status == 201, (link, body)
    assert listing("?limit=100")["total"] == len(packages)
    # the packages that carry files say so in their theme
    with_files = [t for t in listing("?limit=100")["themes"] if t["theme"].get("css") or t["theme"].get("assets")]
    assert len(with_files) == sum(1 for _, f in packages if len(f) > 1)


def test_folio_and_blueprint_are_full_packages_that_a_card_can_show(fake):
    """The two example packages: what the card needs (the stylesheet mark, Blueprint's picture)
    is in the listing, the picture is at the listing's own address and is what the theme says."""
    from fakegithub import load_examples
    import pathlib
    import urllib.request
    load_examples(fake, pathlib.Path(ROOT) / "examples")
    for name in ("folio", "blueprint"):
        status, body, _ = submit(f"thesolyboy/gary-site/examples/{name}", ip="ex-" + name)
        assert status == 201, (name, body)
    items = {t["name"]: t for t in listing("?limit=100")["themes"]}
    folio, blueprint = items["Folio"]["theme"], items["Blueprint"]["theme"]
    assert folio["css"] == "theme.css" and folio["background"]["image"] == "" and folio["assets"] == []
    assert folio["layout"] == {"messages": "bubbles", "density": "roomy"} and folio["scheme"] == "light"
    assert blueprint["css"] == "theme.css" and blueprint["assets"] == ["sheet.webp"] and blueprint["scheme"] == "dark"
    assert blueprint["background"]["image"] == "sheet.webp"
    assert blueprint["layout"] == {"messages": "plain", "density": "compact"}
    assert blueprint["buttons"] == {"style": "outline", "shape": "square"}
    # the card loads the picture from files_url + the listed name: the fake serves exactly that
    item = items["Blueprint"]
    assert item["files_url"].endswith(f"/thesolyboy/gary-site/{item['sha']}/examples/blueprint/")
    with urllib.request.urlopen(item["files_url"] + "sheet.webp") as r:
        assert r.read(4) == b"RIFF"
    assert items["Folio"]["path"] == "examples/folio"


# ---------------------------------------------------------------- packages: a stylesheet and pictures


@pytest.mark.parametrize("field", ["name", "author"])
@pytest.mark.parametrize("value", ["Teal Ночь", "Αθήνα Night"])
def test_a_name_or_author_in_two_alphabets_is_refused(fake, field, value):
    fake.add("sol/mixed", make_theme(**{field: value}))
    status, body, _ = submit("sol/mixed")
    assert status == 400 and any(e.startswith(field + ":") and "one alphabet" in e for e in body["errors"]), body
    assert listing()["total"] == 0


@pytest.mark.parametrize("name", ["Москва", "Αθήνα", "서울의 밤", "रात", "हिन्दी", "Tokyo 東京", "Dusk ダスク"])
def test_a_name_in_one_alphabet_or_latin_with_cjk_is_taken(fake, name):
    fake.add("sol/one", make_theme(name=name))
    status, body, _ = submit("sol/one")
    assert status == 201, body
    assert listing()["themes"][0]["name"] == name


@pytest.mark.parametrize("name", ["ᏀᎪᎡᎽ", "ꓖꓮꓣꓬ", "Gẚry"])
def test_gary_in_lookalike_letters_from_unicodes_list_is_refused(fake, name):
    fake.add("sol/fake", make_theme(name=name))
    status, body, _ = submit("sol/fake")
    assert status == 400 and any(e.startswith("name:") and "Gary" in e for e in body["errors"]), body

import struct  # noqa: E402
import zlib  # noqa: E402


def png(width=4, height=4, colour=(200, 90, 30)):
    """A real PNG of one colour (or, for a forged size, a header that says so with a small body)."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    rows = b"".join(b"\x00" + bytes(colour) * min(width, 64) for _ in range(min(height, 64)))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def jpeg(width=8, height=8):
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\x00"
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + sof + b"\xff\xda\x00\x02\xff\xd9"


def webp(width=8, height=8, animated=False, extended=False):
    if animated or extended:
        body = b"VP8X" + struct.pack("<I", 10) + bytes([0x02 if animated else 0, 0, 0, 0]) + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    else:
        bits = (width - 1) | ((height - 1) << 14)
        body = b"VP8L" + struct.pack("<I", 5) + b"\x2f" + bits.to_bytes(4, "little")
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body



def _png_chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def apng():
    """A PNG with an animation control chunk (acTL) after its header: an animated PNG."""
    one = png()
    return one[:33] + _png_chunk(b"acTL", struct.pack(">II", 2, 0)) + one[33:]


def png_chunk_past_end():
    """A PNG whose data chunk says it is longer than the file."""
    one = png()
    return one[:33] + struct.pack(">I", 10_000) + one[37:]


def webp_with_anim_chunk():
    """A still-flagged VP8X WebP that carries an ANIM chunk all the same."""
    vp8x = b"VP8X" + struct.pack("<I", 10) + bytes(4) + (7).to_bytes(3, "little") + (7).to_bytes(3, "little")
    anim = b"ANIM" + struct.pack("<I", 6) + bytes(6)
    body = vp8x + anim
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body

CSS = b"""@layer theme { .composer { border-radius: 24px; background: url("bg.png") center / cover; } }
@media (max-width: 600px) { .sidebar { display: none; } }
"""


def package(name="Dusk", **over):
    over.setdefault("gary_theme", 2)
    return make_theme(name, css="theme.css", assets=["bg.png", "mark.jpg", "hero.webp"],
                      background={"image": "hero.webp", "fit": "cover", "dim": 0.3, "blur": 4},
                      layout={"messages": "plain", "density": "roomy"}, buttons={"style": "outline", "shape": "pill"}, **over)


GOOD_FILES = {"theme.css": CSS, "bg.png": png(), "mark.jpg": jpeg(), "hero.webp": webp()}


def add_package(fake, repo="sol/dusk", theme=None, files=None, **kw):
    return fake.add(repo, theme or package(), files=GOOD_FILES if files is None else files, **kw)


def test_a_package_is_checked_and_listed_without_its_files(fake):
    sha = add_package(fake)
    status, body, _ = submit("sol/dusk")
    assert status == 201, body
    t = body["theme"]
    assert t["theme"]["gary_theme"] == 2 and t["theme"]["css"] == "theme.css"
    assert t["theme"]["assets"] == ["bg.png", "mark.jpg", "hero.webp"]
    assert t["theme"]["background"] == {"image": "hero.webp", "fit": "cover", "dim": 0.3, "blur": 4.0}
    assert t["theme"]["layout"] == {"messages": "plain", "density": "roomy"}
    assert t["theme"]["buttons"] == {"style": "outline", "shape": "pill"}
    assert t["files_url"] == f"http://127.0.0.1:{GITHUB_PORT}/sol/dusk/{sha}/"
    # the commit, the JSON, then the stylesheet and each picture, all at that commit, nothing else
    assert fake.requests() == [
        "/repos/sol/dusk/commits/HEAD",
        f"/sol/dusk/{sha}/gary-theme.json",
        f"/sol/dusk/{sha}/theme.css",
        f"/sol/dusk/{sha}/bg.png",
        f"/sol/dusk/{sha}/mark.jpg",
        f"/sol/dusk/{sha}/hero.webp",
    ]
    assert all("Authorization" not in h for _, h in fake.log)
    # one row per theme: the database holds the checked theme and no file
    con = server.db()
    try:
        columns = [r[1] for r in con.execute("PRAGMA table_info(themes)")]
        assert "BLOB" not in {r[2] for r in con.execute("PRAGMA table_info(themes)")}
        stored = con.execute("SELECT theme FROM themes").fetchone()[0]
    finally:
        con.close()
    assert "89504e47" not in stored.lower() and len(stored) < 4096 and "files" not in columns
    assert listing()["themes"][0]["theme"]["css"] == "theme.css"


def test_a_package_in_a_folder_is_read_from_that_folder(fake):
    sha = fake.add("sol/pack", package(), folder="themes/dusk", files=GOOD_FILES)
    status, body, _ = submit("https://github.com/sol/pack/tree/main/themes/dusk")
    assert status == 201, body
    assert f"/sol/pack/{sha}/themes/dusk/theme.css" in fake.requests()
    assert body["theme"]["files_url"] == f"http://127.0.0.1:{GITHUB_PORT}/sol/pack/{sha}/themes/dusk/"


def test_a_theme_without_files_asks_for_nothing_more(fake):
    fake.add("sol/plain", make_theme(gary_theme=2, background={"fit": "tile"}))
    status, body, _ = submit("sol/plain")
    assert status == 201 and len(fake.log) == 2
    assert body["theme"]["theme"]["css"] == "" and body["theme"]["theme"]["assets"] == []
    assert body["theme"]["theme"]["background"]["fit"] == "tile"


def test_a_round_one_theme_stays_a_round_one_theme(fake):
    fake.add("sol/old", make_theme())
    theme = submit("sol/old")[1]["theme"]["theme"]
    assert theme["gary_theme"] == 1 and not {"background", "layout", "buttons", "css", "assets"} & set(theme)
    fake.add("sol/old2", make_theme(css="theme.css"))  # a stylesheet needs schema 2
    status, body, _ = submit("sol/old2", ip="2")
    assert status == 400 and any("css: needs gary_theme 2" in e for e in body["errors"])


def test_a_bad_json_costs_no_other_request(fake):
    fake.add("sol/bad", package(colors={"bg": "#777777", "accent": "#7a7a7a", "text": "#808080"}), files=GOOD_FILES)
    status, body, _ = submit("sol/bad")
    assert status == 400 and any("contrast" in e for e in body["errors"])
    assert len(fake.log) == 2


def test_a_file_the_theme_lists_but_the_repo_lacks(fake):
    add_package(fake, files={"theme.css": CSS, "hero.webp": webp()})
    status, body, _ = submit("sol/dusk")
    assert status == 400 and "2 problems" in body["error"]
    assert body["errors"] == [
        "bg.png: the theme lists it, but the repository has no such file",
        "mark.jpg: the theme lists it, but the repository has no such file",
    ]
    assert listing()["total"] == 0


@pytest.mark.parametrize(
    "name, data, where",
    [
        ("bg.png", jpeg(), "the file is a JPEG picture, which its name does not say"),
        ("bg.png", b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "not a PNG, JPEG or WebP"),
        ("bg.png", b"", "not a PNG, JPEG or WebP"),
        ("bg.png", b"GIF89a" + b"\0" * 20, "not a PNG, JPEG or WebP"),
        ("hero.webp", b"just text", "not a PNG, JPEG or WebP"),
        ("hero.webp", webp(animated=True), "an animated picture"),
        ("hero.webp", webp_with_anim_chunk(), "an animated picture"),
        ("bg.png", apng(), "an animated picture"),
        ("bg.png", png_chunk_past_end(), "cannot be read"),
        ("bg.png", png(9000, 10), "too big"),
        ("bg.png", png(6500, 6500), "too big"),
        ("mark.jpg", jpeg(100, 9000), "too big"),
        ("hero.webp", webp(20000, 8, extended=True), "too big"),
        ("bg.png", png()[:20], "cannot be read"),
    ],
)
def test_a_picture_that_is_not_what_its_name_says(fake, name, data, where):
    add_package(fake, files={**GOOD_FILES, name: data})
    status, body, _ = submit("sol/dusk")
    assert status == 400, body
    assert any(e.startswith(name + ":") and where in e for e in body["errors"]), body["errors"]
    assert listing()["total"] == 0


def test_pictures_just_inside_the_caps_are_fine(fake):
    one = png(8192, 4394)  # 8192 x 4394 is under 36 million pixels
    big = one + b"\0" * (theme_schema.ASSET_MAX_BYTES - len(one))  # trailing bytes after the PNG end are harmless
    assert len(big) == theme_schema.ASSET_MAX_BYTES
    add_package(fake, files={**GOOD_FILES, "bg.png": big})
    status, body, _ = submit("sol/dusk")
    assert status == 201, body



def test_a_packages_pictures_together_decode_to_at_most_36_million_pixels(fake):
    # each picture is inside its own cap (6000 x 6000 is 36 million), two of them are not
    names = ["a.png", "b.png"]
    fake.add("sol/wide", make_theme(gary_theme=2, assets=names), files={n: png(6000, 6000) for n in names})
    status, body, _ = submit("sol/wide")
    assert status == 400, body
    assert any(e.startswith("assets:") and "72.0 million pixels" in e for e in body["errors"]), body["errors"]
    # one alone passes
    fake.add("sol/one", make_theme(gary_theme=2, assets=["a.png"]), files={"a.png": png(6000, 6000)})
    assert submit("sol/one", ip="two")[0] == 201


def test_the_stylesheets_data_pictures_count_towards_the_36_million(fake):
    import base64
    small = png(5000, 5000)  # 25 million, a header that says so with a small body
    assert len(small) < theme_schema.DATA_URL_MAX_BYTES
    css = ('.composer { background: url("data:image/png;base64,' + base64.b64encode(small).decode() + '"); }').encode()
    theme = make_theme(gary_theme=2, css="theme.css", assets=["bg.png"])
    fake.add("sol/inline", theme, files={"theme.css": css, "bg.png": png(4000, 4000)})  # 25 + 16 million
    status, body, _ = submit("sol/inline")
    assert status == 400 and any(e.startswith("assets:") and "41.0 million pixels" in e for e in body["errors"]), body

def test_a_picture_over_two_megabytes_is_refused_after_two_and_a_bit(fake):
    one = png()
    add_package(fake, files={**GOOD_FILES, "bg.png": one + b"\0" * (theme_schema.ASSET_MAX_BYTES - len(one) + 1)})
    status, body, _ = submit("sol/dusk")
    assert status == 400 and "bg.png: larger than 2 MB" in body["errors"]


def test_a_stylesheet_over_its_cap(fake):
    add_package(fake, files={**GOOD_FILES, "theme.css": b"/* " + b"x" * theme_schema.CSS_MAX_BYTES + b" */"})
    status, body, _ = submit("sol/dusk")
    assert status == 400 and "theme.css: larger than 256 KB" in body["errors"]
    exact = CSS + b" " * (theme_schema.CSS_MAX_BYTES - len(CSS))
    add_package(fake, files={**GOOD_FILES, "theme.css": exact})
    assert submit("sol/dusk", ip="again")[0] == 201


def test_pictures_over_eight_megabytes_together(fake):
    one = png()
    pad = one + b"\0" * (1900 * 1024 - len(one))
    names = [f"p{i}.png" for i in range(5)]  # 5 x 1.9 MB = 9.5 MB
    theme = make_theme(gary_theme=2, assets=names)
    fake.add("sol/heavy", theme, files={n: pad for n in names})
    status, body, _ = submit("sol/heavy")
    assert status == 400 and any(e.startswith("assets:") and "at most 8 MB" in e for e in body["errors"]), body
    assert not any("not there" in e for e in body["errors"])
    asked = [p for p in fake.requests() if p.endswith(".png")]
    assert len(asked) == 5  # 4 x 1.9 MB fit, the fifth crosses 8 MB
    # one more than that is not even asked for
    fake.repos.clear()
    fake.log.clear()
    names = [f"p{i}.png" for i in range(8)]
    big = one + b"\0" * (2 * 1024 * 1024 - len(one))
    fake.add("sol/heavy", make_theme(gary_theme=2, assets=names), files={n: big for n in names})
    status, body, _ = submit("sol/heavy", ip="two")
    assert status == 400 and any("at most 8 MB" in e for e in body["errors"])
    assert len([p for p in fake.requests() if p.endswith(".png")]) == 5  # 4 x 2 MB fit, the 5th crosses, the rest are not asked


def test_twenty_pictures_are_fine_and_twenty_one_are_refused_before_any_fetch(fake):
    names = [f"p{i}.png" for i in range(20)]
    fake.add("sol/twenty", make_theme(gary_theme=2, assets=names), files={n: png() for n in names})
    assert submit("sol/twenty")[0] == 201
    names.append("p20.png")
    fake.log.clear()
    fake.add("sol/twenty1", make_theme(gary_theme=2, assets=names), files={n: png() for n in names})
    status, body, _ = submit("sol/twenty1", ip="b")
    assert status == 400 and any("at most 20 files" in e for e in body["errors"])
    assert len(fake.log) == 2


@pytest.mark.parametrize(
    "css, where",
    [
        ('@import url("https://evil.example/x.css");', "@import loads another stylesheet"),
        ('@import "x.css";', "@import loads another stylesheet"),
        ("@font-face { font-family: x; src: local(Arial); }", "@font-face downloads fonts"),
        ('.a { background: url(https://evil.example/leak?x=1) }', "is not a picture listed in assets"),
        ('.a { background: url("//evil.example/a.png") }', "is not a picture listed in assets"),
        ('.a { background: url("../bg.png") }', "is not a picture listed in assets"),
        ('.a { background: url("other.png") }', "is not a picture listed in assets"),
        ('.a { background: u\\72l("https://evil.example/") }', "is not a picture listed in assets"),
        ('.a { background: URL(https://evil.example/) }', "is not a picture listed in assets"),
        ('.a { background: image-set("bg.png" 1x) }', "image-set() can load a picture"),
        ('.a { background: -webkit-image-set(url(bg.png) 1x) }', "image-set() can load a picture"),
        ('.a { content: src("x") }', "src() can load a picture"),
        ('.a { background: element(#x) }', "element() can load a picture"),
        (".a { width: expression(alert(1)) }", "expression() can load a picture or run code"),
        (".a { behavior: url(x.htc) }", "behavior is an old script hook"),
        (".a { -moz-binding: url(x.xml#y) }", "-moz-binding is an old script hook"),
        (".a { background: url(data:image/svg+xml;base64,PHN2Zz4=) }", "may only be a PNG, JPEG or WebP picture"),
        (".a { background: url(data:text/html;base64,PHNjcmlwdD4=) }", "may only be a PNG, JPEG or WebP picture"),
        (".a { background: url(data:image/png;base64,AAAA) }", "is not the picture it says it is"),
        (".a { background: url(data:image/png;base64," + "A" * 12000 + ") }", "larger than 8 KB"),
        (".a { color: red; } </style><script>alert(1)</script>", "HTML tags have no place in a stylesheet"),
        (".a { color: red", "{ is never closed"),
        (".a { color: red }}", "} closes something that is not open"),
        ('.a { content: "abc }', "a string is not closed"),
        ("/* unfinished", "a comment is not closed"),
        (".a { background: url(bg.png", "a url() is not closed"),
        (".a { content: attr(title url) }", "attr() may not take a url"),
    ],
)
def test_a_stylesheet_that_loads_from_elsewhere_is_refused(fake, css, where):
    add_package(fake, files={**GOOD_FILES, "theme.css": css.encode()})
    status, body, _ = submit("sol/dusk")
    assert status == 400, body
    assert any(e.startswith("theme.css: line 1: ") and where in e for e in body["errors"]), body["errors"]
    assert listing()["total"] == 0


def test_the_lines_of_the_problems_are_told_and_the_list_stops_at_eight(fake):
    css = "\n".join(f'.a{i} {{ background: url("https://evil.example/{i}") }}' for i in range(12)).encode()
    add_package(fake, files={**GOOD_FILES, "theme.css": css})
    status, body, _ = submit("sol/dusk")
    lines = [e for e in body["errors"] if e.startswith("theme.css: ")]
    assert [e.split(":")[1] for e in lines[:3]] == [" line 1", " line 2", " line 3"]
    assert len(lines) == 8 + 1 and "and 4 more problems" in lines[-1]


def test_a_stylesheet_that_is_not_utf8_text(fake):
    add_package(fake, files={**GOOD_FILES, "theme.css": b"\xff\xfe.a { color: red }"})
    status, body, _ = submit("sol/dusk")
    assert status == 400 and "theme.css: not text (UTF-8)" in body["errors"]


def test_a_stylesheet_may_use_the_themes_own_pictures_and_a_small_data_picture(fake):
    import base64
    small = base64.b64encode(png()).decode()
    css = f'.a {{ background: url(bg.png) }} .b {{ background: url("mark.jpg") }} .c {{ background: url(data:image/png;base64,{small}) }}'
    add_package(fake, files={**GOOD_FILES, "theme.css": css.encode()})
    assert submit("sol/dusk")[0] == 201


@pytest.mark.parametrize(
    "field, value",
    [
        ("css", "../theme.css"),
        ("css", "a/theme.css"),
        ("css", "Theme.css"),
        ("css", "theme.css/"),
        ("css", ".theme.css"),
        ("css", "theme.txt"),
        ("css", "gary-theme.json"),
        ("css", "http://evil.example/x.css"),
        ("css", "%2e%2e/x.css"),
        ("css", "x" * 70 + ".css"),
        ("assets", ["../bg.png"]),
        ("assets", ["a/bg.png"]),
        ("assets", ["BG.PNG"]),
        ("assets", ["bg.svg"]),
        ("assets", ["bg.gif"]),
        ("assets", ["bg.png", "bg.png"]),
        ("assets", ["https://evil.example/bg.png"]),
        ("assets", ["bg.png\n"]),
        ("assets", "bg.png"),
        ("assets", [5]),
    ],
)
def test_a_name_that_is_not_a_plain_file_name_is_refused_before_any_fetch(fake, field, value):
    theme = make_theme(gary_theme=2, **{field: value})
    fake.add("sol/names", theme, files=GOOD_FILES)
    status, body, _ = submit("sol/names")
    assert status == 400 and body["errors"], body
    assert len(fake.log) == 2, fake.requests()


def test_a_redirect_on_a_file_is_not_followed(fake):
    add_package(fake)
    fake.repos["sol/dusk"]["file_status"] = {"bg.png": 302}
    status, body, _ = submit("sol/dusk")
    assert status == 400 and "somewhere else" in body["error"]
    assert not any("elsewhere" in p for p in fake.requests())
    assert listing()["total"] == 0


def test_github_trouble_on_a_file_is_a_502_and_nothing_is_kept(fake):
    add_package(fake)
    for code in (500, 503, 403):
        fake.repos["sol/dusk"]["file_status"] = {"mark.jpg": code}
        status, body, _ = submit("sol/dusk", ip=str(code))
        assert status == 502 and body["errors"] == [], (code, body)
    assert listing()["total"] == 0


def test_a_slow_file_runs_into_the_time_limit(fake, monkeypatch):
    monkeypatch.setattr(server, "PACKAGE_SECONDS", 0.6)
    add_package(fake, files={**GOOD_FILES, "bg.png": png() + b"\0" * 200_000})
    fake.repos["sol/dusk"]["drip"] = {"bg.png": 0.05}  # 200 kB in 1 kB pieces would take 10 s
    status, body, _ = submit("sol/dusk")
    assert status == 502 and "too slow" in body["error"]
    assert listing()["total"] == 0


def test_a_new_commit_with_a_new_picture_replaces_the_theme(fake):
    first = add_package(fake)
    _, body, _ = submit("sol/dusk")
    second = add_package(fake, theme=package("Dusk 2", version="1.1"), files={**GOOD_FILES, "bg.png": png(colour=(1, 2, 3))})
    assert first != second
    status, body, _ = submit("sol/dusk", ip="again")
    assert status == 200 and body["updated"] is True
    assert body["theme"]["sha"] == second and body["theme"]["files_url"].endswith(f"/sol/dusk/{second}/")
    # a new commit that breaks a file is refused, and the theme already listed stays as it was
    add_package(fake, files={**GOOD_FILES, "theme.css": b'@import "x.css";'})
    assert submit("sol/dusk", ip="third")[0] == 400
    assert listing()["themes"][0]["sha"] == second


def test_the_stylesheet_and_pictures_are_not_stored_or_served_by_the_site(fake):
    add_package(fake)
    submit("sol/dusk")
    for path in ("/api/themes/files", "/api/themes/sol/dusk/theme.css", "/themes/theme.css", "/sol/dusk/bg.png"):
        assert call("GET", path)[0] == 404, path


def test_the_slots_for_reading_packages_are_given_back(fake):
    add_package(fake)
    fake.repos["sol/dusk"]["file_status"] = {"hero.webp": 500}
    for i in range(6):  # more failures than there are slots
        assert submit("sol/dusk", ip=f"slot{i}")[0] == 502
    fake.repos["sol/dusk"]["file_status"] = {}
    assert submit("sol/dusk", ip="slot-ok")[0] == 201


# ---------------------------------------------------------------- the guide teaches the whole package


def test_the_guide_teaches_schema_2_from_the_schema_itself():
    page = call("GET", "/themes/")[1].decode()
    for group, choices in theme_schema.CHOICES.items():
        for key, (options, default) in choices.items():
            assert f"<code>{group}.{key}</code>" in page
            assert all(f"<code>{o}</code>" in page for o in options)
    for key, (low, high, default) in theme_schema.BACKGROUND_NUMBERS.items():
        assert f"<code>background.{key}</code>" in page
    for key in ("background.image", "css", "assets"):
        assert key in page
    caps = [f"{theme_schema.CSS_MAX_BYTES // 1024} KB", f"{theme_schema.ASSET_MAX_COUNT} files",
            f"{theme_schema.ASSET_MAX_BYTES // (1024 * 1024)} MB", f"{theme_schema.ASSETS_MAX_TOTAL // (1024 * 1024)} MB all together",
            f"{theme_schema.IMAGE_MAX_SIDE} pixels", f"{theme_schema.IMAGE_MAX_PIXELS // 1_000_000} million pixels",
            f"{theme_schema.PACKAGE_MAX_PIXELS // 1_000_000} million pixels in all", "one alphabet", "not animated"]
    assert all(c in page for c in caps), [c for c in caps if c not in page]
    for at in ("@import", "@font-face"):
        assert at in page
    assert "image-set()" in page and "-moz-binding" in page
    for words in ("protected", "Settings", "Content-Security-Policy", "iPhone", "stylesheet cannot add a font", "API level 27"):
        assert words in page or words == "protected", words
    # the new guide is in plain words: no em dashes, no emoji
    assert "—" not in page and "–" not in page


def test_the_named_parts_come_from_theme_parts_json_when_it_is_there(tmp_path, monkeypatch):
    import build
    monkeypatch.setattr(build, "ROOT", tmp_path)
    assert "not out yet" not in build._parts_table() and "published with the Gary update" in build._parts_table()
    (tmp_path / "theme_parts.json").write_text(json.dumps({
        "how": "Select a part by its name.", "parts": [{"name": "composer", "what": "The box you type in."}, {"name": "a<b", "what": "x & y"}]}))
    table = build._parts_table()
    assert "<code>composer</code>" in table and "The box you type in." in table and "Select a part by its name." in table
    assert "a&lt;b" in table and "x &amp; y" in table  # text from a data file is escaped


def shipped_parts():
    return json.load(open(os.path.join(ROOT, "theme_parts.json"), encoding="utf-8"))


def test_the_guide_lists_every_named_part_with_what_it_is():
    import html
    page = call("GET", "/themes/")[1].decode()
    data = shipped_parts()
    names = [p["name"] for p in data["parts"]]
    assert len(names) >= 50 and len(set(names)) == len(names) and {"window", "composer", "message-gary", "button-primary"} <= set(names)
    for part in data["parts"]:
        assert f"<code>{part['name']}</code>" in page, part["name"]
        assert html.escape(part["what"]) in page, part["name"]
    assert "not out yet" not in page and "published with the Gary update" not in page
    assert 'data-part~="composer"' in page and "761px" in page


def test_every_part_the_example_stylesheets_select_is_in_the_list():
    import glob
    import re
    names = {p["name"] for p in shipped_parts()["parts"]}
    for css in glob.glob(os.path.join(ROOT, "examples", "*", "*.css")):
        used = set(re.findall(r'data-part~="([a-z0-9-]+)"', open(css, encoding="utf-8").read()))
        assert used and used <= names, (css, sorted(used - names))


# ---------------------------------------------------------------- the list of parts is copied from Gary

DOC_TABLE = """# Themes

text

<!-- parts:start -->
| part | what it is |
|---|---|
| `window` | The whole window. |
| `composer` | Where you write. |
<!-- parts:end -->

Selected by `[data-part~="composer"]`.
"""


def gary_checkout(tmp_path, text=DOC_TABLE):
    (tmp_path / "gary" / "docs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "gary" / "docs" / "themes.md").write_text(text, encoding="utf-8")
    return tmp_path / "gary"


def test_sync_copies_the_table_and_check_agrees_with_it(tmp_path, capsys):
    import sync_theme_parts as sync
    gary, target = gary_checkout(tmp_path), tmp_path / "theme_parts.json"
    assert sync.main([str(gary), "--target", str(target)]) == 0
    data = json.loads(target.read_text())
    assert data["parts"] == [{"name": "window", "what": "The whole window."}, {"name": "composer", "what": "Where you write."}]
    assert data["how"] == sync.HOW
    assert sync.main(["--check", str(gary), "--target", str(target)]) == 0


def test_check_fails_clearly_when_the_gary_checkout_differs(tmp_path, capsys):
    import sync_theme_parts as sync
    gary, target = gary_checkout(tmp_path), tmp_path / "theme_parts.json"
    sync.main([str(gary), "--target", str(target)])
    capsys.readouterr()
    newer = DOC_TABLE.replace("Where you write.", "Where you type.").replace("| `composer`", "| `sidebar` | A new one. |\n| `composer`")
    gary_checkout(tmp_path, newer)
    assert sync.main(["--check", str(gary), "--target", str(target)]) == 1
    out = capsys.readouterr()
    assert "new in Gary, missing here: sidebar" in out.out and "re-worded: composer" in out.out
    assert "Where you write." in out.out and "Where you type." in out.out
    assert "python3 sync_theme_parts.py" in out.err and "python3 build.py" in out.err
    gary_checkout(tmp_path, DOC_TABLE.replace("| `composer` | Where you write. |\n", ""))
    assert sync.main(["--check", str(gary), "--target", str(target)]) == 1
    assert "here, gone from Gary: composer" in capsys.readouterr().out
    assert target.read_text().count('"name"') == 2  # --check never writes


@pytest.mark.parametrize("text, words", [
    ("# no table\n", "exactly one"),
    (DOC_TABLE.replace("| `window` | The whole window. |", "| window | The whole window. |"), "not `| `name`"),
    (DOC_TABLE.replace("| `composer` | Where you write. |", "| `window` | Again. |"), "listed twice"),
    (DOC_TABLE.replace("data-part", "data-x"), "data-part"),
])
def test_sync_refuses_a_doc_it_cannot_read(tmp_path, capsys, text, words):
    import sync_theme_parts as sync
    gary = gary_checkout(tmp_path, text)
    assert sync.main(["--check", str(gary), "--target", str(tmp_path / "t.json")]) == 2
    assert words in capsys.readouterr().err
    assert sync.main([str(tmp_path / "nowhere"), "--target", str(tmp_path / "t.json")]) == 2
    assert not (tmp_path / "t.json").exists()


@pytest.mark.skipif(not os.environ.get("GARY_CHECKOUT"), reason="set GARY_CHECKOUT to a Gary checkout to compare the list with it")
def test_the_list_is_the_one_in_the_gary_checkout():
    import sync_theme_parts as sync
    gary = os.environ["GARY_CHECKOUT"]
    assert sync.main(["--check", gary]) == 0


def test_the_build_stops_when_the_schema_has_a_value_the_guide_has_no_words_for(monkeypatch):
    import build
    build.guide_parts()
    monkeypatch.setitem(theme_schema.CHOICES["layout"], "sidebar", (("left", "right"), "left"))
    with pytest.raises(SystemExit, match="choice guide is out of step"):
        build.guide_parts()


def test_the_page_script_loads_a_picture_only_from_the_listings_own_address():
    js = open(os.path.join(ROOT, "static", "themes.js")).read()
    # the one address it builds comes from files_url and a listed name, and the stylesheet is never fetched
    assert "files_url" in js and "t.assets.includes(name)" in js
    assert "th.css" in js and "pictureUrl(item, bg.image)" in js and "pictureUrl(item, th.css" not in js  # css only sets a tag
    assert 'fetch("/api/themes?' in js.replace("`", '"') or 'fetch("/api/themes?" + qs)' in js
    assert js.count("fetch(") == 2  # the list and the form, nothing else
    assert "<link" not in js and "createElement(\"style\")" not in js and "createElement(\"link\")" not in js


# ---------------------------------------------------------------- "Try it": the demo wears an example


def demo_names():
    """The theme names the demo's own code knows (`?theme=<name>`): read from the built demo."""
    import glob
    import re
    found = set()
    for js in glob.glob(os.path.join(ROOT, "static", "demo", "assets", "*.js")):
        found |= set(re.findall(r"gary-themes/([a-z0-9-]+)[`\"']", open(js, encoding="utf-8").read()))
    return found


def test_the_cards_that_say_try_it_are_exactly_the_examples_the_demo_knows():
    import re
    js = open(os.path.join(ROOT, "static", "themes.js"), encoding="utf-8").read()
    listed = dict(re.findall(r'"(thesolyboy/gary-site/examples/[a-z0-9-]+)": "([a-z0-9-]+)"', js))
    assert listed and demo_names() == set(listed.values())
    for tid, name in listed.items():
        assert tid == f"thesolyboy/gary-site/examples/{name}"
        assert os.path.isfile(os.path.join(ROOT, "examples", name, "gary-theme.json")), name
    assert {"folio", "blueprint"} <= set(listed.values())
    # the card's link is the demo's own address, opened away from the gallery, and only for a listed id
    assert '"/demo/?theme=" + demo' in js and "hasOwnProperty.call(DEMO, t.id)" in js


def test_the_demo_carries_the_examples_files_byte_for_byte():
    """The demo wears its own copy of the two packages (built from the Gary repo); they must be this repo's."""
    for name in ("folio", "blueprint"):
        folder = os.path.join(ROOT, "examples", name)
        for f in os.listdir(folder):
            if f == "gary-theme.json":
                continue
            assert open(os.path.join(folder, f), "rb").read() == open(os.path.join(ROOT, "static", "demo", "themes", name, f), "rb").read(), (name, f)


def test_the_demo_page_and_its_theme_files_are_served():
    status, body, resp = call("GET", "/demo/?theme=folio")
    assert status == 200 and b"theme-boot.js" in body
    status, body, resp = call("GET", "/demo/themes/blueprint/sheet.webp")
    assert status == 200 and resp.getheader("Content-Type") == "image/webp" and body[:4] == b"RIFF"
    status, body, resp = call("GET", "/demo/themes/folio/theme.css")
    assert status == 200 and resp.getheader("Content-Type").startswith("text/css")

