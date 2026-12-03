"""Build static/*.html from pages/*.html: adds the shared head, nav and footer.

Each page starts with a line `<!-- title | description | path -->`.
"""

import hashlib
import pathlib
import re

ROOT = pathlib.Path(__file__).parent
SITE = "https://gary-agent.space"
REPO = "https://github.com/TheSolyboy/gary"

LOGO = (
    '<svg width="13" height="18" viewBox="0 0 20 28" fill="#1a1006" aria-hidden="true">'
    + "".join(
        f'<rect x="{x * 4 + .5}" y="{y * 4 + .5}" width="3" height="3" rx=".8"/>'
        for x, y in [(1, 0), (2, 0), (3, 0), (0, 1), (4, 1), (0, 2), (0, 3), (2, 3), (3, 3),
                     (4, 3), (0, 4), (4, 4), (0, 5), (4, 5), (1, 6), (2, 6), (3, 6)]
    )
    + "</svg>"
)
GITHUB = (
    '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 .5a11.5 11.5 0 0 0-3.64 '
    "22.41c.58.1.79-.25.79-.56v-2c-3.2.7-3.88-1.37-3.88-1.37-.52-1.33-1.28-1.69-1.28-1.69-1.04-.71.08-.7.08-.7 "
    "1.15.08 1.76 1.19 1.76 1.19 1.03 1.76 2.69 1.25 3.35.96.1-.75.4-1.25.73-1.54-2.56-.29-5.25-1.28-5.25-5.69 "
    "0-1.26.45-2.29 1.19-3.1-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.77 0c2.2-1.49 3.17-1.18 "
    "3.17-1.18.63 1.59.23 2.76.11 3.05.74.81 1.19 1.84 1.19 3.1 0 4.42-2.7 5.39-5.26 5.68.41.36.78 1.06.78 "
    '2.14v3.17c0 .31.21.67.8.56A11.5 11.5 0 0 0 12 .5z"/></svg>'
)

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
<meta property="og:image" content="{site}/assets/og.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@soly_nex">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
{preload}<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/site.css?v={v}">{extra_css}
</head>
<body>
<div class="grain" aria-hidden="true"></div>
<header class="nav">
  <div class="wrap">
    <a class="brand" href="/"><span class="tile">{logo}</span>Gary</a>
    <nav class="nav-links" aria-label="Sections">
      <a href="/#features">Features</a>
      <a href="/#everywhere">Apps</a>
      <a href="/#small">Meet Gary</a>
      <a href="/ios-beta/">iPhone beta</a>
    </nav>
    <span class="sp"></span>
    <a class="btn sm gh" href="{repo}">{github}<span>GitHub</span></a>
  </div>
</header>
<main>
"""

FOOT = """</main>
<footer>
  <div class="wrap">
    <a class="brand" href="/"><span class="tile">{logo}</span>Gary</a>
    <span>Open source, MIT licence. Made by <a href="https://x.com/soly_nex">Sølve</a>.</span>
    <span class="sp"></span>
    <a href="{repo}">GitHub</a>
    <a href="{repo}/issues">Report a bug</a>
    <a href="/ios-beta/">iPhone beta</a>
    <a href="/privacy/">Privacy</a>
  </div>
</footer>
<script src="/site.js?v={v}" defer></script>{extra_js}
</body>
</html>
"""


def main():
    css = b"".join((ROOT / "static" / f).read_bytes() for f in ("site.css", "site.js", "demo.css", "demo.js"))
    v = hashlib.sha1(css).hexdigest()[:8]
    for src in sorted((ROOT / "pages").glob("**/*.html")):
        if src.name.startswith("_"):
            continue
        text = src.read_text()
        m = re.match(r"<!--\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*-->\n", text)
        if not m:
            raise SystemExit(f"{src}: missing header comment")
        title, desc, path = m.groups()
        body = text[m.end():]
        for inc in re.findall(r"<!-- include (\S+) -->", body):
            body = body.replace(f"<!-- include {inc} -->", (ROOT / "pages" / inc).read_text())
        demo = 'id="demo"' in body
        preload = '<link rel="preload" as="image" href="/assets/gary-hero.webp" fetchpriority="high">\n' if 'class="key"' in body else ""
        ctx = dict(title=title, desc=desc, path=path, site=SITE, repo=REPO, logo=LOGO, github=GITHUB, v=v, preload=preload,
                   extra_css=f'\n<link rel="stylesheet" href="/demo.css?v={v}">' if demo else "",
                   extra_js=f'\n<script src="/demo.js?v={v}" defer></script>' if demo else "")
        out = HEAD.format(**ctx) + body.replace("{repo}", REPO) + FOOT.format(**ctx)
        if src.name == "404.html":
            dest = ROOT / "static/404.html"
        else:
            rel = src.relative_to(ROOT / "pages")
            dest = ROOT / "static" / (rel if rel.name == "index.html" else rel.with_suffix("") / "index.html")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(out)
        print("built", dest.relative_to(ROOT))


if __name__ == "__main__":
    main()
