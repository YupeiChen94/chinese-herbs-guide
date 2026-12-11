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

## Making herb sketches (optional)

Photograph the dried herb on plain white paper in soft daylight. Save each
photo in `photos/` named after the herb's `id` (`.jpg`, `.png` or iPhone
`.heic`), then convert them all and rebuild:

```bash
photos/huang-qi.heic           # → line sketch (default)
photos/gou-qi.stipple.jpg      # ".stipple" in the name → dotted style
make sketches                  # converts everything in photos/, then rebuilds the PDF
```

To redo a single herb with different settings:

```bash
.venv/bin/python prep_sketch.py photos/hong-zao.jpg hong-zao --mode stipple --strength 1.4
make pdf
```

The script crops to the subject, sizes it for the Visual ID box (414×375 px at
300 dpi), and saves a 1-bit PNG. Use `--strength 0.5–2.0` to adjust ink
density. Use `--no-crop` if background detection cuts off part of the herb.
The `photos/` folder is git-ignored. Only the processed sketches in `images/`
are committed.

## Project layout

```
build_guide.py         YAML → HTML → PDF, with validation + one-page auto-fit
prep_sketch.py         photo → 1-bit line/stipple sketch
herbs.yaml             your data (6 starter herbs)
templates/guide.html.j2  page structure (index + herb page grid)
templates/guide.css      e-ink styles, page size, fonts
images/                processed sketches (<id>.png)
```

> Traditional culinary reference only, not medical advice. If you take
> prescription medication, are pregnant or nursing, or have a chronic
> condition, check with your doctor or a licensed TCM practitioner.
