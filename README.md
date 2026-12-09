# gary-agent.space

Landing page and iPhone beta sign-up for Gary.

- `pages/*.html` -> `python3 build.py` -> `static/` (shared head/nav/footer in build.py)
- The pictures on the front page are small pieces of the app, built in HTML with the app's own styles (the block at the end of `static/site.css`, taken from `apps/desktop/src/styles.css` in the Gary repo) and played by `static/scenes.js`. Each `.plate[data-scene]` is one scene, a function of time.
- The pixel layer (dithered glows behind plates, cards and panels, the footer's pixel edge, sweeps, hold to approve) is `static/dither.js` and the pixel sections at the end of `static/site.css`. The rules are in `docs/design/STYLE.md` in the Gary repo ("The pixel layer"). It stands still with reduced motion and sleeps off screen.
- `static/assets/og.png` is drawn from the page's own fonts and the hero picture, no artwork.
- `server.py` serves `static/` on 127.0.0.1:3077 and takes `POST /api/beta`; sign-ups in `data/beta.db`
- The theme marketplace (below): `static/themes.js`, the guide on `/themes/` and the API in `server.py`.
- Runs as Coolify app `gary-site` (uuid lgf3hyevhalsdxjxvd5rrfey, project gary, server2, host port 3078, volume data -> /data). It builds from an inline Dockerfile that downloads main.tar.gz from this (public) repo, so push, then redeploy in Coolify.
- Tunnel: systemd --user `gary-site-tunnel` on server1 (cloudflared tunnel `gary-site`, config in ~/.config/gary-site-tunnel/) -> http://192.168.10.201:3078
- Solynex HQ shows the sign-ups at hq.solynex.me/#/app/gary (reads data/beta.db directly)

DNS: route with the tunnel id and this config, or cloudflared picks the wrong tunnel:
`cloudflared --config ~/.config/gary-site-tunnel/config.yml tunnel route dns --overwrite-dns f5d03fc4-bc82-48be-8ddb-12907f045347 <host>`

## Theme marketplace

`/themes/` lists community themes for the Gary apps, each with a live preview drawn from the theme's own values, a form that adds a theme by the link to a public GitHub repo, and the guide to the format. A theme is one `gary-theme.json` (the whole format is `theme_schema.py`, a byte-for-byte copy of the validator in the Gary repo: do not edit it here). The site never hosts theme files. It keeps one row per theme: where it is, the commit it checked and the checked theme.

The guide's tables are generated from `theme_schema.py` by `build.py`, and the build stops if the schema gains or loses a value the guide has no words for.

Theme id: `owner/repo`, or `owner/repo/some/folder`, lower case.

| Endpoint | |
| --- | --- |
| `GET /api/themes?q=&sort=new\|top&limit=&offset=` | `{"themes": [...], "total": n}`, hidden themes left out. `limit` default 60, max 100. CORS `*`, `max-age=60`. |
| `POST /api/themes` `{"url": "...", "website": ""}` | Takes `https://github.com/owner/repo`, `.../tree/<branch>/<folder>`, `.../blob/<branch>/<folder>/gary-theme.json` or `owner/repo[/folder]`. Reads the commit at the head of the default branch, fetches the file at that commit, validates it, stores it. `201` new, `200` already listed (`updated` says whether the commit changed), `400 {"error", "errors": [...]}`, `429` (5 per address per 10 min), `502` GitHub unreachable. |
| `POST /api/themes/installed` `{"id": "..."}` | Adds one install. Always `204`; at most 30 counted per address per 10 min. |
| `GET /api/admin/themes`, `POST /api/admin/themes` `{"id", "action": "hide\|show\|delete"}` | Bearer `GARY_SITE_ADMIN_TOKEN`. Includes hidden themes (`"hidden": bool`). |

Table `themes` in the same SQLite file as `signups`.

Env: `GARY_SITE_THEMES_REVIEW=1` (new themes start hidden until an admin shows them; default off), `GITHUB_TOKEN` (optional, sent to the GitHub API only, for its rate limit), `GARY_SITE_GITHUB_API` (default `https://api.github.com`) and `GARY_SITE_GITHUB_RAW` (default `https://raw.githubusercontent.com`) to point at a fake.

GitHub is asked for exactly two things, built only from the checked owner, repo and folder: `GET {API}/repos/{owner}/{repo}/commits/HEAD` (`Accept: application/vnd.github.sha`) and `GET {RAW}/{owner}/{repo}/{sha}/{folder/}gary-theme.json`. No redirects, 6 s timeout, at most 16 kB + 1 read, 200 only.

Tests: `python -m pytest tests` (the site on port 3079 and a fake GitHub on 3089 in `tests/fakegithub.py`; `GARY_TEST_SITE_PORT` and `GARY_TEST_GITHUB_PORT` change them). `examples/<name>/gary-theme.json` are the first themes; `python3 examples/seed.py --site URL` submits their GitHub links (or any links you pass) to a running site.
