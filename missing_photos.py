#!/usr/bin/env python3
"""
missing_photos.py: list what still needs a picture.   (make missing-photos)

  Herbs (herbs.yaml)
    - no photo yet          → take one, save as photos/<id>.jpg
    - photo but no sketch   → add an entry to sketches.yaml, run `make sketches`
  Recipes (recipes.yaml)
    - no dish picture       → `make dish-prompt ID=<id>`, save as photos/dishes/<id>.jpg
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
EXTS = (".jpg", ".jpeg", ".png", ".heic", ".webp")


def find(folder: Path, stem: str) -> Path | None:
    for ext in EXTS + tuple(e.upper() for e in EXTS):
        if (folder / f"{stem}{ext}").is_file():
            return folder / f"{stem}{ext}"
    return None


def main() -> int:
    herbs = yaml.safe_load((ROOT / "herbs.yaml").read_text(encoding="utf-8"))["herbs"]
    sketches = yaml.safe_load((ROOT / "sketches.yaml").read_text(encoding="utf-8")) or {}
    no_photo, no_sketch = [], []
    for h in sorted(herbs, key=lambda h: h["id"]):
        label = f"{h['id']:<14} {h['hanzi']}  {h['english']}"
        explicit = (h.get("image") or "").strip()
        has_sketch = (ROOT / explicit).is_file() if explicit else (ROOT / "images" / f"{h['id']}.png").is_file()
        if has_sketch:
            continue
        if find(ROOT / "photos", h["id"]):
            no_sketch.append(label + ("" if h["id"] in sketches else "   (not in sketches.yaml)"))
        else:
            no_photo.append(label)

    recipes = (yaml.safe_load((ROOT / "recipes.yaml").read_text(encoding="utf-8")) or {}).get("recipes") or []
    no_dish = [f"{r['id']:<36} {r['name']}" for r in recipes
               if not (r.get("image") or "").strip() and not find(ROOT / "photos" / "dishes", r["id"])]

    def section(title: str, items: list[str], hint: str) -> None:
        print(f"{title}: {len(items)}")
        for i in items:
            print(f"  · {i}")
        if items:
            print(f"    → {hint}")
        print()

    section("Herbs with no photo", no_photo, "photograph on plain paper, save as photos/<id>.jpg")
    section("Herbs with a photo but no sketch", no_sketch,
            "add the id to sketches.yaml (crop etc.), then `make sketches`")
    section("Recipes with no dish picture", no_dish,
            "`make dish-prompt ID=<id>`, save the result as photos/dishes/<id>.jpg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
