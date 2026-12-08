"""Build static/*.html from pages/*.html: adds the shared head, nav and footer.

Each page starts with a line `<!-- title | description | path -->`.
`{repo}` in a page becomes the GitHub address.
"""

import hashlib
import pathlib
import re

ROOT = pathlib.Path(__file__).parent
SITE = "https://gary-agent.space"
REPO = "https://github.com/TheSolyboy/gary"
ASSETS = ("site.css", "site.js", "scenes.js", "dither.js")
INSTALL = "curl -fsSL https://raw.githubusercontent.com/TheSolyboy/gary/main/install.sh | sh"

QUIFF = '<img src="/assets/quiff/quiff.png" alt="" width="32" height="26">'

HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{site}{path}">
<meta name="theme-color" content="#0d0a08">
<meta property="og:type" content="website">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{site}{path}">
<meta property="og:image" content="{site}{og}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="{ogh}">
<meta name="twitter:image" content="{site}{og}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@soly_nex">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&family=Geist+Mono:wght@400;500&family=Doto:wght@700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/site.css?v={v}">
</head>
<body>
<header class="nav">
  <div class="wrap">
    <a class="brand" href="/"><span class="tile">{quiff}</span>Gary</a>
    <nav aria-label="Sections">
      <a href="/#features">Features</a>
      <a href="/#apps">Apps</a>
      <a href="/#faq">FAQ</a>
      <a href="/demo/">Try it</a>
      <a href="/ios-beta/">iPhone beta</a>
      <a href="{repo}">GitHub</a>
    </nav>
    <a class="btn solid sm" href="/#install">Install Gary</a>
  </div>
</header>
<main>
"""

FOOT = """</main>
<footer id="install">
  <div class="wrap">
    <p class="word" aria-hidden="true">Gary</p>
    <div class="foot-top">
      <h2>One command, then type <code>gary</code></h2>
      <div class="cmd dark">
        <div class="os"><span data-os="mac">macOS</span><span data-os="linux">Linux</span><span data-os="win">Windows (WSL)</span></div>
        <div class="line"><code id="cmdf">{install}</code><button class="copy" type="button" data-copy="#cmdf" aria-label="Copy the install command"><svg class="ok" viewBox="0 0 4 3" aria-hidden="true" shape-rendering="crispEdges"><path fill="currentColor" d="M3 0h1v1H3zM2 1h1v1H2zM0 1h1v1H0zM1 2h1v1H1z"/></svg><span>Copy</span></button></div>
      </div>
    </div>
    <div class="foot-cols">
      <div>
        <a class="brand" href="/"><span class="tile">{quiff}</span>Gary</a>
        <p>An AI agent on your own machine.</p>
      </div>
      <nav aria-label="Project">
        <h3>Project</h3>
        <a href="{repo}">GitHub</a>
        <a href="{repo}/issues">Report a bug</a>
        <a href="{repo}/blob/main/LICENSE">MIT licence</a>
      </nav>
      <nav aria-label="Get it">
        <h3>Get it</h3>
        <a href="/demo/">Try the demo</a>
        <a href="/#install">Via terminal</a>
        <a href="/ios-beta/">iPhone beta</a>
        <a href="/#apps">All the apps</a>
      </nav>
      <nav aria-label="Site">
        <h3>Site</h3>
        <a href="/#features">Features</a>
        <a href="/#faq">FAQ</a>
        <a href="/privacy/">Privacy</a>
      </nav>
    </div>
    <p class="fine-print"><span>Open source, MIT licence</span><span>Made by <a href="https://x.com/soly_nex">Sølve</a></span></p>
  </div>
</footer>
<script src="/site.js?v={v}" defer></script>{extra_js}
<script src="/dither.js?v={v}" defer></script>
</body>
</html>
"""


def main():
    blob = b"".join((ROOT / "static" / f).read_bytes() for f in ASSETS)
    v = hashlib.sha1(blob).hexdigest()[:8]
    for src in sorted((ROOT / "pages").glob("**/*.html")):
        if src.name.startswith("_"):
            continue
        text = src.read_text(encoding="utf-8")
        m = re.match(r"<!--\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*-->\n", text)
        if not m:
            raise SystemExit(f"{src}: missing header comment")
        title, desc, path = m.groups()
        # a page may pick its own share image: <!-- og: /assets/x.png --> on the second line
        og = re.match(r"<!--\s*og:\s*(\S+)\s*-->\n", text[m.end():])
        if og:
            text = text[:m.end()] + text[m.end() + og.end():]
        body = text[m.end():].replace("{repo}", REPO).replace("{install}", INSTALL)
        ctx = dict(og=og.group(1) if og else "/assets/og.png", ogh=628 if og else 630, title=title, desc=desc, path=path, site=SITE, repo=REPO, install=INSTALL, v=v, quiff=QUIFF,
                   extra_js=f'\n<script src="/scenes.js?v={v}" defer></script>' if "data-scene" in body else "")
        out = HEAD.format(**ctx) + body + FOOT.format(**ctx)
        if src.name == "404.html":
            dest = ROOT / "static/404.html"
        else:
            rel = src.relative_to(ROOT / "pages")
            dest = ROOT / "static" / (rel if rel.name == "index.html" else rel.with_suffix("") / "index.html")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(out, encoding="utf-8", newline="\n")
        print("built", dest.relative_to(ROOT))


if __name__ == "__main__":
    main()
