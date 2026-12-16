#!/usr/bin/env python3
"""Report the WCAG contrast of the figure palette on both site themes.

The figures are transparent and drawn once for two backgrounds, so every colour
has to clear a contrast floor against *white* and against the slate theme. This
prints the measured ratios so the palette in `figure_style.py` is not a matter of
opinion. Standard library only.

    python3 tools/check_contrast.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figure_style as fs  # noqa: E402

WHITE = "#ffffff"        # the light theme's page
SLATE = "#1e2126"        # the dark theme's page

# WCAG 2.1: 4.5:1 for normal text, 3:1 for graphical objects and large text.
TEXT_MIN = 4.5
GRAPHIC_MIN = 3.0

# A single transparent image has to clear both backgrounds, which caps text at
# ~4.0:1 (see `best` below). That is a property of the one-image convention, not
# of the palette, so text is reported against the achievable bound and the AA
# shortfall is stated rather than counted as a failure.
TEXT_ACHIEVABLE = 4.0


def _lin(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def main() -> int:
    rows = [("TEXT (axis/tick labels)", fs.TEXT, TEXT_ACHIEVABLE),
            ("GRID (axes)", fs.GRID, GRAPHIC_MIN),
            ("series GREEN", fs.GREEN, GRAPHIC_MIN),
            ("series RED", fs.RED, GRAPHIC_MIN),
            ("series BLUE", fs.BLUE, GRAPHIC_MIN),
            ("series AMBER", fs.AMBER, GRAPHIC_MIN),
            ("series PURPLE", fs.PURPLE, GRAPHIC_MIN),
            ("series GREY", fs.GREY, GRAPHIC_MIN)]

    print(f"{'colour':<26} {'hex':<9} {'on white':>9} {'on slate':>9}  {'floor':>5}  verdict")
    worst_fail = 0
    for name, colour, floor in rows:
        cw, cs = contrast(colour, WHITE), contrast(colour, SLATE)
        ok = min(cw, cs) >= floor
        worst_fail += 0 if ok else 1
        note = "ok" if ok else "FAIL"
        if name.startswith("TEXT") and ok:
            note = f"ok (best single image; WCAG AA {TEXT_MIN}:1 needs a light/dark pair)"
        print(f"{name:<26} {colour:<9} {cw:>8.2f}:1 {cs:>8.2f}:1  {floor:>4.1f}:1  {note}")

    best = max(
        ((min(contrast("#%02x%02x%02x" % (v, v, v), WHITE),
              contrast("#%02x%02x%02x" % (v, v, v), SLATE)), v) for v in range(256)),
    )
    print(f"\nbest achievable single-image text contrast: {best[0]:.2f}:1 at "
          + "#%02x%02x%02x" % ((best[1],) * 3)
          + f" — WCAG AA ({TEXT_MIN}:1) is unreachable without a "
            "light/dark pair (#only-light / #only-dark).")
    return 1 if worst_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
