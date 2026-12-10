"""Submit themes to a running gary-site by their GitHub links.

Every folder of examples/ is a theme package (gary-theme.json, and the stylesheet and pictures it
lists). The site reads them from GitHub at the head of the default branch, so push first.

    python3 examples/seed.py                         # the examples in this repo, to http://127.0.0.1:3077
    python3 examples/seed.py --site https://gary-agent.space
    python3 examples/seed.py sol/teal-night https://github.com/sol/pack/tree/main/dark
    python3 examples/seed.py --spread                # a different "address" per link (local use only)

The site allows 5 submissions per address per 10 minutes, so more than 5 links need a pause
or --spread. --spread sends a made-up CF-Connecting-IP header, which only counts when the site
is not behind Cloudflare (a local run); it does nothing against the live site.
"""

import argparse
import json
import pathlib
import sys
import urllib.error
import urllib.request

REPO = "https://github.com/TheSolyboy/gary-site"
HERE = pathlib.Path(__file__).parent


def default_links() -> list[str]:
    return [f"{REPO}/tree/main/examples/{p.parent.name}" for p in sorted(HERE.glob("*/gary-theme.json"))]


def submit(site: str, link: str, ip: str | None) -> tuple[int, dict]:
    headers = {"Content-Type": "application/json"}
    if ip:
        headers["CF-Connecting-IP"] = ip
    req = urllib.request.Request(
        site.rstrip("/") + "/api/themes", json.dumps({"url": link, "website": ""}).encode(), headers
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("links", nargs="*", help="GitHub links or owner/repo[/folder]; default: the examples")
    ap.add_argument("--site", default="http://127.0.0.1:3077")
    ap.add_argument("--spread", action="store_true", help="a made-up address per link (local runs)")
    args = ap.parse_args()
    failed = 0
    for i, link in enumerate(args.links or default_links()):
        status, body = submit(args.site, link, f"10.99.0.{i + 1}" if args.spread else None)
        if status in (200, 201):
            t = body["theme"]
            print(f"{'added' if status == 201 else 'already listed'}: {t['id']} ({t['name']})")
        else:
            failed += 1
            print(f"{status}: {link}: {body.get('error')}")
            for e in body.get("errors", []):
                print("   ", e)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
