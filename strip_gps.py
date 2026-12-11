#!/usr/bin/env python3
"""
strip_gps.py: find and remove location (GPS) metadata from photos.

    python strip_gps.py --check            # every image tracked by git; exit 1 if any has GPS
    python strip_gps.py --check a.jpg      # just these files
    python strip_gps.py --fix a.jpg b.png  # remove GPS in place

Used by the pre-commit hook (.githooks/pre-commit, --fix on staged images) and
by the publish workflow (--check on everything), so location data never lands
in the public repo.

What counts as location data:
  - the EXIF GPS block (phones write this)
  - GPS fields in an XMP packet (some editors copy location there)

How it's removed:
  - JPEG: only the metadata is rewritten (piexif), so the image data is
    untouched. An XMP packet that mentions GPS is dropped.
  - PNG: re-saved without the GPS block (PNG is lossless, nothing degrades).
  - HEIC/WebP/other: can't be cleaned losslessly here, so --fix refuses;
    convert to JPEG or PNG first.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image

try:  # iPhone .heic support for --check
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".tif", ".tiff"}
GPS_IFD = 0x8825
XMP_GPS = re.compile(rb"(exif:)?GPS(Latitude|Longitude|Altitude|Position)", re.I)
XMP_HEADER = b"http://ns.adobe.com/xap/1.0/\x00"


def tracked_images() -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True,
                         capture_output=True).stdout.decode()
    return [ROOT / f for f in out.split("\0") if Path(f).suffix.lower() in IMAGE_EXTS]


def gps_reasons(path: Path) -> list[str]:
    """Why this file carries location data (empty list = clean)."""
    reasons = []
    try:
        with Image.open(path) as im:
            if im.getexif().get_ifd(GPS_IFD):
                reasons.append("EXIF GPS")
            xmp = im.info.get("xmp") or im.info.get("XML:com.adobe.xmp") or b""
            if isinstance(xmp, str):
                xmp = xmp.encode()
            if XMP_GPS.search(xmp):
                reasons.append("XMP GPS")
    except Exception as e:  # unreadable = can't vouch for it
        reasons.append(f"unreadable ({e.__class__.__name__})")
    if not reasons and path.suffix.lower() in {".jpg", ".jpeg"}:
        # Belt and braces: scan the raw XMP segment too.
        if any(XMP_GPS.search(seg) for seg in jpeg_xmp_segments(path.read_bytes())):
            reasons.append("XMP GPS")
    return reasons


def jpeg_segments(data: bytes):
    """Yield (start, end, marker) for each JPEG header segment, up to image data."""
    i = 2  # after SOI
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker == 0xDA:  # start of scan: compressed image data follows
            return
        length = int.from_bytes(data[i + 2:i + 4], "big")
        yield i, i + 2 + length, marker
        i += 2 + length


def jpeg_xmp_segments(data: bytes) -> list[bytes]:
    return [data[s:e] for s, e, m in jpeg_segments(data)
            if m == 0xE1 and data[s + 4:s + 4 + len(XMP_HEADER)] == XMP_HEADER]


def fix_jpeg(path: Path) -> None:
    import piexif
    data = path.read_bytes()
    # Drop XMP packets that mention GPS (keep any others, e.g. motion-photo info).
    keep, last = bytearray(data[:2]), 2
    for s, e, m in jpeg_segments(data):
        keep += data[last:s]
        is_xmp = m == 0xE1 and data[s + 4:s + 4 + len(XMP_HEADER)] == XMP_HEADER
        if not (is_xmp and XMP_GPS.search(data[s:e])):
            keep += data[s:e]
        last = e
    keep += data[last:]
    path.write_bytes(bytes(keep))
    # Remove the EXIF GPS block, rewriting only the EXIF segment.
    try:
        ex = piexif.load(str(path))
    except Exception:
        ex = None
    if ex and (ex.get("GPS") or piexif.ImageIFD.GPSTag in ex["0th"]):
        ex["GPS"] = {}
        ex["0th"].pop(piexif.ImageIFD.GPSTag, None)
        piexif.insert(piexif.dump(ex), str(path))


def fix_png(path: Path) -> None:
    with Image.open(path) as im:
        im.load()
        exif = im.getexif()
        exif.pop(GPS_IFD, None)
        info = {k: v for k, v in im.info.items() if k in ("dpi", "icc_profile", "gamma")}
        img = im.copy()
    img.save(path, exif=exif.tobytes() if len(exif) else b"", **info)


def main() -> int:
    ap = argparse.ArgumentParser(description="Find / remove GPS metadata in photos")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="report; exit 1 if any GPS found")
    mode.add_argument("--fix", action="store_true", help="remove GPS in place")
    ap.add_argument("files", nargs="*", type=Path,
                    help="images to process (default with --check: all tracked images)")
    args = ap.parse_args()

    files = [f if f.is_absolute() else Path.cwd() / f for f in args.files]
    files = [f for f in files if f.suffix.lower() in IMAGE_EXTS]
    if args.check and not args.files:
        files = tracked_images()

    bad = 0
    for f in files:
        name = f.relative_to(ROOT) if f.is_relative_to(ROOT) else f
        reasons = gps_reasons(f)
        if not reasons:
            continue
        if args.check:
            print(f"✗ {name}: {', '.join(reasons)}")
            bad += 1
            continue
        ext = f.suffix.lower()
        if ext in {".jpg", ".jpeg"}:
            fix_jpeg(f)
        elif ext == ".png":
            fix_png(f)
        else:
            print(f"✗ {name}: has location data and can't be cleaned losslessly "
                  f"({ext}). Convert it to .jpg or .png first.")
            bad += 1
            continue
        left = gps_reasons(f)
        if left:
            print(f"✗ {name}: still has {', '.join(left)} after cleaning")
            bad += 1
        else:
            print(f"✓ {name}: removed {', '.join(reasons)}")

    if args.check:
        print(f"{'✗' if bad else '✓'} {len(files)} image(s) checked, "
              f"{bad} with location data")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
