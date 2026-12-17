"""Build static/*.html from pages/*.html: adds the shared head, nav and footer.

Each page starts with a line `<!-- title | description | path -->`.
`{repo}` in a page becomes the GitHub address.
"""

import hashlib
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))
import theme_schema as ts  # noqa: E402  (the guide on /themes/ is generated from the validator's own values)

SITE = "https://gary-agent.space"
REPO = "https://github.com/TheSolyboy/gary"
ASSETS = ("site.css", "site.js", "scenes.js", "dither.js", "themes.js")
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
      <a href="/themes/">Themes</a>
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
        <a href="/themes/">Themes</a>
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


# ---------------------------------------------------------------- the guide on /themes/
# Every table below is read from theme_schema.py. The words that say what a value paints are
# written here, and the build stops if the schema gains or loses a value they do not cover.

COLOR_DOC = {
    "bg": "The window ground behind everything.",
    "accent": "The active state: the main button, the selected icon in the rail, the dots in charts.",
    "accent2": "A lighter accent: numbers in focus and selected icons.",
    "text": "Headings and body text.",
    "muted": "Second-level text: descriptions, times, hints.",
    "dim": "Third-level text: labels and placeholders.",
    "ok": "Done and healthy: finished jobs, saved memories.",
    "wait": "Scheduled or waiting: queued jobs, an approval that is waiting for you.",
    "err": "Errors and things that cannot be undone.",
    "link": "Links inside answers and settings.",
    "panel": "The tint of the glass panels.",
    "glow": "The brightest colour of the dithered light behind the panels.",
}
FONT_DOC = {
    "sans": ("Interface text", "Headings, buttons and the chat."),
    "mono": ("Code and numbers", "Code blocks, file paths and times."),
    "display": ("Counts and stats", "The big dot-matrix numbers."),
}
FONT_OPTION_DOC = {
    "jakarta": "Plus Jakarta Sans, Gary's own",
    "system": "the system's own interface font",
    "serif": "the system's serif font",
    "mono": "the system's monospace font",
    "geist": "Geist Mono, Gary's own",
    "doto": "Doto, the dot-matrix face",
    "sans": "the interface font you picked",
}
NUMBER_DOC = {
    "glass.opacity": "How solid the glass panels are. 0 is clear, 1 is opaque.",
    "glass.blur": "How much the glass blurs what is behind it, in pixels.",
    "radius.control": "Corner radius of buttons, fields and chips, in pixels.",
    "radius.card": "Corner radius of cards and panels, in pixels.",
    "pixels.glow": "How strong the dithered light is. 0 turns it off.",
}
CONTRAST_DOC = {
    "text": "Everything you read.",
    "muted": "Descriptions and times, which are easy to lose.",
    "accent": "The main button and the active marks have to stay visible.",
    "err": "A warning that cannot be seen is worse than none.",
}
EXAMPLE = [
    ("{", 0),
    ('  "gary_theme": 2,', 1),
    ('  "name": "Dusk",', 2),
    ('  "author": "sol",', 2),
    ('  "description": "Calm teal on blue-black.",', 2),
    ('  "version": "1.0",', 2),
    ('  "colors": {', 3),
    ('    "bg": "#101820",', 3),
    ('    "accent": "#4fd1c5",', 3),
    ('    "text": "#e8f0f2",', 3),
    ('    "panel": "#18242e"', 4),
    ("  },", 0),
    ('  "fonts": { "sans": "system" },', 5),
    ('  "glass": { "opacity": 0.5, "blur": 18 },', 6),
    ('  "radius": { "control": 8, "card": 12 },', 6),
    ('  "background": { "image": "bg.webp", "fit": "cover", "dim": 0.35, "blur": 0 },', 7),
    ('  "layout": { "messages": "bubbles", "density": "roomy" },', 8),
    ('  "buttons": { "style": "solid", "shape": "pill" },', 8),
    ('  "css": "theme.css",', 9),
    ('  "assets": ["bg.webp", "mark.png"]', 9),
    ("}", 0),
]
TREE = """my-theme/
  gary-theme.json     the theme: colours, numbers, choices, and the names of the other files
  theme.css           optional: one stylesheet
  bg.webp, mark.png   optional: up to 20 pictures"""

# What the choices do. The build stops if the schema gains or loses a setting or an option.
CHOICE_DOC = {
    "background.fit": ("How the picture fills the window.", {
        "cover": "fills the window and crops what does not fit",
        "contain": "shows all of it, with the ground colour around",
        "tile": "repeats it at its own size",
    }),
    "layout.messages": ("How the conversation looks.", {
        "plain": "no bubbles at all",
        "bubbles": "your messages in bubbles, as Gary does",
    }),
    "layout.density": ("How much room the screens leave.", {
        "compact": "closer together",
        "normal": "Gary's own spacing",
        "roomy": "more air",
    }),
    "buttons.style": ("How buttons are filled.", {
        "glass": "Gary's own, a glass tint",
        "solid": "a solid fill",
        "outline": "an outline and no fill",
    }),
    "buttons.shape": ("The corners of buttons.", {
        "round": "the theme's control radius",
        "pill": "fully round ends",
        "square": "no rounding",
    }),
}
BACKGROUND_NUMBER_DOC = {
    "background.dim": "A veil of the ground colour over the picture, so text stays readable. 0 is none, 0.9 nearly hides it.",
    "background.blur": "How much the picture is blurred, in pixels.",
}
# What the stylesheet check refuses, by group of what the schema lists, and why
CSS_WHY = {
    "at": "Each loads something from outside the package, or (@font-face) a downloaded font, which a theme may not carry.",
    "functions": "Each can load a picture without writing url(), or run code in an old browser.",
    "hooks": "Old ways to run a script from a stylesheet.",
}


def _e(text) -> str:
    return html.escape(str(text), quote=True)


def _num(n) -> str:
    return f"{n:g}"


def _table(head, rows, cls="") -> str:
    """A table whose cells carry their column name, so the phone layout can stack them."""
    out = [f'<div class="tg-table {cls}"><table><thead><tr>' + "".join(f"<th>{_e(h)}</th>" for h in head) + "</tr></thead><tbody>"]
    for row in rows:
        out.append("<tr>" + "".join(f'<td data-label="{_e(h)}">{c}</td>' for h, c in zip(head, row)) + "</tr>")
    out.append("</tbody></table></div>")
    return "\n".join(out)


def _same(name, documented, real):
    if set(documented) != set(real):
        raise SystemExit(f"build.py: the {name} guide is out of step with theme_schema.py: "
                         f"missing {sorted(set(real) - set(documented))}, extra {sorted(set(documented) - set(real))}")


def _check_limits():
    """The limits quoted in the text, tried against the validator itself."""
    def ok(**over):
        theme = {"gary_theme": 1, "name": "Ab", "author": "x", "colors": {"bg": "#000000", "accent": "#ffffff", "text": "#ffffff"}, **over}
        return ts.validate(theme)[0] is not None

    def ok2(**over):
        return ok(gary_theme=2, **over)

    n = ts.ASSET_MAX_COUNT
    checks = [ok(name="a" * 40), not ok(name="a" * 41), ok(author="a" * 40), not ok(author="a" * 41),
              ok(description="a" * 140), not ok(description="a" * 141), ok(version="1.2.3"), not ok(version="1"), ts.MAX_BYTES == 16 * 1024,
              # file names: 64 characters, lower case, no folders, a picture ends .png .jpg .jpeg .webp
              ok2(css="a" * 60 + ".css"), not ok2(css="a" * 61 + ".css"), not ok2(css="Theme.css"), not ok2(css="a/theme.css"),
              ok2(assets=[f"p{i}.png" for i in range(n)]), not ok2(assets=[f"p{i}.png" for i in range(n + 1)]),
              all(ok2(assets=[f"p.{e}"]) for e in ("png", "jpg", "jpeg", "webp")), not ok2(assets=["p.svg"]), not ok2(assets=["p.gif"]),
              ts.CSS_MAX_BYTES == 256 * 1024, ts.ASSET_MAX_BYTES == 2 * 1024 * 1024, ts.ASSETS_MAX_TOTAL == 8 * 1024 * 1024,
              ts.IMAGE_MAX_SIDE == 8192, ts.IMAGE_MAX_PIXELS == 36_000_000, ts.DATA_URL_MAX_BYTES == 8 * 1024,
              ts.PACKAGE_MAX_PIXELS == 36_000_000]
    if not all(checks):
        raise SystemExit("build.py: the limits quoted on /themes/ no longer match theme_schema.py")


def _options(opts, default, docs) -> str:
    return "".join(f'<span class="opt{" def" if o == default else ""}"><code>{o}</code> {_e(docs[o])}</span>' for o in opts)


def _parts_table() -> str:
    """The named parts, from theme_parts.json when it is there (the list the Gary apps publish in
    docs/themes.md, copied here), else a plain sentence saying the list is not out yet."""
    path = ROOT / "theme_parts.json"
    if not path.is_file():
        return ('<p class="tg-fine tg-wait">The list of named parts is published with the Gary update that wears stylesheets, '
                "and it will be here. Until then, a theme that only needs colours, a picture and the choices above works "
                "without it.</p>")
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = [(f"<code>{_e(part['name'])}</code>", _e(part["what"])) for part in data["parts"]]
    return f'<p>{_e(data["how"])}</p>' + _table(["Part", "What it is"], rows, "parts")


def guide_parts() -> dict:
    _same("colour", COLOR_DOC, ts.DEFAULT_COLORS)
    _same("font", FONT_DOC, ts.FONTS)
    _same("number", NUMBER_DOC, [f"{g}.{k}" for g, fields in ts.NUMBERS.items() for k in fields])
    _same("contrast", CONTRAST_DOC, [front for front, _, _ in ts.CONTRAST])
    _same("font option", FONT_OPTION_DOC, {o for opts in ts.FONTS.values() for o in opts})
    _check_limits()

    theme, errors = ts.validate(json.loads("\n".join(line for line, _ in EXAMPLE)))
    if theme is None:
        raise SystemExit(f"build.py: the example theme on /themes/ is invalid: {errors}")

    lines, last = [], 0
    for line, note in EXAMPLE:  # the number sits on the first line of each group
        mark = f' data-n="{note}"' if note and note != last else ""
        last = note
        lines.append(f'<span class="l"{mark}>{_e(line)}</span>')
    example = '<pre class="tg-code" tabindex="0"><code>' + "".join(lines) + "</code></pre>"

    colors = _table(
        ["Colour", "Default", "What it paints"],
        [(f"<code>{k}</code>" + (' <em class="req">required</em>' if k in ts.REQUIRED_COLORS else ""),
          f'<span class="sw" style="background:{v}"></span><code>{v}</code>',
          _e(COLOR_DOC[k])) for k, v in ts.DEFAULT_COLORS.items()],
        "colors",
    )
    fonts = _table(
        ["Setting", "Used for", "Choose one of"],
        [(f"<code>fonts.{k}</code>", f"<strong>{_e(FONT_DOC[k][0])}.</strong> {_e(FONT_DOC[k][1])}",
          "".join(f'<span class="opt{" def" if o == ts.DEFAULT_FONTS[k] else ""}"><code>{o}</code> {_e(FONT_OPTION_DOC[o])}'
                  f'{" (default)" if o == ts.DEFAULT_FONTS[k] else ""}</span>' for o in opts))
         for k, opts in ts.FONTS.items()],
        "fonts",
    )
    numbers = _table(
        ["Setting", "Range", "Default", "What it does"],
        [(f"<code>{g}.{k}</code>", f"{_num(lo)} to {_num(hi)}", f"<code>{_num(d)}</code>", _e(NUMBER_DOC[f"{g}.{k}"]))
         for g, fields in ts.NUMBERS.items() for k, (lo, hi, d) in fields.items()],
        "numbers",
    )
    contrast = _table(
        ["Colour", "Against", "At least", "Why"],
        [(f"<code>{a}</code>", f"<code>{b}</code>", f"{_num(least)} : 1", _e(CONTRAST_DOC[a])) for a, b, least in ts.CONTRAST],
        "contrast",
    )
    required = ", ".join(f"<code>{k}</code>" for k in ts.REQUIRED_COLORS)

    _same("choice", CHOICE_DOC, [f"{g}.{k}" for g, c in ts.CHOICES.items() for k in c])
    _same("picture number", BACKGROUND_NUMBER_DOC, [f"background.{k}" for k in ts.BACKGROUND_NUMBERS])
    choice_rows = []
    for g, choices in ts.CHOICES.items():
        if g == "background":
            choice_rows.append(("<code>background.image</code>", "one of the names in <code>assets</code>", "<code>none</code>",
                                "The picture behind everything. Pictures are listed in <code>assets</code>."))
        for k, (opts, default) in choices.items():
            doc, option_docs = CHOICE_DOC[f"{g}.{k}"]
            _same(f"{g}.{k} option", option_docs, opts)
            choice_rows.append((f"<code>{g}.{k}</code>", _options(opts, default, option_docs), f"<code>{default}</code>", _e(doc)))
        if g == "background":
            for k, (lo, hi, d) in ts.BACKGROUND_NUMBERS.items():
                choice_rows.append((f"<code>background.{k}</code>", f"{_num(lo)} to {_num(hi)}", f"<code>{_num(d)}</code>", _e(BACKGROUND_NUMBER_DOC[f"background.{k}"])))
    choices = _table(["Setting", "Choose", "Default", "What it does"], choice_rows, "choices")

    mb = 1024 * 1024
    files = _table(
        ["What", "The limit"],
        [
            ("The theme file", f"<code>{_e(ts.FILE_NAME)}</code>, at most {ts.MAX_BYTES // 1024} KB, listing every other file by name in <code>css</code> and <code>assets</code>."),
            ("The stylesheet", f"One file, name ending <code>.css</code>, UTF-8 text, at most {ts.CSS_MAX_BYTES // 1024} KB."),
            ("Pictures", f"At most {ts.ASSET_MAX_COUNT} files, PNG, JPEG or WebP (<code>.png</code>, <code>.jpg</code>, <code>.jpeg</code>, <code>.webp</code>). "
                         f"Each at most {ts.ASSET_MAX_BYTES // mb} MB, {ts.ASSETS_MAX_TOTAL // mb} MB all together."),
            ("What a picture really is", "Decided by its first bytes, not its name: a JPEG called <code>.png</code> is refused. SVG is not allowed, and neither is an animated picture: "
                                         "every chunk of a PNG or WebP is read, an animation chunk anywhere refuses it, and so do chunks that run past the end of the file."),
            ("How big it unpacks", f"At most {ts.IMAGE_MAX_SIDE} pixels on a side and {ts.IMAGE_MAX_PIXELS // 1_000_000} million pixels. A small file can unpack to a huge picture, and a huge picture can freeze a window. "
                                   f"All of a theme's pictures together, the stylesheet's own <code>data:</code> pictures included, at most {ts.PACKAGE_MAX_PIXELS // 1_000_000} million pixels in all."),
            ("File names", "Lower case <code>a-z</code>, <code>0-9</code>, <code>.</code>, <code>_</code> and <code>-</code>, at most 64 characters, no folders, nothing hidden. The files sit next to the theme file."),
        ],
        "files",
    )

    at = ", ".join(f"<code>@{n.lstrip('-')}</code>" for n in ts._AT_REFUSED)
    fns = ", ".join(f"<code>{n}()</code>" for n in sorted(ts._FUNCTIONS_REFUSED))
    hooks = ", ".join(f"<code>{n}</code>" for n in sorted(ts._IDENTS_REFUSED))
    refusals = _table(
        ["The check refuses", "Because"],
        [
            (at, _e(CSS_WHY["at"])),
            ("<code>url()</code> of anything that is not one of your listed pictures",
             f"A url is how a stylesheet could send out what is on screen, or pull in something else. A small picture written into the stylesheet (<code>data:</code>, PNG, JPEG or WebP, at most {ts.DATA_URL_MAX_BYTES // 1024} KB, really that picture and not animated) is allowed."),
            (fns + ", and <code>attr()</code> with a url", _e(CSS_WHY["functions"])),
            (hooks, _e(CSS_WHY["hooks"])),
            ("HTML (<code>&lt;/</code>, <code>&lt;!</code>), control characters, a string, comment or <code>url(</code> that is not closed, brackets that do not match",
             "Anything that could be read two ways is refused, not guessed at. The check reads the stylesheet the way a browser does: comments gone, escapes undone, so <code>u\\72l(</code> is seen as <code>url(</code>."),
        ],
        "refusals",
    )
    return {
        "{guide_example}": example,
        "{guide_colors}": colors,
        "{guide_fonts}": fonts,
        "{guide_numbers}": numbers,
        "{guide_contrast}": contrast,
        "{guide_required}": required,
        "{guide_tree}": f'<pre class="tg-code tg-tree" tabindex="0"><code>{_e(TREE)}</code></pre>',
        "{guide_choices}": choices,
        "{guide_files}": files,
        "{guide_refusals}": refusals,
        "{guide_parts}": _parts_table(),
        "{guide_nassets}": str(ts.ASSET_MAX_COUNT),
        "{guide_maxcss}": str(ts.CSS_MAX_BYTES // 1024),
        "{guide_file}": f"<code>{ts.FILE_NAME}</code>",
        "{guide_maxkb}": str(ts.MAX_BYTES // 1024),
        "{guide_ncolors}": {12: "Twelve"}.get(len(ts.DEFAULT_COLORS), str(len(ts.DEFAULT_COLORS))),
    }


def main():
    # the deployed image copies server.py and static/ only: the validator rides along in static/
    (ROOT / "static" / "theme_schema.py").write_bytes((ROOT / "theme_schema.py").read_bytes())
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
        if "{guide_" in body:
            for key, value in guide_parts().items():
                body = body.replace(key, value)
        ctx = dict(og=og.group(1) if og else "/assets/og.png", ogh=628 if og else 630, title=title, desc=desc, path=path, site=SITE, repo=REPO, install=INSTALL, v=v, quiff=QUIFF,
                   extra_js=(f'\n<script src="/scenes.js?v={v}" defer></script>' if "data-scene" in body else "")
                   + (f'\n<script src="/themes.js?v={v}" defer></script>' if "data-themes" in body else ""))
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
