# Brief: the theme marketplace on gary-agent.space

End state: this repo serves a theme marketplace. A page at `/themes/` lists community themes for
the Gary app with a live preview of each, anyone can add a theme by pasting the link to a public
GitHub repo that holds a `gary-theme.json`, and a JSON API serves the list to the Gary apps. All
of it is committed on the branch `feat/themes` in this worktree, with tests that pass.

Gary is an open-source personal AI agent (desktop, web and iPhone apps + a daemon). This repo is
its landing page: a small stdlib Python server (`server.py`), pages built by `build.py` from
`pages/*.html` into `static/`. Read `README.md`, `server.py`, `build.py`, `pages/index.html`
and the top of `static/site.css` before you write anything.

## Do not

- Do not push, do not create or switch branches, do not touch any other directory than this
  worktree (`/home/solve/drive2/claude-workspace/gary-site-themes`) and your scratch dir
  `/home/solve/drive2/claude-workspace/gary-work/themes-voice/site/`.
- Do not deploy, and do not use `docker`, `systemctl`, `cloudflared` or Coolify.
- Do not read `.env` files, keys or tokens anywhere on this machine. Tests use a made-up admin
  token.
- Do not add dependencies: the server stays standard library only (the Docker image is
  `python:3.12-alpine` with nothing installed). No frontend framework, no build step beyond
  `build.py`.
- Do not edit `theme_schema.py`. It is a byte-for-byte copy of the validator in the Gary repo
  and the single definition of what a theme may contain. If you think it is wrong, stop and
  say so in your report.
- Do not call the real GitHub from tests. Ports you may listen on: 3079 (the site) and 3089 (a
  fake GitHub). Nothing else; 3077 and 3078 are taken.
- Never put text from a theme (name, author, description) into the page with `innerHTML` or
  into a style string. Use `textContent`, and set colours with `style.setProperty` from the
  validated theme only.

## What a theme is

One file, `gary-theme.json`, in a public GitHub repo (at the root, or in a folder). It is data
only: named colours, a few numbers, font choices from a fixed list. `theme_schema.py` has the
whole definition: `validate(parsed_json) -> (theme, errors)`, `FILE_NAME`, `MAX_BYTES`. The
returned `theme` is the full theme with defaults filled in:

```json
{"gary_theme": 1, "name": "Teal Night", "author": "sol", "description": "", "version": "1.0",
 "scheme": "dark",
 "colors": {"bg": "#07110f", "accent": "#2bd4b0", "accent2": "...", "text": "#e3efec",
            "muted": "...", "dim": "...", "ok": "...", "wait": "...", "err": "...",
            "link": "...", "panel": "...", "glow": "..."},
 "fonts": {"sans": "system", "mono": "geist", "display": "doto"},
 "glass": {"opacity": 0.55, "blur": 22.0}, "radius": {"control": 4.0, "card": 14.0},
 "pixels": {"glow": 1.0}}
```

The site never hosts theme files. GitHub does. The site keeps one row per theme: where it is,
which commit was checked, and the checked theme (a couple of kB) so the gallery can draw
previews without asking GitHub.

## The API (a contract: the Gary daemon is built against exactly this)

Theme id: `owner/repo`, or `owner/repo/some/folder` when the file is in a folder. Lower case.
`owner` and `repo` match GitHub's own rules (`[A-Za-z0-9-]{1,39}` and `[A-Za-z0-9._-]{1,100}`,
repo not `.`/`..`), a folder is up to 4 segments of `[A-Za-z0-9._-]{1,60}` (never `.` or `..`).

- `GET /api/themes?q=&sort=new|top&limit=&offset=` (limit default 60, max 100) answers
  `{"themes": [T, ...], "total": n}` with `Access-Control-Allow-Origin: *` and
  `Cache-Control: public, max-age=60`. Hidden themes are left out. `q` searches name, author and
  description. `top` sorts by installs. T is:
  `{"id", "repo": "owner/repo", "path": "" or "folder", "sha": "<40 hex>",
    "url": "https://github.com/owner/repo[/tree/<sha>/folder]", "name", "author", "description",
    "version", "theme": {the full validated theme}, "installs": int, "created_at": unix,
    "updated_at": unix}`
- `POST /api/themes` with `{"url": "...", "website": ""}` (`website` is the honeypot, as in
  `/api/beta`). Accepts `https://github.com/owner/repo`, `.../tree/<branch>/<folder>`,
  `.../blob/<branch>/<folder>/gary-theme.json` and plain `owner/repo[/folder]`. The server asks
  GitHub for the commit at the head of the default branch, fetches the file at that commit,
  validates it with `theme_schema.validate`, and stores it. `201 {"theme": T}` for a new theme,
  `200 {"theme": T, "updated": true|false}` when it was already listed (submitting again is how
  an author publishes a new version: the sha and theme are replaced when the commit changed).
  Errors: `400 {"error": "one plain sentence", "errors": ["colors.text: ...", ...]}`
  (bad link, no gary-theme.json, not JSON, too big, invalid theme), `429` when rate limited
  (5 submissions per address per 10 minutes, same as sign-ups), `502` when GitHub cannot be
  reached. A hidden theme stays hidden when submitted again.
- `POST /api/themes/installed` with `{"id": "..."}` adds one to that theme's installs. `204`.
  Unknown id: `204` as well. At most 30 per address per 10 minutes; over that, still `204` but
  not counted.
- `GET /api/admin/themes` (Bearer `GARY_SITE_ADMIN_TOKEN`, like `/api/admin/signups`): every
  theme including hidden ones, with a `"hidden": bool` field. `POST /api/admin/themes` with
  `{"id", "action": "hide"|"show"|"delete"}`.
- Env `GARY_SITE_THEMES_REVIEW=1`: new themes start hidden until an admin shows them. Default
  off (new themes are listed at once).

Fetching from GitHub, exactly:
- commit: `GET {API}/repos/{owner}/{repo}/commits/HEAD` with `Accept: application/vnd.github.sha`
  (the body is the 40-hex sha as text); `Authorization: Bearer $GITHUB_TOKEN` only when that env
  var is set.
- file: `GET {RAW}/{owner}/{repo}/{sha}/{folder/}gary-theme.json`.
- `API` defaults to `https://api.github.com`, `RAW` to `https://raw.githubusercontent.com`; env
  `GARY_SITE_GITHUB_API` and `GARY_SITE_GITHUB_RAW` override them (that is how tests point at a
  fake). Build the URL only from the regex-checked owner, repo and folder. Never follow
  redirects, 6 s timeout, read at most `MAX_BYTES + 1` bytes and reject a longer file, require a
  200. Never fetch any other host or a URL a visitor supplied.

Storage: a `themes` table in the same SQLite file as the sign-ups.

## The page

`/themes/` (source `pages/themes.html`, built by `build.py`; add "Themes" to the nav and the
footer, and the page's JS/CSS to the assets `build.py` fingerprints):

1. A short heading and one line saying what this is, in the site's voice (plain, no hype).
2. The gallery: a search box, New / Most installed, and one card per theme. Each card draws a
   **live preview from the theme's own values**: a small piece of the Gary app (a sliver of
   the icon rail, a glass panel with a heading, two lines of text in `text` and `muted`, the
   main button in `accent`, a status chip, a row of dot-chart cells) using the theme's colours,
   radius, glass and font choices. Plus the name, the author, the description, the install
   count, and a link to the repo. The card says how to get it: "In Gary: Themes > search for
   <name>" (the app has its own marketplace screen that reads this API; there is no install
   button on the website).
3. "Add your theme": one field for the GitHub link and a button. Show the validator's errors
   as a list under the field when it fails, and the new card when it works.
4. "Make a theme": the guide. The whole format in one annotated example, the table of colours
   with what each one paints, the font and number choices with their ranges, the contrast rule,
   and the steps (create a public repo, add `gary-theme.json`, paste the link here; to update,
   push and paste the link again; to try it before publishing, drop the file in
   `~/.gary/themes/` and pick it in Gary under Themes). Generate the tables from the real
   values in `theme_schema.py` at build time (`build.py` may import it) so the guide cannot
   drift from the validator. State plainly that a theme is data, not code or CSS, and why (it
   cannot run anything or load anything).
5. An empty state for a gallery with no themes yet.

Look: this site already has a look (warm dark ground, orange accent, glass plates, the pixel
layer). Reuse the existing classes and tokens in `static/site.css`; add a section for the new
page rather than a new visual language. No emoji, no em dashes, English. It must work at 390 px
wide and at 1440 px. The preview cards are the point of the page: a visitor should see at a
glance how different two themes look.

## Tests and proof

- `tests/test_themes.py` (pytest is available as
  `/home/solve/drive2/claude-workspace/gary-live/.venv/bin/python -m pytest`): start the real
  server on a free port with a temp DB and a fake GitHub (a tiny `http.server` thread) and cover:
  submit (all four link forms), the folder form, resubmit with a new commit, every error class,
  the size cap, a redirecting fake (must be refused), bad owner/repo/folder strings including
  `..`, `%2e%2e`, `@`, a full URL to another host, rate limits, the installed counter, admin
  hide/show/delete and the review switch, search and sort, and that a theme with a
  `<script>` name is refused by the validator.
- Seed 6 varied example themes (at least one light) into a temp DB through the API with the
  fake GitHub, run the site on 3079, and take screenshots with Playwright at 1440x900 and
  390x844 of: the gallery, a failed submission showing errors, the guide. Playwright:
  `source ~/.nvm/nvm.sh && nvm use 24`, `export XDG_CACHE_HOME=$HOME/.cache`, import from
  `/home/solve/drive2/claude-workspace/gary-live/apps/desktop/node_modules/@playwright/test`
  in an `.mjs` in your scratch dir. Look at every screenshot yourself (Read the PNG) and fix
  what looks wrong: overlap, unreadable text, a light theme's preview that is illegible, a
  layout that breaks at 390 px. If you cannot view images, say so in the report and stop
  calling the page finished.
- Keep the 6 example themes as `examples/<name>/gary-theme.json` in the repo (they become the
  first themes in the marketplace) and a script `examples/seed.py` that submits a list of
  GitHub links to a running site.
- Update `README.md` (the new endpoints, the env vars, the table) and add `theme_schema.py`
  to the `Dockerfile`'s `COPY`.
- Stop the server and the fake when you are done. Leave nothing listening.

## Report (your final message)

Short. The commits you made (hashes), the test result line, the screenshot paths, the command
that runs the site with the seeded DB on 3079 so the owner's agent can look at it, anything in
this brief you did differently and why, and what you could not verify. "I could not" is a fine
answer; a guess is not. If something in the contract cannot be built as written, stop and report
instead of changing the contract.
