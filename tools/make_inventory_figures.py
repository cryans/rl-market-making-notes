"""The believed-vs-actual inventory figure, from the real day.

Reads `tools/out/inventory_paths.npz` (written by `tools/measure_inventory.py`)
and draws `docs/img/inventory-believed-vs-actual.png`.

One idea: **the position the strategy believes it holds is not the position it
holds**, and the real one leaves the band while the believed one reports it is
inside. The policy drawn is `touch_believed` — the author's touch-quoting rule
whose limit logic reads the believed (TRADE-only) inventory, which is what the
RL and Stoikov strategies do.

Run:
    MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc \
        python3 tools/make_inventory_figures.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import figure_style as fs  # noqa: E402

OUT = HERE / "out"
IMG = HERE.parent / "docs" / "img"

POLICY = "touch_believed"
MIN_POS, MAX_POS = -0.1, 0.1
DAY_START = 1664582400.0        # 2022-10-01 00:00:00 UTC


def minute_samples(ts, values, total_minutes=1440):
    """Value of a piecewise-constant path at each minute mark (last fill ≤ mark)."""
    marks = DAY_START + np.arange(0, total_minutes + 1) * 60.0
    idx = np.searchsorted(ts, marks, side="right") - 1
    out = np.full(len(marks), np.nan)
    ok = idx >= 0
    out[ok] = values[idx[ok]]
    hours = (marks - DAY_START) / 3600.0
    return hours, out


def main() -> int:
    d = np.load(OUT / "inventory_paths.npz")
    ts = d[f"{POLICY}__ts"]
    inv_a = d[f"{POLICY}__inv_actual"]
    inv_b = d[f"{POLICY}__inv_believed"]

    hours, a = minute_samples(ts, inv_a)
    _, b = minute_samples(ts, inv_b)

    span = float(ts[-1] - ts[0]) or 1.0
    outside = (np.abs(inv_a) > MAX_POS) & (np.abs(inv_b) <= MAX_POS)
    edges = np.append(ts[1:], ts[-1])
    share = float(np.maximum(edges - ts, 0).sum() and
                  (np.maximum(edges - ts, 0)[outside].sum() /
                   np.maximum(edges - ts, 0).sum()))

    fs.apply(plt)
    fig, ax = plt.subplots(figsize=(9.0, 4.2), dpi=160)

    ax.axhspan(MIN_POS, MAX_POS, color=fs.GREEN, alpha=0.16, lw=0)
    ax.axhline(MIN_POS, color=fs.GREEN, lw=0.8, alpha=0.7)
    ax.axhline(MAX_POS, color=fs.GREEN, lw=0.8, alpha=0.7)

    ax.plot(hours, a, color=fs.RED, lw=1.4, label="actual — every fill counted")
    ax.plot(hours, b, color=fs.BLUE, lw=1.1, ls="--",
            label="believed — only “TRADE” fills counted")

    ax.annotate(
        f"actual +{np.nanmax(a):.2f} BTC\nbelieved inside ±0.1 all day",
        xy=(hours[np.nanargmax(a)], np.nanmax(a)),
        xytext=(-8, -34), textcoords="offset points", ha="right",
        fontsize=8, color=fs.TEXT,
        arrowprops=dict(arrowstyle="->", color=fs.TEXT, lw=0.8),
    )

    ax.set_xlim(0, 24)
    ax.set_xticks(range(0, 25, 3))
    ax.set_xlabel("hour of 2022-10-01 (UTC)")
    ax.set_ylabel("position (BTC)")
    ax.set_title("The position the strategy believes it holds — and the one it holds",
                 fontsize=11, loc="left")
    ax.grid(True, axis="y")
    ax.set_axisbelow(True)
    ax.legend(loc="upper left", fontsize=8)

    fig.text(0.008, 0.012,
             f"author's touch-quoting rule, limit logic reading the believed position (what the RL and Stoikov "
             f"strategies do).\nGreen band = the ±0.1 BTC limit. {share:.0%} of the day the real position is outside the band "
             f"while the believed one reports it is inside.",
             fontsize=7, color=fs.TEXT)

    fig.tight_layout(rect=(0, 0.06, 1, 1))
    IMG.mkdir(parents=True, exist_ok=True)
    out = IMG / "inventory-believed-vs-actual.png"
    fig.savefig(out)
    plt.close(fig)

    print(f"policy {POLICY}: fills {len(ts)}, span {span/3600:.2f} h")
    print(f"  actual  min {inv_a.min():+.4f}  max {inv_a.max():+.4f} BTC")
    print(f"  believed min {inv_b.min():+.4f}  max {inv_b.max():+.4f} BTC")
    print(f"  max |gap| {np.max(np.abs(inv_a - inv_b)):.4f} BTC")
    print(f"  share of the day actually outside the band but believed inside: {share:.1%}")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
