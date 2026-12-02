# gary-agent.social

Landing page and iPhone beta sign-up for Gary.

- `pages/*.html` -> `python3 build.py` -> `static/` (shared head/nav/footer in build.py)
- `server.py` serves `static/` on 127.0.0.1:3077 and takes `POST /api/beta`; sign-ups in `data/beta.db`
- systemd --user: `gary-site` (server), `gary-site-tunnel` (cloudflared tunnel `gary-site`, config in ~/.config/gary-site-tunnel/)
- Solynex HQ shows the sign-ups at hq.solynex.me/#/app/gary (reads data/beta.db directly)

DNS: route with the tunnel id and this config, or cloudflared picks the wrong tunnel:
`cloudflared --config ~/.config/gary-site-tunnel/config.yml tunnel route dns --overwrite-dns f5d03fc4-bc82-48be-8ddb-12907f045347 <host>`
