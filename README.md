# gary-agent.space

Landing page and iPhone beta sign-up for Gary.

- `pages/*.html` -> `python3 build.py` -> `static/` (shared head/nav/footer in build.py)
- The pictures on the front page are small pieces of the app, built in HTML with the app's own styles (the block at the end of `static/site.css`, taken from `apps/desktop/src/styles.css` in the Gary repo) and played by `static/scenes.js`. Each `.plate[data-scene]` is one scene, a function of time.
- The pixel layer (dithered glows behind plates, cards and panels, the footer's pixel edge, sweeps, hold to approve) is `static/dither.js` and the pixel sections at the end of `static/site.css`. The rules are in `docs/design/STYLE.md` in the Gary repo ("The pixel layer"). It stands still with reduced motion and sleeps off screen.
- `static/assets/og.png` is drawn from the page's own fonts and the hero picture, no artwork.
- `server.py` serves `static/` on 127.0.0.1:3077 and takes `POST /api/beta`; sign-ups in `data/beta.db`
- Runs as Coolify app `gary-site` (uuid lgf3hyevhalsdxjxvd5rrfey, project gary, server2, host port 3078, volume data -> /data). It builds from an inline Dockerfile that downloads main.tar.gz from this (public) repo, so push, then redeploy in Coolify.
- Tunnel: systemd --user `gary-site-tunnel` on server1 (cloudflared tunnel `gary-site`, config in ~/.config/gary-site-tunnel/) -> http://192.168.10.201:3078
- Solynex HQ shows the sign-ups at hq.solynex.me/#/app/gary (reads data/beta.db directly)

DNS: route with the tunnel id and this config, or cloudflared picks the wrong tunnel:
`cloudflared --config ~/.config/gary-site-tunnel/config.yml tunnel route dns --overwrite-dns f5d03fc4-bc82-48be-8ddb-12907f045347 <host>`
