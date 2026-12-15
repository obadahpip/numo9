#!/usr/bin/env python3
"""Generate the Numo9 app icon, splash and notification icon (Y-04-T06).

    python3 mobile/scripts/gen_brand_assets.py           # write mobile/assets/*.png
    python3 mobile/scripts/gen_brand_assets.py --check   # CI: fail when a file is missing,
                                                         # out of date or breaks a store rule
    python3 mobile/scripts/gen_brand_assets.py --preview DIR   # also write a contact sheet of
                                                               # every iOS / Android size

Original artwork: the Numo9 mark of the web logo (``frontend/src/web/layout/Logo.tsx`` — black
"N9" on the brand-yellow square) redrawn here from straight lines and circles, so no font file or
third-party mark is involved and the output is the same on every machine. Colours come from the
brand tokens (``docs/design/brand-tokens.md``): yellow ``#FFD100``, black ``#111111``, dark
yellow ``#7A5C00`` (the text-safe yellow, used as the Android notification accent).

One 1024 px master per role; Xcode and the Android build derive every device size from it
(Expo SDK 58: single-size iOS app icon, adaptive-icon layers per density). Needs Pillow
(already a backend dependency: ``backend/requirements/base.txt``).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ASSETS = Path(__file__).resolve().parents[1] / "assets"
YELLOW = (0xFF, 0xD1, 0x00)
BLACK = (0x11, 0x11, 0x11)
WHITE = (0xFF, 0xFF, 0xFF)
DARK_YELLOW = (0x7A, 0x5C, 0x00)
SUPERSAMPLE = 4

# iOS sizes Xcode derives from the 1024 master (points × scale), shown in the preview sheet.
IOS_SIZES = (20, 29, 40, 58, 60, 76, 80, 87, 120, 152, 167, 180, 1024)
# Android launcher sizes per density (48 dp) and the 108 dp adaptive layer.
ANDROID_SIZES = (48, 72, 96, 144, 192)
ADAPTIVE_SAFE_ZONE = 66 / 108  # diameter of the circle every launcher mask keeps


# ---- the mark ---------------------------------------------------------------------------------
# Glyphs are drawn in "em" units: cap height = 1.0, origin at the top-left of the glyph box.
STROKE = 0.21
N_WIDTH = 0.80
NINE_WIDTH = 0.66
GAP = 0.12
MARK_WIDTH = N_WIDTH + GAP + NINE_WIDTH


def _draw_mark(mask: Image.Image, left: float, top: float, height: float) -> Image.Image:
    """Return ``mask`` with "N9" added (fill 255); ``height`` is the cap height in pixels."""

    def x(v: float) -> float:
        return left + v * height

    def y(v: float) -> float:
        return top + v * height

    s = STROKE
    draw = ImageDraw.Draw(mask)
    # N: two stems and a diagonal from the top of the left stem to the foot of the right one.
    draw.rectangle([x(0), y(0), x(s), y(1)], fill=255)
    draw.rectangle([x(N_WIDTH - s), y(0), x(N_WIDTH), y(1)], fill=255)
    draw.polygon(
        [(x(0), y(0)), (x(s * 1.3), y(0)), (x(N_WIDTH), y(1)), (x(N_WIDTH - s * 1.3), y(1))],
        fill=255,
    )
    # 9: a ring for the bowl and a straight diagonal leg cut flat at the baseline.
    o = N_WIDTH + GAP
    w = NINE_WIDTH
    r = w / 2
    draw.ellipse([x(o), y(0), x(o + w), y(w)], fill=255)
    leg = Image.new("L", mask.size, 0)
    head = (o + w - s / 2, r * 0.9)
    foot = (o + w * 0.30, 1.0)
    dx, dy = foot[0] - head[0], foot[1] - head[1]
    run = (dx * dx + dy * dy) ** 0.5
    end = (foot[0] + dx / run * 0.3, foot[1] + dy / run * 0.3)  # past the baseline, cut below
    ImageDraw.Draw(leg).line(
        [(x(head[0]), y(head[1])), (x(end[0]), y(end[1]))], fill=255, width=round(s * 1.05 * height)
    )
    ImageDraw.Draw(leg).rectangle([0, y(1), mask.size[0], mask.size[1]], fill=0)
    merged = ImageChops.lighter(mask, leg)
    # The counter is cut last, so the leg joins the ring without entering the hole.
    ImageDraw.Draw(merged).ellipse([x(o + s), y(s), x(o + w - s), y(w - s)], fill=0)
    return merged


def mark_mask(size: int, cap_height: float) -> Image.Image:
    """An antialiased 'L' mask of the mark, centred on a square canvas of ``size`` pixels."""
    big = size * SUPERSAMPLE
    h = cap_height * SUPERSAMPLE
    mask = _draw_mark(Image.new("L", (big, big), 0), (big - MARK_WIDTH * h) / 2, (big - h) / 2, h)
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def rounded_square_mask(size: int, side: float, radius: float) -> Image.Image:
    big = size * SUPERSAMPLE
    mask = Image.new("L", (big, big), 0)
    off = (big - side * SUPERSAMPLE) / 2
    ImageDraw.Draw(mask).rounded_rectangle(
        [off, off, off + side * SUPERSAMPLE, off + side * SUPERSAMPLE],
        radius=radius * SUPERSAMPLE,
        fill=255,
    )
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def solid(size: int, colour: tuple[int, int, int]) -> Image.Image:
    return Image.new("RGB", (size, size), colour)


def on_colour(
    size: int, glyph: tuple[int, int, int], ground: tuple[int, int, int], cap: float
) -> Image.Image:
    image = solid(size, ground)
    image.paste(solid(size, glyph), (0, 0), mark_mask(size, cap))
    return image


def transparent_glyph(size: int, glyph: tuple[int, int, int], cap: float) -> Image.Image:
    image = Image.new("RGBA", (size, size), (*glyph, 0))
    image.putalpha(mark_mask(size, cap))
    return image


# ---- the files --------------------------------------------------------------------------------
# Cap heights: ~36 % of the iOS canvas (Apple's grid keeps the glyph well inside the squircle);
# the Android foreground keeps the whole mark inside the 66/108 safe circle.
ICON_CAP = 1024 * 0.36
ADAPTIVE_CAP = 1024 * 0.27


def icon() -> Image.Image:
    return on_colour(1024, BLACK, YELLOW, ICON_CAP)


def icon_dark() -> Image.Image:
    return on_colour(1024, YELLOW, BLACK, ICON_CAP)


def icon_tinted() -> Image.Image:
    # iOS 18 tinted appearance: a grayscale image; the system applies the user's tint.
    return on_colour(1024, WHITE, (0, 0, 0), ICON_CAP).convert("L").convert("RGB")


def adaptive_foreground() -> Image.Image:
    return transparent_glyph(1024, BLACK, ADAPTIVE_CAP)


def adaptive_background() -> Image.Image:
    return solid(1024, YELLOW)


def adaptive_monochrome() -> Image.Image:
    # Android 13 themed icons use only the alpha channel; white keeps previews readable.
    return transparent_glyph(1024, WHITE, ADAPTIVE_CAP)


def splash_icon() -> Image.Image:
    # The web logo's mark: black "N9" on a yellow rounded square, on a transparent canvas so the
    # same image sits on the light (#FFFFFF) and dark (#111111) splash backgrounds.
    size = 1024
    image = Image.new("RGBA", (size, size), (*YELLOW, 0))
    tile = rounded_square_mask(size, side=size * 0.92, radius=size * 0.92 * 0.22)
    image.paste(solid(size, YELLOW), (0, 0), tile)
    image.paste(solid(size, BLACK), (0, 0), mark_mask(size, size * 0.34))
    return image


def notification_icon() -> Image.Image:
    # Android status-bar icon: white on transparent, 24 dp → 96 px at xxxhdpi, 2 dp padding.
    return transparent_glyph(96, WHITE, 96 * 0.40)


FILES: dict[str, Callable[[], Image.Image]] = {
    "icon.png": icon,
    "icon-dark.png": icon_dark,
    "icon-tinted.png": icon_tinted,
    "adaptive-icon-foreground.png": adaptive_foreground,
    "adaptive-icon-background.png": adaptive_background,
    "adaptive-icon-monochrome.png": adaptive_monochrome,
    "splash-icon.png": splash_icon,
    "notification-icon.png": notification_icon,
}


# ---- store and platform rules -----------------------------------------------------------------


def _alpha_bbox(image: Image.Image) -> tuple[int, int, int, int] | None:
    return image.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()


def validate(name: str, image: Image.Image) -> list[str]:
    """Rules from App Store Connect, Android adaptive icons and Android notification icons."""
    errors: list[str] = []
    w, h = image.size
    if name.startswith("icon"):
        # App Store Connect: 1024 × 1024, no alpha channel (an alpha channel fails validation).
        if (w, h) != (1024, 1024):
            errors.append(f"{name}: must be 1024 × 1024, is {w} × {h}")
        if image.mode != "RGB":
            errors.append(f"{name}: must have no alpha channel (mode {image.mode})")
    if name.startswith("adaptive-icon"):
        if (w, h) != (1024, 1024):
            errors.append(f"{name}: must be 1024 × 1024, is {w} × {h}")
        if name != "adaptive-icon-background.png":
            if image.mode != "RGBA":
                errors.append(f"{name}: a foreground layer needs transparency")
            else:
                box = _alpha_bbox(image)
                if box:
                    # Every opaque pixel inside the safe circle (66 dp of 108 dp).
                    radius = w * ADAPTIVE_SAFE_ZONE / 2
                    corners = [
                        (box[0], box[1]),
                        (box[2], box[1]),
                        (box[0], box[3]),
                        (box[2], box[3]),
                    ]
                    far = max(((cx - w / 2) ** 2 + (cy - h / 2) ** 2) ** 0.5 for cx, cy in corners)
                    if far > radius:
                        errors.append(
                            f"{name}: mark reaches {far:.0f} px, safe zone is {radius:.0f}"
                        )
    if name == "notification-icon.png":
        if image.mode != "RGBA":
            errors.append(f"{name}: must be RGBA (white on transparent)")
        else:
            extrema = image.convert("RGB").getextrema()
            if any(low != 255 for low, _ in extrema):
                errors.append(f"{name}: only white pixels allowed (Android masks the alpha)")
            if image.getpixel((0, 0))[3] != 0:  # type: ignore[index]
                errors.append(f"{name}: corners must be transparent")
    if name == "splash-icon.png" and image.mode != "RGBA":
        errors.append(f"{name}: needs a transparent canvas for the dark splash")
    return errors


def same_pixels(a: Image.Image, b: Image.Image) -> bool:
    if a.size != b.size or a.mode != b.mode:
        return False
    return ImageChops.difference(a.convert("RGBA"), b.convert("RGBA")).getbbox() is None


def preview(directory: Path) -> Path:
    """A contact sheet of the master scaled to every iOS and Android size, for a visual check."""
    master = icon()
    sizes = [*IOS_SIZES[:-1], *ANDROID_SIZES]
    pad = 16
    width = sum(sizes) + pad * (len(sizes) + 1)
    sheet = Image.new("RGB", (width, max(sizes) + 2 * pad), (240, 240, 240))
    left = pad
    for size in sizes:
        tile = master.resize((size, size), Image.Resampling.LANCZOS)
        mask = rounded_square_mask(size, size, size * 0.2237)  # the iOS squircle, approximated
        sheet.paste(tile, (left, pad), mask)
        left += size + pad
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "icon-sizes-preview.png"
    sheet.save(path)
    # Adaptive icon under common launcher masks (circle, squircle, rounded square): a launcher
    # shows the centre 72 dp of the 108 dp layers, so crop that before masking.
    layer = adaptive_background().convert("RGBA")
    layer.alpha_composite(adaptive_foreground())
    inset = round(1024 * (18 / 108))
    visible = layer.crop((inset, inset, 1024 - inset, 1024 - inset)).resize((432, 432))
    shapes = Image.new("RGB", (3 * 432 + 4 * pad, 432 + 2 * pad), (240, 240, 240))
    for index, radius in enumerate((216, 150, 60)):
        mask = rounded_square_mask(432, 432, radius)
        shapes.paste(visible.convert("RGB"), (pad + index * (432 + pad), pad), mask)
    shapes.save(directory / "adaptive-masks-preview.png")
    return path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="verify instead of writing")
    parser.add_argument("--preview", type=Path, help="write contact sheets into this directory")
    args = parser.parse_args(argv)
    problems: list[str] = []
    ASSETS.mkdir(exist_ok=True)
    for name, build in FILES.items():
        image = build()
        problems += validate(name, image)
        path = ASSETS / name
        if args.check:
            if not path.exists():
                problems.append(f"{name}: missing (run gen_brand_assets.py)")
                continue
            with Image.open(path) as stored:
                stored.load()
                problems += validate(name, stored)
                if not same_pixels(stored, image):
                    problems.append(f"{name}: out of date (run gen_brand_assets.py)")
        else:
            image.save(path, optimize=True)
    if args.preview:
        print(f"preview: {preview(args.preview)}")
    for problem in problems:
        print(f"gen_brand_assets: {problem}")
    if problems:
        return 1
    verb = "verified" if args.check else "written"
    print(f"gen_brand_assets: {len(FILES)} files {verb} in {ASSETS}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
