#!/usr/bin/env python3
"""
dish_prompt.py: print the picture prompt for a recipe and copy it to the
clipboard, ready to paste into the Gemini app.

    python dish_prompt.py daikon-beef-rib-soup        (or: make dish-prompt ID=…)
    python dish_prompt.py --missing                   (or: make dish-prompts)
        every recipe that has no dish picture yet, one prompt per recipe

The prompt = templates/dish_photo_prompt.txt.j2 (shared style) filled with the
recipe's `photo:` details from recipes.yaml. Save the generated picture as
photos/dishes/<recipe-id>.jpg (or .png); the recipe build picks it up.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parent
FIELDS = ("vessel", "contents", "garnish", "sides", "exclude", "steam")


def render(r: dict) -> str | None:
    p = {k: None for k in FIELDS} | (r.get("photo") or {})
    missing = [k for k in ("vessel", "contents") if not p.get(k)]
    if missing:
        print(f"Recipe `{r['id']}` needs photo.{' and photo.'.join(missing)} in recipes.yaml")
        return None
    env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                      undefined=StrictUndefined, keep_trailing_newline=False)
    return " ".join(env.get_template("dish_photo_prompt.txt.j2")
                    .render(r=r, p=p).split())          # one tidy paragraph


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[2])
        return 1
    rid = sys.argv[1]
    recipes = (yaml.safe_load((ROOT / "recipes.yaml").read_text(encoding="utf-8"))
               or {}).get("recipes") or []

    if rid == "--missing":
        from missing_photos import find
        todo = [r for r in recipes if not (r.get("image") or "").strip()
                and not find(ROOT / "photos" / "dishes", r["id"])]
        for r in todo:
            text = render(r)
            if text:
                print(f"## {r['name']}\nSave as: photos/dishes/{r['id']}.jpg\n\n{text}\n")
        print(f"{len(todo)} recipe(s) without a dish picture.")
        return 0

    r = next((x for x in recipes if x.get("id") == rid), None)
    if r is None:
        print(f"No recipe `{rid}`. Known: {', '.join(x['id'] for x in recipes)}")
        return 1
    text = render(r)
    if text is None:
        return 1
    print(text)
    try:
        subprocess.run(["pbcopy"], input=text.encode(), check=True)
        print(f"\n✓ Copied to clipboard. Save the picture as photos/dishes/{rid}.jpg")
    except (OSError, subprocess.CalledProcessError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
