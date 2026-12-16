"""Shared style for the figures: legible on the site's light AND dark themes.

The documented site renders in either palette (mkdocs-material switches the
`data-md-color-scheme` between `default` and `slate`), and a figure with an
opaque white background is a glaring white box on the dark theme. The figures are
therefore drawn **transparent** with a mid-luminance palette that reads on both
backgrounds: one image, both themes.

Note (corrected 2026-12-15 19:00 UTC, by the core's channel): the light/dark
*pair* **is** supported by the site's CSS after all — both hiding rules ship, one
in `main.*.css` and one in `palette.*.css`. Choosing a single dual-theme image is
therefore a convention here, not a constraint: a figure that genuinely needs an
opaque background can be shipped as a pair (`x.png` plus
`x-dark.png#only-light` / `x.png#only-dark`).

Call `apply(plt)` before creating any figure.
"""

from __future__ import annotations

# Mid-luminance palette: readable on white (#fff) and on slate (#1e2126).
#
# Chosen against the WCAG contrast ratio, not by eye — `python3 tools/check_contrast.py`
# prints the measured values. Series colours need >= 3:1 on BOTH backgrounds, which
# is only possible for relative luminance in [0.145, 0.300]; the previous
# #63b3ed / #ed8936 / #48bb78 / #a0aec0 sat at 2.26-2.55:1 on white.
#
# TEXT cannot reach 4.5:1 on both: the best a single image can do is 4.0:1, which
# is #7f7f7f. WCAG AA on text needs a light/dark pair (`x.png` + `x-dark.png`,
# which the site's CSS supports — see the note below).
TEXT = "#7f7f7f"      # 4.00:1 on white, 4.03:1 on slate — best single image
GRID = "#8a93a3"      # 3.10:1 on white, 5.21:1 on slate (grid, alpha 0.25)
GREEN = "#2f855a"     # 4.54 / 3.55
RED = "#e53e3e"       # 4.13 / 3.91
BLUE = "#3182ce"      # 4.03 / 4.01
AMBER = "#b7791f"     # 3.64 / 4.43
PURPLE = "#8b6fd6"    # 3.93 / 4.11
GREY = "#718096"      # 4.02 / 4.02
DARK = "#4a5568"      # 7.53 / 2.15 — captions on light only; do not use as text

# Conventional series colours, in order, for line/bar charts.
SERIES = [BLUE, AMBER, GREEN, PURPLE, RED, GREY]


def apply(plt) -> None:
    """Set matplotlib rcParams for transparent, dual-theme figures."""
    plt.rcParams.update({
        "figure.facecolor": "none",
        "axes.facecolor": "none",
        "savefig.facecolor": "none",
        "savefig.transparent": True,
        "text.color": TEXT,
        "axes.labelcolor": TEXT,
        "axes.titlecolor": TEXT,
        "axes.edgecolor": GRID,
        "xtick.color": TEXT,
        "ytick.color": TEXT,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "grid.color": GRID,
        "grid.alpha": 0.25,
        "legend.frameon": False,
        "legend.labelcolor": TEXT,
        "axes.prop_cycle": plt.cycler(color=SERIES),
    })
