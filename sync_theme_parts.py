"""theme_parts.json: the named parts a stylesheet can select, copied from the Gary repo.

The source of truth is the table between `<!-- parts:start -->` and `<!-- parts:end -->` in
`docs/themes.md` of the Gary repo (the apps test that the table is the list in the app). This site is
deployed from this repo alone, so the list is copied here and `build.py` renders it on /themes/.

    python3 sync_theme_parts.py /path/to/gary            # rewrite theme_parts.json from that checkout
    python3 sync_theme_parts.py --check /path/to/gary    # change nothing; exit 1 and say what differs

Refresh whenever the Gary apps add, rename or re-word a part: run the first line, run `python3 build.py`,
commit theme_parts.json and static/themes/index.html together. `--check` is for a release: it fails
with the parts that were added, removed or re-worded, and the command that fixes it.

The sentence on how to select a part (`how`) is written for this site and is not in the table, so it
lives here; `--check` still fails if the Gary docs stop saying parts are selected by `data-part`.
"""

import argparse
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).parent
TARGET = HERE / "theme_parts.json"
DOC = pathlib.Path("docs") / "themes.md"
START, END = "<!-- parts:start -->", "<!-- parts:end -->"
HOW = (
    "Every region of the app carries a data-part attribute holding one or more names, separated by spaces, "
    "so a rule for the composer, wherever it is, selects it by its name. These names are kept from release to "
    "release. The class names you can see in the browser's inspector are not, and can change with any release."
)
ROW = re.compile(r"^\|\s*`([a-z0-9][a-z0-9-]*)`\s*\|\s*(.+?)\s*\|$")


class SyncError(Exception):
    pass


def read_parts(gary: pathlib.Path) -> list[dict]:
    """The parts of a Gary checkout's docs/themes.md, in the order of its table."""
    doc = gary / DOC
    if not doc.is_file():
        raise SyncError(f"{doc} is not there: pass the root of a Gary checkout")
    text = doc.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise SyncError(f"{doc} does not have exactly one {START} ... {END} block, so the table of parts cannot be found")
    if "data-part" not in text:
        raise SyncError(f"{doc} no longer says parts are selected by data-part: the text of `how` in {pathlib.Path(__file__).name} needs a look")
    block = text.split(START, 1)[1].split(END, 1)[0]
    parts, seen = [], set()
    for line in block.strip().splitlines()[2:]:  # the header and the |---|---| line
        m = ROW.match(line.strip())
        if not m:
            raise SyncError(f"{doc}: this line of the table of parts is not `| `name` | what it is |`: {line!r}")
        name, what = m.groups()
        if name in seen:
            raise SyncError(f"{doc}: the part {name!r} is listed twice")
        seen.add(name)
        parts.append({"name": name, "what": what})
    if not parts:
        raise SyncError(f"{doc}: the table of parts is empty")
    return parts


def render(parts: list[dict]) -> str:
    rows = ",\n".join("  " + json.dumps(part, ensure_ascii=False) for part in parts)  # a line a part: a readable diff
    return f'{{\n "how": {json.dumps(HOW, ensure_ascii=False)},\n "parts": [\n{rows}\n ]\n}}\n'


def difference(have: list[dict], want: list[dict]) -> list[str]:
    have_by, want_by = {p["name"]: p["what"] for p in have}, {p["name"]: p["what"] for p in want}
    lines = [f"  new in Gary, missing here: {n}" for n in want_by if n not in have_by]
    lines += [f"  here, gone from Gary: {n}" for n in have_by if n not in want_by]
    lines += [f"  re-worded: {n}\n      here: {have_by[n]}\n      Gary: {want_by[n]}" for n in want_by if n in have_by and have_by[n] != want_by[n]]
    if not lines and [p["name"] for p in have] != [p["name"] for p in want]:
        lines.append("  the same parts, in another order")
    return lines


def check(gary: pathlib.Path, target: pathlib.Path = TARGET) -> list[str]:
    """What differs between target and the Gary checkout (empty: the same)."""
    want = read_parts(gary)
    if not target.is_file():
        return [f"  {target.name} is not there"]
    have = json.loads(target.read_text(encoding="utf-8"))
    problems = difference(have.get("parts", []), want)
    if have.get("how") != HOW:
        problems.append("  the `how` sentence differs from the one in sync_theme_parts.py")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gary", type=pathlib.Path, help="the root of a Gary checkout (the folder with docs/themes.md)")
    ap.add_argument("--check", action="store_true", help="change nothing; exit 1 when theme_parts.json differs from the checkout")
    ap.add_argument("--target", type=pathlib.Path, default=TARGET, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    try:
        if args.check:
            problems = check(args.gary, args.target)
            if problems:
                print(f"{args.target.name} differs from {args.gary / DOC}:", *problems, sep="\n")
                print(f"Refresh it: python3 sync_theme_parts.py {args.gary} && python3 build.py", file=sys.stderr)
                return 1
            print(f"{args.target.name} is the table of {args.gary / DOC} ({len(read_parts(args.gary))} parts)")
            return 0
        parts = read_parts(args.gary)
    except SyncError as e:
        print(f"sync_theme_parts.py: {e}", file=sys.stderr)
        return 2
    args.target.write_text(render(parts), encoding="utf-8", newline="\n")
    print(f"wrote {args.target.name}: {len(parts)} parts from {args.gary / DOC}. Now run: python3 build.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
