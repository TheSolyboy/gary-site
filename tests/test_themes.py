"""The theme marketplace: the real server (in this process, over real HTTP) and a fake GitHub.

Run: python -m pytest tests/test_themes.py

Ports: the site on 3079 and the fake GitHub on 3089 (override with GARY_TEST_SITE_PORT and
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

SITE_PORT = int(os.environ.get("GARY_TEST_SITE_PORT", "3079"))
GITHUB_PORT = int(os.environ.get("GARY_TEST_GITHUB_PORT", "3089"))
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
    assert set(t) == {"id", "repo", "path", "sha", "url", "name", "author", "description", "version",
                      "theme", "installs", "created_at", "updated_at"}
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
        "http://127.0.0.1:3089/sol/repo",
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


def test_the_example_themes_are_valid_and_listed_by_the_seed_script(fake):
    import glob
    paths = sorted(glob.glob(os.path.join(ROOT, "examples", "*", "gary-theme.json")))
    assert len(paths) == 6
    schemes = set()
    for path in paths:
        theme, errors = theme_schema.validate(json.load(open(path)))
        assert theme is not None, (path, errors)
        schemes.add(theme["scheme"])
    assert schemes == {"light", "dark"}
    sys.path.insert(0, os.path.join(ROOT, "examples"))
    import seed
    for p in paths:
        fake.add("gary/" + os.path.basename(os.path.dirname(p)), None, raw=open(p, "rb").read())
    for i, p in enumerate(paths):
        status, body = seed.submit(f"http://127.0.0.1:{SITE_PORT}", "gary/" + os.path.basename(os.path.dirname(p)), f"10.99.0.{i}")
        assert status == 201, body
    assert listing()["total"] == 6
