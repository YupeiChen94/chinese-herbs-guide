#!/usr/bin/env python3
"""
dish_prompt.py: print the picture prompt for a recipe and copy it to the
clipboard, ready to paste into the Gemini app.

    python dish_prompt.py daikon-beef-rib-soup        (or: make dish-prompt ID=…)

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


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[2])
        return 1
    rid = sys.argv[1]
    recipes = (yaml.safe_load((ROOT / "recipes.yaml").read_text(encoding="utf-8"))
               or {}).get("recipes") or []
    r = next((x for x in recipes if x.get("id") == rid), None)
    if r is None:
        print(f"No recipe `{rid}`. Known: {', '.join(x['id'] for x in recipes)}")
        return 1
    p = {k: None for k in FIELDS} | (r.get("photo") or {})
    missing = [k for k in ("vessel", "contents") if not p.get(k)]
    if missing:
        print(f"Recipe `{rid}` needs photo.{' and photo.'.join(missing)} in recipes.yaml")
        return 1

    env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                      undefined=StrictUndefined, keep_trailing_newline=False)
    text = " ".join(env.get_template("dish_photo_prompt.txt.j2")
                    .render(r=r, p=p).split())          # one tidy paragraph
    print(text)
    try:
        subprocess.run(["pbcopy"], input=text.encode(), check=True)
        print(f"\n✓ Copied to clipboard. Save the picture as photos/dishes/{rid}.jpg")
    except (OSError, subprocess.CalledProcessError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
