#!/usr/bin/env python3
"""
prep_sketch.py: turn phone photos of dried herbs into crisp 1-bit
black-and-white sketches for the guide's Visual ID box.

All per-photo settings (crop, rotation, style, ink amount) live in
`sketches.yaml`, which is tracked in git. The original photos in `photos/`
are never modified, so every sketch can be regenerated from scratch with the
same result.

    python prep_sketch.py                      # (re)build every sketch in sketches.yaml
    python prep_sketch.py hong-zao gou-qi      # just these
    python prep_sketch.py hong-zao --strength 1.4          # try a setting (not saved)
    python prep_sketch.py hong-zao --strength 1.4 --save   # …and save it to sketches.yaml
    python prep_sketch.py hong-zao --preview   # also write a color preview of the crop

Pipeline per photo:
    original → crop (fractions) → rotate → find herb vs background
             → trim → resize to box → line / stipple → images/<id>.png

Modes
  line     pencil-style sketch (color-dodge), plus a bold outline (default)
  stipple  dotted halftone (Floyd–Steinberg dither), good for textured items
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
import yaml
from PIL import Image, ImageFilter, ImageOps

# iPhone photos are HEIC by default; pillow-heif teaches Pillow to open them.
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "sketches.yaml"
PHOTO_EXTS = (".jpg", ".jpeg", ".png", ".heic", ".JPG", ".JPEG", ".PNG", ".HEIC")

# Visual ID box in the PDF: about 1.38 × 1.25 in inside its border.
# At the Paperwhite's 300 ppi that is about 410 × 370 px.
BOX_IN = (1.38, 1.25)

DEFAULTS = {
    "mode": "line",       # line | stipple
    "strength": 1.0,      # ink amount: 0.5 (light) – 2.0 (heavy)
    "crop": None,         # [left, top, right, bottom] as fractions of the photo
    "rotate": 0,          # degrees; + = counter-clockwise, − = clockwise
    "shadow": True,       # try to drop soft gray shadows from the outline
    "cutoff": 1.0,        # background cut-off multiplier (see header below)
}

CONFIG_HEADER = """\
# =============================================================================
#  Photo → sketch settings (read by prep_sketch.py / `make sketches`)
# =============================================================================
#  One entry per herb id. The original photo is photos/<id>.jpg|.png|.heic
#  (or set `photo:`). The photo itself is never edited. These settings are
#  re-applied every time, so sketches can always be regenerated from scratch.
#
#    crop:      [left, top, right, bottom] as fractions of the original photo
#               (0 = left/top edge, 1 = right/bottom edge). Applied first.
#    rotate:    degrees after cropping; + counter-clockwise, − clockwise.
#    mode:      line (pencil outline) | stipple (dotted shading)
#    strength:  ink amount, 0.5 (light) – 2.0 (heavy). Default 1.0.
#    shadow:    true = try to drop soft gray shadows (default). false if the
#               herb itself is gray and parts go missing.
#    cutoff:    how different from the background a pixel must be to count as
#               herb. Default 1.0. Raise (1.3) if bits of table show up in the
#               sketch; lower (0.7) if pale parts of the herb go missing.
#
#  Crops work best with a little plain background around the herb on every
#  side: the background color is sampled from the crop's edges.
#
#  Tip: try a value with  `python prep_sketch.py <id> --strength 1.3`,
#  then add --save to write it here.
# =============================================================================
"""


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
def load_config() -> dict[str, dict]:
    if not CONFIG.is_file():
        return {}
    data = yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
    return {str(k): (v or {}) for k, v in data.items()}


def save_config(cfg: dict[str, dict]) -> None:
    """Write sketches.yaml in a stable, readable layout (one block per herb)."""
    lines = [CONFIG_HEADER]
    for hid in sorted(cfg):
        lines.append(f"{hid}:")
        for key in ("photo", "crop", "rotate", "mode", "strength", "shadow", "cutoff"):
            if key in cfg[hid] and cfg[hid][key] is not None:
                val = cfg[hid][key]
                if isinstance(val, list):
                    val = "[" + ", ".join(f"{x:g}" for x in val) + "]"
                elif isinstance(val, bool):
                    val = "true" if val else "false"
                elif isinstance(val, float):
                    val = f"{val:g}"
                lines.append(f"  {key}: {val}")
        lines.append("")
    CONFIG.write_text("\n".join(lines), encoding="utf-8")


def find_photo(hid: str, entry: dict) -> Path:
    if entry.get("photo"):
        return ROOT / entry["photo"]
    for ext in PHOTO_EXTS:
        p = ROOT / "photos" / f"{hid}{ext}"
        if p.is_file():
            return p
    raise FileNotFoundError(f"no photo for `{hid}` (expected photos/{hid}.jpg/.png/.heic)")


# ---------------------------------------------------------------------------
# Image processing
# ---------------------------------------------------------------------------
def subject_mask(rgb: Image.Image, shadow: bool, cutoff: float) -> Image.Image:
    """Mask (L, 255 = herb) of the single main object on a plain background.

    1. Background color = median of a thin strip along the crop's edges.
    2. A pixel is "probably herb" if it is clearly brighter than the background
       (pale herbs), more colorful (dates, goji, peel), or more textured.
       Cut-offs adapt to how much the background strip itself varies
       (vignetting, color cast, marble veins).
    3. Soft shadows (darker, nearly colorless, smooth) are excluded.
    4. GrabCut refines that rough outline (it may trim it, never grow it),
       then we keep the largest blob and fill small holes.
    """
    small = rgb.copy()
    small.thumbnail((640, 640))
    bgr = cv2.cvtColor(np.asarray(small), cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    h, w = lab.shape[:2]
    b = max(3, min(h, w) // 30)
    ring = np.zeros((h, w), bool)
    ring[:b] = ring[-b:] = True
    ring[:, :b] = ring[:, -b:] = True

    bg = np.median(lab[ring], axis=0)
    L = lab[..., 0]
    dL = cv2.GaussianBlur(L, (0, 0), 1.5) - bg[0]                       # brightness
    dC = cv2.GaussianBlur(np.hypot(lab[..., 1] - bg[1], lab[..., 2] - bg[2]),
                          (0, 0), 1.5)                                  # color
    mu = cv2.blur(L, (7, 7))
    tex = np.sqrt(np.maximum(cv2.blur(L * L, (7, 7)) - mu * mu, 0))    # texture

    k = float(cutoff)
    tL = max(18, np.percentile(dL[ring], 90) + 8) * k
    tC = max(7, np.percentile(dC[ring], 90) * 1.6 + 2) * k
    tT = max(np.median(tex[ring]) * 2.5 + 2.5, np.percentile(tex[ring], 90) * 1.5) * k
    rough = (dL > tL) | (dC > tC) | (tex > tT)
    shade = (dL < -5) & (dC < 15) & (tex < tT + 1.5)
    if shadow:
        rough &= ~shade
    ell = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))
    rough = cv2.morphologyEx(rough.astype(np.uint8) * 255, cv2.MORPH_CLOSE, ell(9))
    rough = cv2.morphologyEx(rough, cv2.MORPH_OPEN, ell(5))
    rough = np.asarray(largest_blob(Image.fromarray(rough))) > 0
    if not rough.any():
        return Image.new("L", rgb.size, 255)          # give up: keep whole crop

    # GrabCut refinement, seeded from the rough outline.
    m = np.full((h, w), cv2.GC_PR_BGD, np.uint8)
    m[rough] = cv2.GC_PR_FGD
    core = cv2.erode(rough.astype(np.uint8), ell(25)) > 0
    m[core & ((dL > tL + 4) | (dC > tC + 3))] = cv2.GC_FGD
    if shadow:
        m[shade & ~core] = cv2.GC_BGD
    m[ring] = cv2.GC_BGD
    bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.setRNGSeed(0)   # GrabCut is randomized; fixed seed = same sketch every run
    cv2.grabCut(bgr, m, None, bgd, fgd, 5, cv2.GC_INIT_WITH_MASK)
    fg = np.isin(m, (cv2.GC_FGD, cv2.GC_PR_FGD))
    fg &= cv2.dilate(rough.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    fg = cv2.morphologyEx(fg.astype(np.uint8) * 255, cv2.MORPH_CLOSE, ell(5))
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, ell(5))
    img = largest_blob(Image.fromarray(fg))
    return img.resize(rgb.size, Image.Resampling.BILINEAR).point(lambda v: 255 * (v > 127))


def largest_blob(mask: Image.Image, max_hole: float = 0.08) -> Image.Image:
    """Keep the biggest connected region; fill only SMALL holes inside it
    (a big "hole" is usually background trapped by a stray edge)."""
    m = (np.asarray(mask) > 0).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n <= 1:
        return Image.fromarray(m * 255)
    keep = (lab == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    area = int(keep.sum())
    h, w = keep.shape
    n2, lab2, stats2, _ = cv2.connectedComponentsWithStats(1 - keep, connectivity=4)
    for i in range(1, n2):
        x, y, bw, bh, a = stats2[i]
        inside = x > 0 and y > 0 and x + bw < w and y + bh < h
        if inside and a < max_hole * area:
            keep[lab2 == i] = 1
    return Image.fromarray(keep * 255)


def bbox_with_pad(mask: Image.Image, pad_frac: float = 0.05) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = mask.getbbox() or (0, 0, *mask.size)
    pad = int(max(x1 - x0, y1 - y0) * pad_frac)
    return (max(0, x0 - pad), max(0, y0 - pad),
            min(mask.width, x1 + pad), min(mask.height, y1 + pad))


def sketch_line(gray: Image.Image, mask: Image.Image, strength: float) -> Image.Image:
    """Pencil sketch: color-dodge gray over blurred inverse, then threshold.
    A thick outline traced from the subject mask keeps the silhouette readable."""
    g = np.asarray(gray, dtype=float)
    blur = np.asarray(ImageOps.invert(gray).filter(
        ImageFilter.GaussianBlur(radius=max(2, gray.width / 120))), dtype=float)
    dodge = np.clip(g * 255.0 / np.maximum(255.0 - blur, 1), 0, 255)
    ink = dodge < 255 - 22 / max(0.3, strength)   # more strength → more strokes
    outline = np.asarray(mask.filter(ImageFilter.FIND_EDGES)
                         .filter(ImageFilter.MaxFilter(3))) > 0
    m = np.asarray(mask) > 0
    out = np.where((ink & m) | outline, 0, 255).astype(np.uint8)
    return Image.fromarray(out).filter(ImageFilter.MedianFilter(3)).convert("1")


def sketch_stipple(gray: Image.Image, mask: Image.Image, strength: float) -> Image.Image:
    """Halftone stipple: boost contrast, set midtones by strength, then dither."""
    g = ImageOps.autocontrast(gray, cutoff=2)
    gamma = 0.75 * max(0.3, strength)          # more strength → darker
    g = g.point([int(255 * (i / 255) ** gamma) for i in range(256)])
    g = Image.composite(g, Image.new("L", g.size, 255), mask)   # white bg
    dots = g.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
    outline = mask.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    dots.paste(0, mask=outline)
    return dots


def process(hid: str, s: dict, dpi: int, preview_dir: Path | None) -> Path:
    src = find_photo(hid, s)
    img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")

    if s["crop"]:
        l, t, r, b = s["crop"]
        img = img.crop((round(l * img.width), round(t * img.height),
                        round(r * img.width), round(b * img.height)))
    img.thumbnail((2000, 2000))                       # speed; plenty of detail

    # Find the herb BEFORE rotating, so the background sample along the
    # edges is real table, not the fill color added by rotation.
    mask = subject_mask(img, s["shadow"], s["cutoff"])
    if s["rotate"]:
        img = img.rotate(s["rotate"], resample=Image.Resampling.BICUBIC,
                         expand=True, fillcolor=(255, 255, 255))
        mask = mask.rotate(s["rotate"], resample=Image.Resampling.NEAREST,
                           expand=True, fillcolor=0)
    box = bbox_with_pad(mask)
    img, mask = img.crop(box), mask.crop(box)

    if preview_dir:                                   # color check of crop + mask
        pv = img.copy()
        pv.paste((255, 255, 255), mask=ImageOps.invert(mask))
        pv.thumbnail((800, 800))
        pv.save(preview_dir / f"{hid}.preview.jpg", quality=85)

    # Resize to the final pixel size BEFORE thresholding so strokes stay crisp.
    tw, th = round(BOX_IN[0] * dpi), round(BOX_IN[1] * dpi)
    scale = min(tw / img.width, th / img.height)
    size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    gray = ImageOps.autocontrast(img.convert("L").resize(size, Image.Resampling.LANCZOS),
                                 cutoff=1)
    mask = mask.resize(size, Image.Resampling.NEAREST)

    art = (sketch_stipple if s["mode"] == "stipple" else sketch_line)(
        gray, mask, float(s["strength"]))
    canvas = Image.new("1", (tw, th), 1)              # pure white
    canvas.paste(art, ((tw - size[0]) // 2, (th - size[1]) // 2))
    out = ROOT / "images" / f"{hid}.png"
    out.parent.mkdir(exist_ok=True)
    canvas.save(out, dpi=(dpi, dpi), optimize=True)
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Photos → e-ink sketches (settings in sketches.yaml)")
    ap.add_argument("ids", nargs="*", help="herb ids (default: every entry in sketches.yaml)")
    ap.add_argument("--mode", choices=["line", "stipple"])
    ap.add_argument("--strength", type=float, help="ink amount 0.5–2.0")
    ap.add_argument("--crop", type=float, nargs=4, metavar=("L", "T", "R", "B"),
                    help="crop box as fractions, e.g. --crop 0.2 0.3 0.8 0.7")
    ap.add_argument("--rotate", type=float, help="degrees, + counter-clockwise")
    ap.add_argument("--cutoff", type=float,
                    help="background cut-off multiplier: >1 drops table bits, <1 keeps pale parts")
    ap.add_argument("--no-shadow", action="store_true", help="keep gray shadow areas")
    ap.add_argument("--save", action="store_true",
                    help="write the given options into sketches.yaml for these ids")
    ap.add_argument("--preview", action="store_true",
                    help="also write photos/previews/<id>.preview.jpg (color, cropped)")
    ap.add_argument("--dpi", type=int, default=300)
    args = ap.parse_args()

    cfg = load_config()
    ids = args.ids or sorted(cfg)
    if not ids:
        print("Nothing to do: add entries to sketches.yaml or pass herb ids.")
        return 1

    overrides = {k: v for k, v in {
        "mode": args.mode, "strength": args.strength,
        "crop": list(args.crop) if args.crop else None,
        "rotate": args.rotate, "cutoff": args.cutoff,
        "shadow": False if args.no_shadow else None,
    }.items() if v is not None}
    if overrides and not args.ids:
        print("Options like --strength need explicit herb ids.")
        return 1

    preview_dir = None
    if args.preview:
        preview_dir = ROOT / "photos" / "previews"
        preview_dir.mkdir(parents=True, exist_ok=True)

    failed = 0
    for hid in ids:
        entry = {**cfg.get(hid, {}), **overrides}
        settings = {**DEFAULTS, **entry}
        try:
            out = process(hid, settings, args.dpi, preview_dir)
        except Exception as e:  # keep going with the other herbs
            print(f"✗ {hid}: {e}")
            failed += 1
            continue
        tag = ", ".join(f"{k}={v}" for k, v in entry.items() if k != "photo") or "defaults"
        print(f"✓ images/{out.name}  ({tag})")
        if args.save:
            cfg[hid] = entry

    if args.save:
        save_config(cfg)
        print(f"  Saved settings to {CONFIG.name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
