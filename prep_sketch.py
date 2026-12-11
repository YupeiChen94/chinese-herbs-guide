#!/usr/bin/env python3
"""
prep_sketch.py: turn a phone photo of a dried herb into a crisp 1-bit
black-and-white sketch sized for the guide's Visual ID box.

    python prep_sketch.py photo.jpg huang-qi            # -> images/huang-qi.png
    python prep_sketch.py photo.jpg hong-zao --mode stipple
    python prep_sketch.py photo.jpg gou-qi --strength 1.4 --no-crop

Best results come from shooting the herb on plain white paper in soft daylight,
filling most of the frame, with no hard shadows.

Modes
  line     pencil-style sketch (color-dodge), plus a bold outline (default)
  stipple  dotted halftone (Floyd–Steinberg dither), good for textured items
           like dates and goji

The build picks up images/<id>.png automatically, so you don't need to edit
herbs.yaml (setting `image:` explicitly also works).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

# iPhone photos are HEIC by default; pillow-heif teaches Pillow to open them.
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent

# Visual ID box in the PDF: about 1.38 × 1.25 in inside its border.
# At the Paperwhite's 300 ppi that is about 410 × 370 px.
BOX_IN = (1.38, 1.25)


def subject_mask(gray: np.ndarray) -> np.ndarray:
    """Boolean mask of 'not background'. Assumes a plain, roughly uniform
    background: estimate it from the border pixels, then Otsu-threshold
    the difference."""
    h, w = gray.shape
    b = max(4, min(h, w) // 40)
    border = np.concatenate([gray[:b].ravel(), gray[-b:].ravel(),
                             gray[:, :b].ravel(), gray[:, -b:].ravel()])
    diff = np.abs(gray.astype(np.int16) - int(np.median(border))).astype(np.uint8)
    t = max(otsu(diff), 18)                      # floor ignores paper grain
    mask = Image.fromarray(((diff > t) * 255).astype(np.uint8))
    # Close small gaps, then drop speckles.
    k = max(3, (min(h, w) // 150) | 1)
    mask = mask.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k))
    mask = mask.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
    return np.array(mask) > 0


def otsu(img: np.ndarray) -> int:
    """Otsu's threshold for a uint8 array (no OpenCV needed)."""
    hist = np.bincount(img.ravel(), minlength=256).astype(float)
    p = hist / hist.sum()
    omega, mu = np.cumsum(p), np.cumsum(p * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        sigma = (mu[-1] * omega - mu) ** 2 / (omega * (1 - omega))
    return int(np.nanargmax(sigma))


def crop_to(mask: np.ndarray, pad_frac: float = 0.06) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return 0, 0, mask.shape[1], mask.shape[0]
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    pad = int(max(x1 - x0, y1 - y0) * pad_frac)
    return (max(0, x0 - pad), max(0, y0 - pad),
            min(mask.shape[1], x1 + pad), min(mask.shape[0], y1 + pad))


def sketch_line(gray: Image.Image, mask: Image.Image, strength: float) -> Image.Image:
    """Pencil sketch: color-dodge gray over blurred inverse, then threshold.
    A thick outline traced from the subject mask keeps the silhouette readable."""
    g = np.asarray(gray, dtype=float)
    blur = np.asarray(ImageOps.invert(gray).filter(
        ImageFilter.GaussianBlur(radius=max(2, gray.width / 120))), dtype=float)
    dodge = np.clip(g * 255.0 / np.maximum(255.0 - blur, 1), 0, 255)
    # Lower cut-off = fewer, darker strokes; `strength` pushes more ink.
    cut = 255 - 22 * strength
    ink = dodge < cut
    outline = np.asarray(mask.filter(ImageFilter.FIND_EDGES)
                         .filter(ImageFilter.MaxFilter(3))) > 0
    m = np.asarray(mask) > 0
    out = np.where((ink & m) | outline, 0, 255).astype(np.uint8)
    # Remove isolated single-pixel noise.
    return Image.fromarray(out).filter(ImageFilter.MedianFilter(3)).convert("1")


def sketch_stipple(gray: Image.Image, mask: Image.Image, strength: float) -> Image.Image:
    """Halftone stipple: boost contrast, lighten midtones, then dither."""
    g = ImageOps.autocontrast(gray, cutoff=2)
    gamma = 1.0 / max(0.3, strength)          # >1 strength → darker
    lut = [int(255 * (i / 255) ** (0.75 * gamma)) for i in range(256)]
    g = g.point(lut)
    g = Image.composite(g, Image.new("L", g.size, 255), mask)   # white bg
    dots = g.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
    outline = mask.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    dots.paste(0, mask=outline)
    return dots


def main() -> None:
    ap = argparse.ArgumentParser(description="Photo → e-ink sketch for the herb guide")
    ap.add_argument("photo", type=Path, help="input photo (jpg/png/heic)")
    ap.add_argument("herb_id", help="herb id from herbs.yaml, e.g. huang-qi")
    ap.add_argument("--mode", choices=["line", "stipple"], default="line")
    ap.add_argument("--strength", type=float, default=1.0,
                    help="ink amount, 0.5 (light) – 2.0 (heavy); default 1.0")
    ap.add_argument("--dpi", type=int, default=300, help="output resolution")
    ap.add_argument("--no-crop", action="store_true",
                    help="keep the full frame (skip background detection crop)")
    ap.add_argument("-o", "--out", type=Path,
                    help="output path (default images/<herb_id>.png)")
    args = ap.parse_args()

    out = args.out or ROOT / "images" / f"{args.herb_id}.png"
    out.parent.mkdir(parents=True, exist_ok=True)

    img = ImageOps.exif_transpose(Image.open(args.photo)).convert("L")
    img.thumbnail((2000, 2000))                      # speed; plenty of detail
    gray = np.asarray(img)

    mask = subject_mask(gray) if not args.no_crop else np.ones_like(gray, bool)
    box = crop_to(mask) if not args.no_crop else (0, 0, img.width, img.height)
    img = img.crop(box)
    mask_img = Image.fromarray((mask * 255).astype(np.uint8)).crop(box)

    # Resize to the final pixel size BEFORE thresholding so strokes stay crisp.
    tw, th = (round(BOX_IN[0] * args.dpi), round(BOX_IN[1] * args.dpi))
    scale = min(tw / img.width, th / img.height)
    size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    img = img.resize(size, Image.Resampling.LANCZOS)
    mask_img = mask_img.resize(size, Image.Resampling.NEAREST)
    img = ImageOps.autocontrast(img, cutoff=1)

    art = (sketch_stipple if args.mode == "stipple" else sketch_line)(
        img, mask_img, args.strength)

    canvas = Image.new("1", (tw, th), 1)             # pure white
    canvas.paste(art, ((tw - size[0]) // 2, (th - size[1]) // 2))
    canvas.save(out, dpi=(args.dpi, args.dpi), optimize=True)
    try:
        shown = out.relative_to(ROOT)
    except ValueError:
        shown = out
    print(f"✓ {shown}  ({tw}×{th}px @ {args.dpi}dpi, {args.mode})")
    print("  Rebuild the guide to see it:  make pdf")


if __name__ == "__main__":
    main()
