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
TEXT = "#7a8494"
GRID = "#8a93a3"
GREEN = "#48bb78"
RED = "#f56565"
BLUE = "#63b3ed"
AMBER = "#ed8936"
PURPLE = "#b794f4"
GREY = "#a0aec0"
DARK = "#4a5568"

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
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "grid.color": GRID,
        "grid.alpha": 0.25,
        "legend.frameon": False,
        "legend.labelcolor": TEXT,
        "axes.prop_cycle": plt.cycler(color=SERIES),
    })
