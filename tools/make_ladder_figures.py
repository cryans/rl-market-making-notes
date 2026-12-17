"""The shallow ladder: two views of the top-20 cut.

  1. `ladder-coverage.png` — the CDF of what the thinner side of the ladder holds at
     all, over the day. The three dashed lines are where `depth_at_row` asks its
     question; the share of the day below each is what `ladder_coverage` returns,
     and the labels are printed from that result, not recounted here.
  2. `ladder-row-22.png` — row 22, the first snapshot that cannot fill 2 BTC: the
     depth curve the walk uses ends below the line it was looking for, against the
     published row 431,744 for scale.

Run:
    MPLBACKEND=Agg python3 tools/make_ladder_figures.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import figure_style as fs  # noqa: E402
from datastudy import load, measures  # noqa: E402

BOOK, TRADES = load.data_dir(HERE)          # tools/data/... (see fetch_data.py)
IMG = HERE.parent / "docs" / "img"


def chart_coverage(thin_btc, cov):
    """How much the 20 visible levels hold, over the whole day."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fs.apply(plt)

    fig, ax = plt.subplots(figsize=(6.6, 4.4), dpi=150)
    ordered = np.sort(thin_btc)
    share = 100.0 * (np.arange(ordered.size) + 1) / ordered.size
    ax.plot(ordered, share, color=fs.BLUE, lw=1.6)

    for i, (target, pct, rows) in enumerate(zip(cov.targets_btc, cov.pct_short,
                                                cov.rows_short)):
        ax.axvline(target, ls="--", lw=1.0, color=fs.RED, alpha=0.85)
        ax.annotate(f"{target:g} BTC — {pct:.1f} % of the day, {rows:,} rows",
                    xy=(target, pct), xycoords="data",
                    xytext=(0.04, 0.90 - 0.11 * i), textcoords="axes fraction",
                    fontsize=7.5, color=fs.RED, va="center",
                    arrowprops=dict(arrowstyle="->", color=fs.RED, lw=0.8,
                                    shrinkA=2, shrinkB=2))

    ax.set_xscale("log")
    ax.set_xlim(0.1, 30)
    ax.set_ylim(0, 100)
    ax.set_xlabel("BTC resting in the 20 visible levels, thinner side (log scale)")
    ax.set_ylabel("share of the day's snapshots below (%)")
    ax.set_title("Where the ladder runs out — what the top 20 levels hold\n"
                 "the depth walk assumes the target is left of these lines",
                 fontsize=9.5, color=fs.TEXT)
    ax.grid(alpha=0.2)
    fig.tight_layout()
    out = IMG / "ladder-coverage.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.name)


def chart_row(short, covered, row_short):
    """One row whose ladder stops short, against one that does not."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fs.apply(plt)

    fig, ax = plt.subplots(figsize=(6.6, 4.8), dpi=150)
    ax.plot(-short.bid.dist_usd, short.bid.cum_btc, color=fs.GREEN, lw=1.6,
            label=f"row {short.row:,} bids — {short.bid.cum_btc[-1]:.2f} BTC in view")
    ax.plot(short.ask.dist_usd, short.ask.cum_btc, color=fs.RED, lw=1.6,
            label=f"row {short.row:,} asks — {short.ask.cum_btc[-1]:.2f} BTC in view")
    ax.plot(covered.ask.dist_usd, covered.ask.cum_btc, color=fs.GREY, lw=1.2, ls=":",
            label=f"row {covered.row:,} asks — {covered.ask.cum_btc[-1]:.2f} BTC in view")
    ax.fill_between(-short.bid.dist_usd, 0, short.bid.cum_btc, color=fs.GREEN,
                    alpha=0.10, lw=0)
    ax.fill_between(short.ask.dist_usd, 0, short.ask.cum_btc, color=fs.RED,
                    alpha=0.10, lw=0)

    for target in measures.TARGETS_BTC:
        ax.axhline(target, ls="--", lw=1.0, color=fs.AMBER, alpha=0.85)
        ax.annotate(f"{target:g} BTC", xy=(0.985, target), xycoords=("axes fraction", "data"),
                    ha="right", va="bottom", fontsize=7.5, color=fs.AMBER)

    ax.axvline(0, color=fs.GREY, ls=":", lw=1.0)
    ax.annotate("mid", xy=(0.51, 0.02), xycoords="axes fraction", fontsize=8,
                color=fs.GREY)
    miss = short.ask.cum_btc[-1]
    ax.annotate(f"the ask walk stops at {miss:.2f} BTC —\n"
                f"{measures.TARGETS_BTC[-1] - miss:.2f} BTC short of the 2 BTC target,\n"
                "and the book beyond this level is not in the file",
                xy=(short.ask.dist_usd[-1], miss), xycoords="data",
                xytext=(0.035, 0.60), textcoords="axes fraction",
                fontsize=7.5, color=fs.RED,
                arrowprops=dict(arrowstyle="->", color=fs.RED, lw=0.8))

    ax.set_xlim(-3.1, 3.1)
    ax.set_ylim(0, 5.6)
    ax.set_xlabel("distance from the mid (USD) — bids left, asks right")
    ax.set_ylabel("BTC available, cumulative")
    ax.set_title(f"Row {row_short}: the ladder ends before the target\n"
                 "every visible level, walked outwards from the mid",
                 fontsize=9.5, color=fs.TEXT)
    ax.grid(alpha=0.2)
    ax.legend(fontsize=7.5, loc="upper left", bbox_to_anchor=(0.0, -0.135))
    fig.tight_layout()
    out = IMG / "ladder-row-22.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.name)


def main() -> int:
    IMG.mkdir(parents=True, exist_ok=True)
    lad = load.ladder_series(BOOK)
    cov = measures.ladder_coverage(lad)

    chart_coverage(lad.thin_total_btc, cov)

    # both rows are derived, not written down: the first whose thinner side cannot
    # fill the largest target, and the noon row the depth page quotes
    row_short = int(np.argmax(lad.thin_total_btc < measures.TARGETS_BTC[-1]))
    row_ok = measures.row_at(load.book_series(BOOK), measures.NOON_NS)
    short = measures.depth_curve(load.snapshot(BOOK, row_short), row_short)
    covered = measures.depth_curve(load.snapshot(BOOK, row_ok), row_ok)
    chart_row(short, covered, row_short)

    print(f"\n{cov.snapshots:,} snapshots, {cov.levels_visible} levels a side")
    for target, rows, pct, med in zip(cov.targets_btc, cov.rows_short,
                                      cov.pct_short, cov.thin_side_median_btc):
        print(f"  {target:g} BTC: {rows:6,} rows short ({pct:.1f} %); "
              f"the thin side holds {med:.2f} BTC there")
    print(f"  thinner side, all rows: {cov.thin_side_median_all_btc:.2f} BTC median")
    print(f"  window (mid -> furthest visible level): {cov.window_median_usd:.2f} USD median")
    print(f"  row {row_short}: bid {short.bid.cum_btc[-1]:.2f} BTC within "
          f"{short.bid.dist_usd[-1]:.2f} USD, ask {short.ask.cum_btc[-1]:.2f} BTC within "
          f"{short.ask.dist_usd[-1]:.2f} USD")
    print(f"  row {row_ok:,}: bid {covered.bid.cum_btc[-1]:.2f} BTC, "
          f"ask {covered.ask.cum_btc[-1]:.2f} BTC in view")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
