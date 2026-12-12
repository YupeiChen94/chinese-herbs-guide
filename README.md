# Chinese Culinary Herbs: Kindle Reference Guide

A small pipeline that turns `herbs.yaml` into **`Chinese_Herbs_Guide.pdf`**, an
e-ink-optimized reference built for the **Kindle Paperwhite 6.8" (11th gen)**.

- One herb per page. The page is 4.1 × 5.8 in with 0.25 in margins, so you never zoom or pan.
- Page 1 is a clickable A–Z index (by pinyin). Page 2 groups the herbs by dish type. Every herb page has a "← Index" link back to page 1.
- Herb pages follow the same A–Z order, whatever order they have in `herbs.yaml`.
- The design is pure black on pure white with 1 pt rules, using Noto Serif/Sans CJK for sharp hanzi and pinyin tones.

```
herbs.yaml ──► build_guide.py ──(Jinja2 + templates/)──► WeasyPrint ──► Chinese_Herbs_Guide.pdf
photo.jpg  ──► prep_sketch.py ──► images/<id>.png  (auto-detected by the build)
```

## Setup (macOS, one time)

```bash
cd chinese-herbs-guide
make setup     # brew install pango (if needed), create .venv, pip install -r requirements.txt
make fonts     # brew install --cask font-noto-serif-cjk-sc font-noto-sans-cjk-sc
```

Manual equivalent:

```bash
brew install pango                                   # WeasyPrint's text engine
brew install --cask font-noto-serif-cjk-sc font-noto-sans-cjk-sc
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

If the Noto fonts are missing, the stylesheet falls back to macOS CJK fonts
(Songti / PingFang / Hiragino Sans GB). Noto looks noticeably crisper on e-ink.

## Build the PDF

```bash
make pdf                 # or: .venv/bin/python build_guide.py
make preview             # build + open in Preview
make strict              # fail if a field is missing or a herb overflows its page
.venv/bin/python build_guide.py --html preview.html   # dump HTML to debug layout
```

Index pages adapt automatically: the A–Z index goes from 1 column (with
English names) to 2 or 3 columns, and the by-dish index from 3 to 4 or 6
herbs per row, whichever is the roomiest layout that fits one page. With
many herbs the index simply continues onto a second page.

The build checks that **every herb fits on one page**. If one spills over, the
build re-renders it with a slightly smaller "compact" style, then a "tight"
style, and tells you. If it still overflows, trim that entry's text.

## Put it on the Kindle

- **USB (recommended):** copy `Chinese_Herbs_Guide.pdf` into the Kindle's `documents/` folder.
- **Send to Kindle:** email or upload it as a PDF, and don't choose "convert". Converting re-flows the text and breaks the one-page layout.

On the Kindle, open the PDF and tap a herb name on page 1 (A–Z) or page 2 (by dish)
to jump to its page. Tap "← Index" in the top-right corner to go back.

## Editing herbs

Each herb in `herbs.yaml` has the same fields. The header comment in that file
lists them all. Notes:

- **`categories`**: keys from the top-level `categories:` list. They control which index section(s) a herb appears under. Add your own sections there.
- **`kitchen.edible`**: one of `eat`, `discard` or `optional`. It renders as an outlined, inverted, or dashed flag.
- **`pairings.notes`**: your own recipe tweaks. Shows "—" when empty.
- **`image`**: optional. If empty, the build uses `images/<id>.png` when that file exists. Otherwise it draws a placeholder.
- Keep text short. Each field should be 1–3 lines on the page.

## Making herb sketches

Photograph each herb on a plain surface in soft daylight. Save the originals
in `photos/` named after the herb's `id` (`.jpg`, `.png` or `.heic`, e.g.
`photos/huang-qi.jpg`). **The photos are never edited.** All adjustments live
in `sketches.yaml` (tracked in git) and are re-applied on every run:

```yaml
huang-qi:
  crop: [0.15, 0.31, 0.97, 0.7]   # left, top, right, bottom (fractions of the photo)
  rotate: -4                      # degrees; + counter-clockwise, − clockwise
  strength: 1.5                   # ink amount 0.5 (light) – 2.0 (heavy)
  mode: line                      # line | stipple
```

```bash
make sketches                    # regenerate every images/<id>.png from photos/, then rebuild PDF
make sketch ID=hong-zao          # one herb, plus a color preview in photos/previews/

# Try a setting without saving it…
.venv/bin/python prep_sketch.py hong-zao --strength 1.3
# …then keep it (writes sketches.yaml):
.venv/bin/python prep_sketch.py hong-zao --strength 1.3 --save
```

Other options: `--crop L T R B`, `--rotate DEG`, `--mode line|stipple`,
`--cutoff 1.3` (if bits of table show up) or `0.7` (if pale parts of the herb
go missing), and `--no-shadow` (keep gray areas that were removed as shadow).
Leave a little plain background around the herb when cropping: the
background color is sampled from the crop's edges.

## Recipes → Cozyla calendar

Cozyla has no API. Its Meals app can only **Import Recipe** from a public web
page (details and test results: `docs/cozyla-integration.md`). So recipes
live in `recipes.yaml`, and `build_recipes.py` turns each one into a web page
with schema.org Recipe markup, which Cozyla's importer reads (tested: title,
ingredients and steps all come through).

Pushing to `main` republishes the pages to GitHub Pages in about a minute:

- Recipe list: https://yupeichen94.github.io/chinese-herbs-guide/
- One recipe: `https://yupeichen94.github.io/chinese-herbs-guide/recipes/<id>.html`

**Recipe format** (full reference at the top of `recipes.yaml`): ingredients
are plain text, or a tagged guide herb, or a named group:

```yaml
ingredients:
  - 1 tbsp neutral cooking oil
  - herb: huang-qi          # → "3–4 slices astragalus root (黄芪 Huáng Qí)"
    amount: 3–4 slices
  - group: Dipping sauce
    items: [2 tbsp light soy sauce, 1 tsp Chinkiang black vinegar]
```

The page's "Herbs in this recipe" notes (nature, cautions, eat or remove) are
built from the tagged herbs, so editing `herbs.yaml` updates every recipe on
the next push. Cozyla imports only the title, picture, ingredients and steps,
so the imported version gets two extra final steps: the recipe's notes, and
each herb's one-line `caution_short`. `make recipes` warns if a plain-text ingredient mentions a
guide herb without tagging it.

**Add a recipe:** add it to `recipes.yaml`, commit and push. Open the recipe
list (link above), copy the recipe's **Cozyla import link**, and paste it in
Cozyla → **Meals → Recipe → Import Recipe**.

**Update a recipe:** edit `recipes.yaml` (or a herb it uses) and push. Its
import link gets a new `?v=` code: Cozyla caches each URL, so the old link
would return the old recipe. In Cozyla, **delete the old copy**, then import
the new link from the recipe list.

- Keep each recipe's `id` (its URL) and `name` stable.
- **Dish pictures:** `make dish-prompt ID=<recipe-id>` copies a picture prompt
  to the clipboard. It combines the shared style in
  `templates/dish_photo_prompt.txt.j2` (lighting, angle, 4:3, no text) with
  the recipe's `photo:` details in `recipes.yaml`. Paste it into the Gemini
  app, then save the result as `photos/dishes/<recipe-id>.jpg` (or `.png`).
  `make dish-prompts` prints the prompts for every recipe still missing a
  picture.
  The build uses that file automatically: resized, metadata (including GPS)
  stripped. Cozyla imports it as the recipe picture.
- `make serve` previews the pages on this Mac at http://localhost:8000/. Cozyla
  can't import from it: its importer runs on Cozyla's servers.

## Photo privacy (GPS)

Phone photos usually record where they were taken. A **pre-commit hook**
(`.githooks/pre-commit`, enabled by `make setup`) removes GPS/location
metadata from every photo you commit and re-stages the cleaned file. For JPEGs
only the metadata is rewritten, so the picture is unchanged. HEIC/WebP files
with location data are refused; convert them to JPEG or PNG first. The publish
workflow also runs `strip_gps.py --check` and won't publish if any tracked
photo still has location data. Run `make gps-check` to check by hand.

## Project layout

```
build_guide.py         YAML → HTML → PDF, with validation + one-page auto-fit
prep_sketch.py         photos/ + sketches.yaml → 1-bit line/stipple sketches
herbs.yaml             herb data
recipes.yaml           recipe data → build_recipes.py → site/
dish_prompt.py         recipe → picture prompt (templates/dish_photo_prompt.txt.j2)
strip_gps.py           find / remove GPS metadata in photos (pre-commit hook + CI)
missing_photos.py      `make missing-photos`: herbs/recipes still needing pictures
list_recipe_urls.py    `make urls`: every Cozyla import link, flags ones not live yet
sketches.yaml          per-photo crop / rotate / ink settings
templates/guide.html.j2  page structure (index + herb page grid)
templates/guide.css      e-ink styles, page size, fonts
images/                generated sketches (<id>.png)
photos/                original photos (tracked; previews/ is ignored)
```

> Traditional culinary reference only, not medical advice. If you take
> prescription medication, are pregnant or nursing, or have a chronic
> condition, check with your doctor or a licensed TCM practitioner.
