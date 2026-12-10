# gary-agent.space

Landing page and iPhone beta sign-up for Gary.

- `pages/*.html` -> `python3 build.py` -> `static/` (shared head/nav/footer in build.py)
- The pictures on the front page are small pieces of the app, built in HTML with the app's own styles (the block at the end of `static/site.css`, taken from `apps/desktop/src/styles.css` in the Gary repo) and played by `static/scenes.js`. Each `.plate[data-scene]` is one scene, a function of time.
- The pixel layer (dithered glows behind plates, cards and panels, the footer's pixel edge, sweeps, hold to approve) is `static/dither.js` and the pixel sections at the end of `static/site.css`. The rules are in `docs/design/STYLE.md` in the Gary repo ("The pixel layer"). It stands still with reduced motion and sleeps off screen.
- `static/assets/og.png` is drawn from the page's own fonts and the hero picture, no artwork.
- `server.py` serves `static/` on 127.0.0.1:3077 and takes `POST /api/beta`; sign-ups in `data/beta.db`
- `static/demo/` is "Try Gary" (/demo/): the Gary web UI with a made-up Gary in the page and no server, built from the Gary repo, never edited here. To refresh it: in the Gary checkout, `cd apps/desktop && source ~/.nvm/nvm.sh && nvm use 24 && npm ci && npm run build:demo`, then `rsync -a --delete dist-demo/ <this repo>/static/demo/`, and commit the lot (the file names carry hashes). `/demo/?theme=<name>` installs one of the demo's themes in that tab and wears it; the demo knows `paper`, `terminal`, `violet-hour`, `folio` and `blueprint` (its `src/demo/themes.ts` and `packages.ts`), and the cards of those five examples get a "Try it" link (the `DEMO` table in `static/themes.js`; a test compares it with the built demo, and compares the demo's copies of Folio's and Blueprint's stylesheet and picture with `examples/`). Last built from Gary commit 7e5ebf4.
- The theme marketplace (below): `static/themes.js`, the guide on `/themes/` and the API in `server.py`.
- Runs as Coolify app `gary-site` (uuid lgf3hyevhalsdxjxvd5rrfey, project gary, server2, host port 3078, volume data -> /data). It builds from an inline Dockerfile that downloads main.tar.gz from this (public) repo, so push, then redeploy in Coolify.
- Tunnel: systemd --user `gary-site-tunnel` on server1 (cloudflared tunnel `gary-site`, config in ~/.config/gary-site-tunnel/) -> http://192.168.10.201:3078
- Solynex HQ shows the sign-ups at hq.solynex.me/#/app/gary (reads data/beta.db directly)

DNS: route with the tunnel id and this config, or cloudflared picks the wrong tunnel:
`cloudflared --config ~/.config/gary-site-tunnel/config.yml tunnel route dns --overwrite-dns f5d03fc4-bc82-48be-8ddb-12907f045347 <host>`

## Theme marketplace

`/themes/` lists community themes for the Gary apps, each with a live preview drawn from the theme's own values (colours, fonts, corners, and for a package its background picture, message layout, density and button choices), a form that adds a theme by the link to a public GitHub repo, and the guide to the format. A theme is a small package in one folder of a repo: `gary-theme.json`, and optionally one stylesheet and up to 20 pictures it lists (schema 2; a colours-only schema 1 theme is still valid). The whole format is `theme_schema.py`, a byte-for-byte copy of `gary/themes/schema.py` in the Gary repo: do not edit it here, copy it. The site never hosts theme files. It keeps one row per theme: where it is, the commit it checked and the checked theme (JSON only, a couple of kB).

A card marks a theme that carries a stylesheet ("Restyles the layout") and one with a background picture. The picture is not served by this site: the listing gives `files_url` (the repo at the checked commit) and the browser loads the picture from there, when the card comes near the screen. The stylesheet is never loaded on this page.

The guide's tables are generated from `theme_schema.py` by `build.py`, and the build stops if the schema gains or loses a value the guide has no words for. The list of named parts (the stable names a stylesheet selects) is `theme_parts.json`, `{"how": "...", "parts": [{"name": "...", "what": "..."}]}`, a copy of the table between `<!-- parts:start -->` and `<!-- parts:end -->` in the Gary repo's `docs/themes.md` (the apps test that table against the app). The site is deployed from this repo alone, so it is copied, not read at build time. To refresh it after the apps change a part: `python3 sync_theme_parts.py /path/to/gary` then `python3 build.py`, and commit `theme_parts.json` with `static/themes/index.html`. To see whether it is still current: `python3 sync_theme_parts.py --check /path/to/gary` (exit 1, with the parts that were added, removed or re-worded; the tests run the same check against the checkout in `GARY_CHECKOUT` when it is set). Without the file the guide says the list is not out yet.

Theme id: `owner/repo`, or `owner/repo/some/folder`, lower case.

| Endpoint | |
| --- | --- |
| `GET /api/themes?q=&sort=new\|top&limit=&offset=` | `{"themes": [...], "total": n}`, hidden themes left out. `limit` default 60, max 100. CORS `*`, `max-age=60`. A theme has `id, repo, path, sha, url, files_url, name, author, description, version, theme, installs, created_at, updated_at`; `theme` is the validated theme (schema 1 in the round-one shape, schema 2 in full, with `css` and `assets` as file names). |
| `POST /api/themes` `{"url": "...", "website": ""}` | Takes `https://github.com/owner/repo`, `.../tree/<branch>/<folder>`, `.../blob/<branch>/<folder>/gary-theme.json` or `owner/repo[/folder]`. Reads the commit at the head of the default branch, fetches `gary-theme.json` at that commit and validates it (a bad file costs no other request), then fetches the stylesheet and each picture it lists from the same folder at the same commit and checks them (`validate_package`: caps, picture type by its first bytes, picture size from its header, the stylesheet's loaders). Nothing but the checked theme is stored. `201` new, `200` already listed (`updated` says whether the commit changed), `400 {"error", "errors": [...]}` (a line per problem, files as `<file>: ...`), `429` (5 per address per 10 min), `502` GitHub unreachable, slow or in trouble. |
| `POST /api/themes/installed` `{"id": "..."}` | Adds one install. Always `204`; at most 30 counted per address per 10 min. |
| `GET /api/admin/themes`, `POST /api/admin/themes` `{"id", "action": "hide\|show\|delete"}` | Bearer `GARY_SITE_ADMIN_TOKEN`. Includes hidden themes (`"hidden": bool`). |

Table `themes` in the same SQLite file as `signups`.

Env: `GARY_SITE_THEMES_REVIEW=1` (new themes start hidden until an admin shows them; default off), `GITHUB_TOKEN` (optional, sent to the GitHub API only, for its rate limit), `GARY_SITE_GITHUB_API` (default `https://api.github.com`) and `GARY_SITE_GITHUB_RAW` (default `https://raw.githubusercontent.com`) to point at a fake. `GARY_SITE_GITHUB_RAW` is also where `files_url` points.

GitHub is asked for exactly these things, built only from the checked owner, repo, folder and file names: `GET {API}/repos/{owner}/{repo}/commits/HEAD` (`Accept: application/vnd.github.sha`) and `GET {RAW}/{owner}/{repo}/{sha}/{folder/}{file}` for `gary-theme.json` (at most 16 kB + 1 read) and for each listed file (at most its cap + 1: 256 KB for the stylesheet, 2 MB for a picture, 8 MB of pictures in all). No redirects, 6 s a read, 40 s for the whole package, 200 only, at most 4 packages read at once. A package is held in memory while it is checked and thrown away.

Tests: `python -m pytest tests` (the site on port 3179 and a fake GitHub on 3189 in `tests/fakegithub.py`; `GARY_TEST_SITE_PORT` and `GARY_TEST_GITHUB_PORT` change them). Every folder of `examples/` with a `gary-theme.json` is a theme package; `python3 examples/seed.py --site URL` submits their GitHub links (or any links you pass) to a running site. To look at the site with the examples and no GitHub: `python3 tests/fakegithub.py --port 3189` (serves `examples/` as `thesolyboy/gary-site`), then `GARY_SITE_PORT=3179 GARY_SITE_DB=/tmp/x.db GARY_SITE_GITHUB_API=http://127.0.0.1:3189 GARY_SITE_GITHUB_RAW=http://127.0.0.1:3189 python3 server.py` and `python3 examples/seed.py --site http://127.0.0.1:3179 --spread`.
