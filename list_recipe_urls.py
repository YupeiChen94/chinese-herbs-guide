#!/usr/bin/env python3
"""
list_recipe_urls.py: print every recipe's Cozyla import link.   (make urls)

Builds the pages (into a temp folder) with the GitHub Pages address, so the
?v= links are exactly the ones the published site shows. Then checks the live
site: a link marked "not live yet" belongs to a change you haven't pushed (or
that's still deploying), so Cozyla would import the old version.

  python list_recipe_urls.py [--base-url URL] [--offline]
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
ORDER = ["Breakfast", "Main", "Soup", "Dessert"]


def pages_url() -> str:
    """https://<user>.github.io/<repo>/ from the git remote."""
    remote = subprocess.run(["git", "-C", str(ROOT), "remote", "get-url", "origin"],
                            capture_output=True, text=True).stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+)/(.+?)(?:\.git)?$", remote)
    if not m:
        sys.exit("Can't work out the GitHub Pages address; pass --base-url.")
    return f"https://{m.group(1).lower()}.github.io/{m.group(2)}/"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--base-url", help="site root (default: GitHub Pages from the git remote)")
    ap.add_argument("--offline", action="store_true", help="don't check the live site")
    args = ap.parse_args()
    base = (args.base_url or pages_url()).rstrip("/") + "/"

    with tempfile.TemporaryDirectory() as tmp:
        out = subprocess.run([sys.executable, str(ROOT / "build_recipes.py"),
                              "--base-url", base, "--out", tmp],
                             capture_output=True, text=True)
    if out.returncode:
        print(out.stdout + out.stderr)
        return out.returncode
    links = {m.group(1): m.group(0) for m in
             re.finditer(r"\S+/recipes/([\w-]+)\.html\?v=[0-9a-f]+", out.stdout)}

    live = None
    if not args.offline:
        try:
            with urllib.request.urlopen(base, timeout=10) as resp:
                live = resp.read().decode("utf-8", "replace")
        except OSError as e:
            print(f"(couldn't reach {base}: {e}; skipping the live check)\n")

    recipes = yaml.safe_load((ROOT / "recipes.yaml").read_text(encoding="utf-8"))["recipes"]
    cats = [c for c in ORDER if any(r["category"] == c for r in recipes)]
    cats += sorted({r["category"] for r in recipes} - set(ORDER))
    stale = 0
    for cat in cats:
        print(f"{cat}{'' if cat.endswith('s') else 's'}")
        for r in (r for r in recipes if r["category"] == cat):
            url = links[r["id"]]
            flag = ""
            if live is not None and url not in live:
                flag, stale = "   ⚠ not live yet", stale + 1
            print(f"  {r['name']}{flag}\n    {url}")
        print()
    if stale:
        print(f"⚠ {stale} link(s) not live yet: push, wait for the Pages run, then run this again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
