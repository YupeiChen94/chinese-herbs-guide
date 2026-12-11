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
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from PIL import Image, ImageOps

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
        for hid in r.get("herbs") or []:
            if hid not in herbs:
                problems.append(f"{label}: unknown herb id `{hid}` (not in herbs.yaml)")
        img = (r.get("image") or "").strip()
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
        "recipeIngredient": [str(i).strip() for i in r["ingredients"]],
        "recipeInstructions": [{"@type": "HowToStep", "text": str(s).strip()}
                               for s in r["steps"]],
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

    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True,
                      undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    page_t = env.get_template("recipe.html.j2")

    for r in recipes:
        r.setdefault("name_zh", "")
        r.setdefault("notes", "")
        r["herb_info"] = [herbs[h] for h in r.get("herbs") or [] if h in herbs]
        r["keywords_list"] = ["Chinese herbal cooking"] + [
            f"{h['english']} ({h['hanzi']})" for h in r["herb_info"]]
        r["cook_label"] = human_duration(r["cook_minutes"])
        r["total_label"] = human_duration(int(r["prep_minutes"]) + int(r["cook_minutes"]))

        img = (r.get("image") or "").strip()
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
        (args.out / "recipes" / f"{r['id']}.html").write_text(
            page_t.render(r=r), encoding="utf-8")

    (args.out / "index.html").write_text(
        env.get_template("recipes_index.html.j2").render(
            recipes=recipes, updated=date.today().isoformat()),
        encoding="utf-8")

    print(f"✓ Wrote {len(recipes)} recipe page(s) to {args.out.relative_to(ROOT)}/")
    for r in recipes:
        print(f"  {base or ''}recipes/{r['id']}.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
