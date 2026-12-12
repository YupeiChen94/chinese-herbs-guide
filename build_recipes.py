#!/usr/bin/env python3
"""
build_recipes.py: render recipes.yaml into a small static website, one page
per recipe, each with schema.org Recipe JSON-LD for recipe importers such as
Cozyla's "Import Recipe" (Meals app).

    python build_recipes.py                                  # -> site/
    python build_recipes.py --base-url http://192.168.1.20:8000/
    python build_recipes.py --base-url https://<user>.github.io/<repo>/

--base-url is the address the site will be reached at. Importers need it for
absolute `url` / `image` links. Without it, links are relative (fine for
browsing, but some importers then miss the picture).

Output:
    site/index.html                 list of recipes
    site/recipes/<id>.html          one page per recipe (URL = recipe id)
    site/images/<id>.jpg            recipe photo, resized, metadata stripped
    site/style.css
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from PIL import Image, ImageOps

# Short web labels for herbs.yaml kitchen.edible (the herb's own note follows).
POT_LABELS = {"eat": "Edible", "discard": "Remove before serving", "optional": "Optional"}

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"

REQUIRED = ["id", "name", "description", "category", "yield",
            "prep_minutes", "cook_minutes", "ingredients", "steps"]


def iso_duration(minutes: int) -> str:
    """90 -> 'PT1H30M' (ISO 8601, as schema.org expects)."""
    h, m = divmod(int(minutes), 60)
    return "PT" + (f"{h}H" if h else "") + (f"{m}M" if m or not h else "")


def human_duration(minutes: int) -> str:
    h, m = divmod(int(minutes), 60)
    if not h:
        return f"{m} min"
    return f"{h} h" + (f" {m} min" if m else "")


def load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def herb_ingredient_text(item: dict, herb: dict) -> str:
    """{herb: huang-qi, amount: 3–4 slices, note: rinsed}
    -> '3–4 slices astragalus root (黄芪 Huáng Qí), rinsed'"""
    name = item.get("name") or herb.get("ingredient_name") or herb["english"]
    text = f"{item.get('amount', '')} {name} ({herb['hanzi']} {herb['pinyin']})".strip()
    return text + (f", {item['note']}" if item.get("note") else "")


def normalize_ingredients(raw: list, herbs: dict[str, dict], label: str,
                          problems: list[str]) -> list[dict]:
    """Turn the YAML ingredient list into groups:
        [{"name": None | "Dipping sauce", "items": [{"text", "herb"}]}]

    Accepted items:
        - plain text                      "1 tbsp neutral oil"
        - a herb from herbs.yaml          {herb: gou-qi, amount: 1 tbsp, note: rinsed}
        - a named group of the above      {group: Dipping sauce, items: [...]}
    Items before the first group belong to an unnamed main group.
    """
    groups = [{"name": None, "items": []}]

    def add(item, group):
        if isinstance(item, str):
            group["items"].append({"text": item.strip(), "herb": None})
            hit = mentions_herb(item, herbs)
            if hit:
                problems.append(f"{label}: ingredient \"{item.strip()}\" looks like "
                                f"{herbs[hit]['hanzi']} — write it as `herb: {hit}` so "
                                f"its notes stay in sync")
        elif isinstance(item, dict) and "herb" in item:
            hid = item["herb"]
            if hid in herbs and not herbs[hid]["health"].get("caution_short"):
                problems.append(f"{label}: herb `{hid}` has no health.caution_short in "
                                f"herbs.yaml (Cozyla gets its long avoid_when instead)")
            if hid not in herbs:
                problems.append(f"{label}: unknown herb id `{hid}` (not in herbs.yaml)")
                group["items"].append({"text": str(item.get("amount", "")) + f" {hid}",
                                       "herb": None})
            else:
                group["items"].append({"text": herb_ingredient_text(item, herbs[hid]),
                                       "herb": hid})
        else:
            problems.append(f"{label}: can't read ingredient {item!r}")

    for item in raw or []:
        if isinstance(item, dict) and "group" in item:
            g = {"name": str(item["group"]), "items": []}
            for sub in item.get("items") or []:
                add(sub, g)
            # Cozyla reads ingredients from the visible page as one flat list,
            # so each grouped line carries its group: "… (for dipping sauce)".
            # Cozyla's parser can't handle nested parentheses (it leaves a stray
            # ")"), so "Name (note)" becomes "name, note" in the suffix.
            short = re.sub(r"\s*\(([^()]*)\)", r", \1", g["name"]).strip()
            short = short[0].lower() + short[1:]
            suffix = f" ({short})" if short.startswith("to ") else f" (for {short})"
            for it in g["items"]:
                it["text"] += suffix
            groups.append(g)
        else:
            add(item, groups[0])
    for g in groups:
        for it in g["items"]:
            it["text"] = cozyla_numbers(it["text"])
    return [g for g in groups if g["items"]]


FRACTIONS = {"½": ".5", "¼": ".25", "¾": ".75"}


def cozyla_numbers(text: str) -> str:
    """Cozyla squashes mixed numbers ("2½" and even "2 1/2" both import as
    "21/2"), so ingredient amounts use decimals: "2½" → "2.5"."""
    return re.sub(r"(\d)\s*([½¼¾])", lambda m: m.group(1) + FRACTIONS[m.group(2)], text)


UNIT_WORDS = set("""
    a an of to the about few drops drop pinch handful tsp tbsp teaspoon tablespoon
    cup cups lb lbs oz g kg ml l inch inches slice slices piece pieces head heads
    clove cloves link links whole small medium large thumb-sized sized plus more
    light dark neutral fresh cold hot toasted lean optional extra
    """.split())


def cozyla_name(text: str) -> str:
    """Roughly the ingredient name Cozyla keeps: no amount, unit, adjectives,
    (notes) or anything after the first comma. It merges lines whose names
    match, dropping all but one amount, so names must be unique per recipe."""
    t = re.sub(r"\([^()]*\)", " ", text.lower()).split(",")[0].split(" or ")[0]
    words = [w for w in re.findall(r"[a-z][a-z'-]*", t) if w not in UNIT_WORDS]
    return " ".join(w[:-1] if w.endswith("s") and len(w) > 3 else w for w in words)


def nested_parens(text: str) -> bool:
    depth = 0
    for c in text:
        depth += (c == "(") - (c == ")")
        if depth > 1:
            return True
    return False


def mentions_herb(text: str, herbs: dict[str, dict]) -> str | None:
    """Herb id if plain text names a guide herb (by hanzi or ingredient name)."""
    low = text.lower()
    for hid, h in herbs.items():
        names = [h["hanzi"], *(h.get("alt_hanzi") or "").split()]
        if h.get("ingredient_name"):
            names.append(h["ingredient_name"].lower())
        if any(n and (n in text or n in low) for n in names):
            return hid
    return None


def find_dish_photo(r: dict) -> str:
    """Explicit `image:`, else photos/dishes/<id>.jpg|.jpeg|.png|.webp if present."""
    img = (r.get("image") or "").strip()
    if img:
        return img
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        cand = Path("photos") / "dishes" / f"{r.get('id')}{ext}"
        if (ROOT / cand).is_file():
            return str(cand)
    return ""


def validate(recipes: list[dict], herbs: dict[str, dict]) -> list[str]:
    problems, seen = [], set()
    for i, r in enumerate(recipes):
        label = r.get("id") or f"recipe #{i + 1}"
        for fld in REQUIRED:
            if r.get(fld) in (None, "", []):
                problems.append(f"{label}: missing `{fld}`")
        if r.get("id") in seen:
            problems.append(f"{label}: duplicate id")
        seen.add(r.get("id"))
        if r.get("herbs"):
            problems.append(f"{label}: `herbs:` is no longer used; tag herb "
                            f"ingredients with `herb: <id>` instead")
        r["ingredient_groups"] = normalize_ingredients(
            r.get("ingredients"), herbs, label, problems)
        names: dict[str, str] = {}
        for g in r["ingredient_groups"]:
            for it in g["items"]:
                n = cozyla_name(it["text"])
                # Cozyla also merged "scallion" into "scallion pancake": flag a
                # name whose words all appear in another line's name.
                def swallowed(a: str, b: str) -> bool:
                    # a's words sit inside b as a modifier ("scallion" in
                    # "scallion pancake"); a shared head noun ("oil" / "sesame
                    # oil") is fine, Cozyla keeps those apart.
                    return (set(a.split()) < set(b.split())
                            and a.split()[-1] != b.split()[-1])
                clash = next((m for m in names if n and (m == n or swallowed(n, m)
                              or swallowed(m, n))), None)
                if clash:
                    problems.append(f"{label}: Cozyla may merge \"{names[clash]}\" and "
                                    f"\"{it['text']}\" (\"{clash}\" vs \"{n}\"); combine "
                                    f"them or name one differently")
                names.setdefault(n, it["text"])
                if re.match(r"(about\s+)?[\d–-]*\d\.\d", it["text"], re.I):
                    problems.append(f"{label}: \"{it['text']}\" starts with a mixed "
                                    f"number; Cozyla shows 2.5 as \"21/2\". Use a whole "
                                    f"number (round it, or switch unit: oz, fl oz)")
                if not re.match(r"(about |pinch|a few |[\d½⅓⅔¼¾⅛])", it["text"], re.I):
                    problems.append(f"{label}: \"{it['text']}\" has no amount up front; "
                                    f"Cozyla may drop it. Start with a number "
                                    f"(\"1 small handful …\", \"3 drops …\")")
                elif "optional" in it["text"].lower() and not re.match(
                        r"[\d½⅓⅔¼¾⅛]", it["text"]):
                    problems.append(f"{label}: \"{it['text']}\" is optional with a vague "
                                    f"amount; Cozyla dropped such lines. Give a number")
                lead = re.sub(r"\([^()]*\)", "", it["text"]).split(",")[0]
                if (re.search(r",.*\bplus \d+ (more )?\w*\s*for\b", it["text"])
                        or re.search(r"\bper (serving|bowl)\b", lead)) \
                        and not re.match(r"1 serving\b", str(r.get("yield", ""))):
                    problems.append(f"{label}: \"{it['text']}\" gives a per-serving or "
                                    f"\"plus N for …\" amount; Cozyla keeps only the first "
                                    f"number. Lead with the recipe total")
                if re.match(r"(about\s+)?[\d–-]+\s*(g|kg|ml)\b", it["text"]):
                    problems.append(f"{label}: \"{it['text']}\" starts with a metric "
                                    f"amount; Cozyla converts it to odd ounces "
                                    f"(15 g → \"529/1000 oz\"). Use cups/pieces")
                if re.search(r"\([^)]*\d+\s*(tsp|tbsp|cup)", it["text"]):
                    problems.append(f"{label}: \"{it['text']}\" has a tsp/tbsp/cup amount "
                                    f"in parentheses; Cozyla may use it as the quantity")
                if nested_parens(it["text"]):
                    problems.append(f"{label}: nested parentheses in \"{it['text']}\" "
                                    f"(Cozyla imports a stray \")\"); reword it")
        for n, st in enumerate(r.get("steps") or [], 1):
            st = " ".join(str(st).split())
            if too_long_step(st):
                problems.append(f"{label}: step {n} is {len(st)} characters with "
                                f"{len(sentences(st))} sentences; Cozyla will split it "
                                f"mid-thought. Make it one sentence or ≤{STEP_LIMIT} "
                                f"characters (split it into separate steps)")
        img = find_dish_photo(r)
        if img and not img.startswith(("http://", "https://")) and not (ROOT / img).is_file():
            problems.append(f"{label}: image not found: {img}")
    return problems


def export_image(src: str, rid: str, out_dir: Path) -> str:
    """Copy a local photo into the site as a ≤1600px JPEG with no metadata
    (so no GPS location leaks onto the web). Returns the site-relative path."""
    im = ImageOps.exif_transpose(Image.open(ROOT / src)).convert("RGB")
    im.thumbnail((1600, 1600))
    out_dir.mkdir(parents=True, exist_ok=True)
    im.save(out_dir / f"{rid}.jpg", quality=85, optimize=True)  # no exif= → none saved
    return f"images/{rid}.jpg"


def recipe_jsonld(r: dict, page_url: str | None, image_url: str | None) -> str:
    desc = r["description"].strip()
    if r.get("name_zh"):
        desc += f" ({r['name_zh']})"
    data = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": r["name"],
        "description": desc,
        "recipeCategory": r["category"],
        "recipeCuisine": r.get("cuisine", "Chinese"),
        "recipeYield": str(r["yield"]),
        "prepTime": iso_duration(r["prep_minutes"]),
        "cookTime": iso_duration(r["cook_minutes"]),
        "totalTime": iso_duration(int(r["prep_minutes"]) + int(r["cook_minutes"])),
        # Cozyla shows one flat list, so grouped items carry their group name.
        "recipeIngredient": [i["text"] for g in r["ingredient_groups"]
                             for i in g["items"]],
        "recipeInstructions": [{"@type": "HowToStep", "text": t}
                               for t in importer_steps(r)],
        "keywords": ", ".join(r.get("keywords_list", [])),
    }
    if r.get("name_zh"):
        data["alternateName"] = r["name_zh"]
    if page_url:
        data["url"] = page_url
    if image_url:
        data["image"] = [image_url]
    # Indented for readability; "</" escaped so it can't end the <script> early.
    return json.dumps(data, ensure_ascii=False, indent=2).replace("</", "<\\/")


# Cozyla splits a long step (somewhere past ~240 characters) into one step per
# sentence, which strands half-sentences like "Let it cool completely." Keep
# every step either one sentence or at most this long.
STEP_LIMIT = 200


def sentences(text: str) -> list[str]:
    return [t for t in re.split(r"(?<=[.!?])\s+", text.strip()) if t]


def too_long_step(text: str) -> bool:
    return len(text) > STEP_LIMIT and len(sentences(text)) > 1


def packed(prefix: str, text: str) -> list[str]:
    """`prefix + text` as one or more steps, split at sentence ends so each
    stays within STEP_LIMIT (a single long sentence is left whole)."""
    chunks: list[str] = []
    for sent in sentences(text):
        if chunks and len(chunks[-1]) + 1 + len(sent) <= STEP_LIMIT:
            chunks[-1] += " " + sent
        else:
            chunks.append(prefix + sent)
    return chunks


def importer_steps(r: dict) -> list[str]:
    """Steps as sent to importers. Cozyla imports only the title, picture,
    ingredients and steps, so notes and herb cautions ride along as extra
    final steps (the web page shows them in their own sections)."""
    steps = [" ".join(str(s).split()) for s in r["steps"]]
    if r.get("notes"):
        steps += packed("Note: ", " ".join(str(r["notes"]).split()))
    for h in r.get("herb_info") or []:
        caution = h["health"].get("caution_short") or h["health"]["avoid_when"]
        # No link: Cozyla shows URLs as plain, unclickable text.
        steps += packed(f"Herb note, {h['hanzi']} {h.get('ingredient_name') or h['english']}: ",
                        " ".join(caution.split()))
    return steps


def main() -> int:
    ap = argparse.ArgumentParser(description="recipes.yaml → static recipe site")
    ap.add_argument("--base-url", default="",
                    help="public root of the site, e.g. http://192.168.1.20:8000/")
    ap.add_argument("-o", "--out", type=Path, default=ROOT / "site")
    ap.add_argument("--strict", action="store_true", help="fail on validation problems")
    args = ap.parse_args()

    base = args.base_url.rstrip("/") + "/" if args.base_url else ""
    recipes = load_yaml(ROOT / "recipes.yaml").get("recipes") or []
    herbs = {h["id"]: h for h in load_yaml(ROOT / "herbs.yaml").get("herbs", [])}

    problems = validate(recipes, herbs)
    for p in problems:
        print(f"⚠ {p}")
    if problems and args.strict:
        return 1

    # Fresh output folder each build, so deleted recipes don't linger.
    if args.out.exists():
        shutil.rmtree(args.out)
    (args.out / "recipes").mkdir(parents=True)
    shutil.copy(TEMPLATES / "recipes.css", args.out / "style.css")
    # Hand-written extra files (e.g. diagnostic pages) are published as-is.
    if (ROOT / "static").is_dir():
        shutil.copytree(ROOT / "static", args.out, dirs_exist_ok=True)

    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True,
                      undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    page_t = env.get_template("recipe.html.j2")

    for r in recipes:
        r.setdefault("name_zh", "")
        r.setdefault("notes", "")
        # Herbs come from the tagged ingredients (first mention order), so the
        # notes on the page always match the ingredient list and herbs.yaml.
        hids = list(dict.fromkeys(i["herb"] for g in r["ingredient_groups"]
                                  for i in g["items"] if i["herb"]))
        r["herb_info"] = [{**herbs[h], "edible_label": POT_LABELS.get(
            herbs[h]["kitchen"]["edible"], "")} for h in hids]
        r["keywords_list"] = ["Chinese herbal cooking"] + [
            f"{h['english']} ({h['hanzi']})" for h in r["herb_info"]]
        r["cook_label"] = human_duration(r["cook_minutes"])
        r["total_label"] = human_duration(int(r["prep_minutes"]) + int(r["cook_minutes"]))

        img = find_dish_photo(r)
        if img.startswith(("http://", "https://")):
            rel, abs_img = img, img
        elif img and (ROOT / img).is_file():
            rel = export_image(img, r["id"], args.out / "images")
            abs_img = base + rel if base else None
        else:
            rel, abs_img = None, None
        # Page lives in recipes/, so a site-relative image needs "../".
        r["image_url"] = abs_img or (f"../{rel}" if rel else None)

        page_url = f"{base}recipes/{r['id']}.html" if base else None
        r["jsonld"] = recipe_jsonld(r, page_url, abs_img)
        html = page_t.render(r=r)
        (args.out / "recipes" / f"{r['id']}.html").write_text(html, encoding="utf-8")
        # Cozyla caches each URL it imports, so the import link carries a
        # version tag that changes whenever the page content changes
        # (recipe edits, or edits to any herb it uses).
        r["version"] = hashlib.sha256(html.encode()).hexdigest()[:8]
        r["import_url"] = f"{page_url or 'recipes/' + r['id'] + '.html'}?v={r['version']}"

    (args.out / "index.html").write_text(
        env.get_template("recipes_index.html.j2").render(
            recipes=recipes, updated=date.today().isoformat()),
        encoding="utf-8")

    shown = args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out
    print(f"✓ Wrote {len(recipes)} recipe page(s) to {shown}/")
    print("  Cozyla import links (change whenever a recipe changes):")
    for r in recipes:
        print(f"  {r['import_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
