#!/usr/bin/env python3
"""
build_guide.py: compile herbs.yaml into an e-ink-optimized Kindle PDF.

    python build_guide.py                      # -> Chinese_Herbs_Guide.pdf
    python build_guide.py -o out.pdf           # custom output path
    python build_guide.py --html preview.html  # also dump the HTML for debugging
    python build_guide.py --strict             # exit 1 if any herb overflows a page

Pipeline:  herbs.yaml --(validate)--> Jinja2 HTML + CSS --(WeasyPrint)--> PDF

Each herb must fit on exactly one page. After rendering, the script checks
which page every herb starts on. If a herb spills onto a second page, it is
re-rendered with a "compact" and then a "tight" style. If it still doesn't
fit, the script warns you to trim that entry's text in herbs.yaml.
"""
from __future__ import annotations

import argparse
import sys
import unicodedata
from datetime import date
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"

EDIBLE_LABELS = {
    "eat": "EAT IT",
    "discard": "DISCARD BEFORE SERVING",
    "optional": "EAT OR DISCARD",
}

REQUIRED = {
    "": ["id", "hanzi", "pinyin", "english", "part_used", "categories",
         "sensory", "health", "kitchen", "pairings"],
    "sensory": ["appearance", "aroma_taste", "tcm_nature"],
    "health": ["function", "interactions", "avoid_when", "dosage"],
    "kitchen": ["prep", "pot_timing", "edible", "edible_note"],
    "pairings": ["dishes", "synergies", "storage"],
}

# Simple botanical sprig (stem + leaves + root tendrils), pure 1px black strokes.
PLACEHOLDER_SVG = """
<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" fill="none"
     stroke="#000" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
  <path d="M50 92 C50 70 49 48 52 14"/>
  <path d="M51 66 C38 62 28 52 24 40 C36 42 46 50 51 66 Z"/>
  <path d="M51 52 C63 48 72 38 76 26 C64 28 54 36 51 52 Z"/>
  <path d="M52 34 C43 30 37 22 36 12 C45 16 51 24 52 34 Z"/>
  <path d="M51 80 C60 76 68 68 71 58 C62 60 54 68 51 80 Z"/>
  <path d="M38 47 L51 60 M64 34 L52 45 M43 19 L52 29 M64 64 L52 74"/>
  <path d="M50 92 C44 95 38 94 33 97 M50 92 C56 95 62 94 67 97 M50 92 L50 98"/>
</svg>
"""


# ---------------------------------------------------------------------------
# Data loading & validation
# ---------------------------------------------------------------------------
def load_data(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or "herbs" not in data:
        sys.exit(f"✗ {path}: expected a top-level `herbs:` list")
    return data


def validate(data: dict, base_dir: Path) -> list[str]:
    """Return a list of human-readable problems (empty = OK).
    Also resolves each herb's image path to a file:// URI (or None)."""
    problems: list[str] = []
    cat_keys = {c["key"] for c in data.get("categories", [])}
    seen: set[str] = set()

    for i, h in enumerate(data["herbs"]):
        label = h.get("id") or f"herb #{i + 1}"
        for section, fields in REQUIRED.items():
            block = h if section == "" else (h.get(section) or {})
            for fld in fields:
                if block.get(fld) in (None, "", []):
                    where = f"{section}.{fld}" if section else fld
                    problems.append(f"{label}: missing `{where}`")

        if h.get("id") in seen:
            problems.append(f"{label}: duplicate id")
        seen.add(h.get("id"))

        for c in h.get("categories") or []:
            if c not in cat_keys:
                problems.append(f"{label}: unknown category `{c}` "
                                f"(define it under `categories:`)")

        edible = (h.get("kitchen") or {}).get("edible")
        if edible and edible not in EDIBLE_LABELS:
            problems.append(f"{label}: kitchen.edible must be one of "
                            f"{', '.join(EDIBLE_LABELS)} (got `{edible}`)")

        # Image: explicit path, else auto-detect images/<id>.png, else placeholder.
        h["image_uri"] = None
        img = (h.get("image") or "").strip()
        candidate = base_dir / (img or f"images/{h.get('id')}.png")
        if candidate.is_file():
            h["image_uri"] = candidate.resolve().as_uri()
        elif img:
            problems.append(f"{label}: image not found: {img} (using placeholder)")

        h.setdefault("pairings", {}).setdefault("notes", "")
        h.setdefault("alt_hanzi", "")
    return problems


def pinyin_sort_key(herb: dict) -> tuple[str, str]:
    """Alphabetical by pinyin, ignoring tone marks (Chén Pí → "chen pi")."""
    plain = "".join(c for c in unicodedata.normalize("NFD", herb["pinyin"])
                    if not unicodedata.combining(c))
    return plain.casefold(), herb["id"]


def build_index_groups(data: dict) -> list[dict]:
    """Group herbs under each category (YAML order). Uncategorized → 'Other'."""
    groups = []
    for cat in data.get("categories", []):
        members = [h for h in data["herbs"] if cat["key"] in (h.get("categories") or [])]
        if members:
            groups.append({**cat, "herbs": members})
    orphans = [h for h in data["herbs"] if not h.get("categories")]
    if orphans:
        groups.append({"key": "other", "name": "Other", "hanzi": "其他", "herbs": orphans})
    return groups


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
# Index layouts, roomiest first. The build steps to the next one whenever an
# index page spills over; past the last, the index just flows onto more pages.
AZ_COLS = [1, 2, 3]       # A–Z index columns (1 column also shows English)
DISH_COLS = [3, 4, 6]     # by-dish herbs per row (6 drops the pinyin)


def render_html(data: dict, compact: set[str], tight: set[str],
                az_level: int = 0, dish_level: int = 0) -> str:
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True,
                      undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    return env.get_template("guide.html.j2").render(
        title=data.get("title", "Chinese Culinary Herbs"),
        subtitle=data.get("subtitle", ""),
        updated=date.today().isoformat(),   # build date, shown on the index page
        css=(TEMPLATES / "guide.css").read_text(encoding="utf-8"),
        herbs=data["herbs"],
        index_groups=build_index_groups(data),
        edible_labels=EDIBLE_LABELS,
        placeholder_svg=PLACEHOLDER_SVG,
        compact=compact,
        tight=tight,
        az_cols=AZ_COLS[az_level],
        dish_cols=DISH_COLS[dish_level],
    )


def index_overflows(document, first_herb: str) -> tuple[bool, bool]:
    """(A–Z index spills past one page, by-dish index spills past one page)."""
    start = {}
    for page_no, page in enumerate(document.pages):
        for anchor in page.anchors:
            start.setdefault(anchor, page_no)
    az_end = start.get("by-dish", 0)
    dish_end = start.get(first_herb, len(document.pages))
    return az_end - start.get("index", 0) > 1, dish_end - az_end > 1


def find_overflows(document, herb_ids: list[str]) -> list[str]:
    """A herb overflows if the next herb (or the closing page) starts >1 page later."""
    start = {}
    for page_no, page in enumerate(document.pages):
        for anchor in page.anchors:
            if anchor in herb_ids + ["end"] and anchor not in start:
                start[anchor] = page_no
    total = start.get("end", len(document.pages))
    over = []
    for i, hid in enumerate(herb_ids):
        nxt = start.get(herb_ids[i + 1], total) if i + 1 < len(herb_ids) else total
        if nxt - start.get(hid, 0) > 1:
            over.append(hid)
    return over


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("-d", "--data", default=ROOT / "herbs.yaml", type=Path)
    ap.add_argument("-o", "--output", default=ROOT / "Chinese_Herbs_Guide.pdf", type=Path)
    ap.add_argument("--html", type=Path, help="also write the intermediate HTML here")
    ap.add_argument("--strict", action="store_true",
                    help="fail on validation problems or page overflow")
    args = ap.parse_args()

    # Imported lazily so `--help` works even if native libs are missing.
    try:
        from weasyprint import HTML
    except OSError as e:  # missing pango/cairo on macOS
        sys.exit(f"✗ WeasyPrint can't load its native libraries ({e}).\n"
                 f"  Run: brew install pango   (see README → Setup)")

    data = load_data(args.data)
    problems = validate(data, args.data.parent)
    for p in problems:
        print(f"⚠ {p}")
    if problems and args.strict:
        return 1

    # Herb pages, the A–Z index and each by-dish group all follow pinyin order.
    data["herbs"].sort(key=pinyin_sort_key)
    herb_ids = [h["id"] for h in data["herbs"]]
    compact: set[str] = set()
    tight: set[str] = set()

    az_level = dish_level = 0
    # Render → detect overflow → densify the offenders → re-render.
    # Herb pages: normal → compact → tight. Index pages: step through
    # AZ_COLS / DISH_COLS until each fits one page (or we run out of levels).
    for _ in range(8):
        html = render_html(data, compact, tight, az_level, dish_level)
        doc = HTML(string=html, base_url=str(args.data.parent)).render()
        over = find_overflows(doc, herb_ids)
        az_over, dish_over = index_overflows(doc, herb_ids[0])
        escalated = False
        if az_over and az_level < len(AZ_COLS) - 1:
            az_level += 1; escalated = True
        if dish_over and dish_level < len(DISH_COLS) - 1:
            dish_level += 1; escalated = True
        for hid in over:
            if hid not in compact:
                compact.add(hid); escalated = True
            elif hid not in tight:
                tight.add(hid); escalated = True
        if not escalated:
            break

    if args.html:
        args.html.write_text(html, encoding="utf-8")

    doc.write_pdf(args.output)
    print(f"✓ Wrote {args.output.name}: {len(doc.pages)} pages, "
          f"{len(herb_ids)} herbs")
    print(f"  · index layout: A–Z in {AZ_COLS[az_level]} column(s), "
          f"by-dish {DISH_COLS[dish_level]} per row")
    if az_over or dish_over:
        which = " and ".join(n for n, o in (("A–Z", az_over), ("by-dish", dish_over)) if o)
        print(f"  · {which} index continues onto a second page (densest layout reached)")
    for hid in sorted(compact - tight):
        print(f"  · {hid}: used compact layout to fit one page")
    for hid in sorted(tight):
        print(f"  · {hid}: used tight layout to fit one page")
    if over:
        print(f"⚠ Still overflowing (trim text in herbs.yaml): {', '.join(over)}")
        return 1 if args.strict else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
