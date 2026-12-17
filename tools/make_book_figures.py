"""Experimental figures for looking at the book table.

Three ways to draw the same data — for the `docs/experimental/book.md` page, not
for the main narrative yet:

  1. `book-ladder-20levels.png`  one row as a ladder: price on y, bar = size
  2. `book-cumulative-depth.png` one row as a depth curve: how much BTC is within
                                 X USD of the mid, cumulatively
  3. `book-heatmap-60s.png`      60 seconds of the book as a price x time heatmap:
                                 where the resting size sits, and how it moves
  4. `spread-and-mid.png`        one moment in the book: best bid, best ask, the spread
                                 between them, the mid halfway
  5. `mid-moves.png`             how far the mid moves over 1 s, 10 s and 60 s, and how
                                 often that is further than the whole spread
  6. `spread-mid-histogram.png`  the day's distribution: the spread in 0.05 USD bins and
                                 the mid in 1.00 USD bands

Run:
    MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc \
        python3 tools/make_book_figures.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import figure_style as fs  # noqa: E402
from datastudy import load, measures  # noqa: E402

BOOK = (HERE / "data" / "sample.crypto.lake" / "book" / "exchange=BINANCE"
        / "symbol=BTC-USDT" / "dt=2022-10-01" / "1.snappy.parquet")
IMG = HERE.parent / "docs" / "img"
OUT = HERE / "out"          # heatmaps: tried and set aside, kept out of docs/
ROW = 431744            # 12:00:00.048 UTC
SPREAD_ROW = 460405     # 12:47:47.907 UTC — a 0.55 USD spread, clear of the median and 0.50
LEVELS = 20
WINDOW = 600            # snapshots = 60 s at 10 Hz


def read(cols, rows=None):
    d = pq.read_table(BOOK, columns=cols).to_pydict()
    if rows is not None:
        return {k: [v[i] for i in rows] for k, v in d.items()}
    return d


def load_row(row: int):
    """One row's ladder, from `load.snapshot` and `measures.depth_curve` — the same
    object the published depth numbers are computed from."""
    snap = load.snapshot(BOOK, row)
    c = measures.depth_curve(snap, row)
    return c.bid.price_usd, c.bid.size_btc, c.ask.price_usd, c.ask.size_btc, c.ts_ns


def chart_ladder(bp, bs, ap, as_, ts):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fs.apply(plt)
    fig, ax = plt.subplots(figsize=(10.5, 6.6), dpi=150)
    ax.barh(bp, bs, height=0.02, color=fs.GREEN, label="bids — 20 price levels")
    ax.barh(ap, -as_, height=0.02, color=fs.RED, label="asks — 20 price levels")
    ax.set_xscale("symlog", linthresh=0.01)
    hi = max(bs.max(), as_.max())
    ax.set_xlim(-hi * 3.2, hi * 3.2)
    ticks = [-1, -0.1, -0.01, 0, 0.01, 0.1, 1]
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{abs(t):g}" for t in ticks])
    ax.set_xlabel("BTC resting at that price  (log scale · bids right, asks left)")
    for i in range(LEVELS):
        ax.annotate(f"{i}", xy=(bs[i], bp[i]), xytext=(bs[i] * 1.35, bp[i]),
                    va="center", fontsize=6, color=fs.GREEN)
        ax.annotate(f"{i}", xy=(-as_[i], ap[i]), xytext=(-as_[i] * 1.35, ap[i]),
                    va="center", ha="right", fontsize=6, color=fs.RED)
    mid = (bp[0] + ap[0]) / 2
    ax.axhline(mid, ls=":", lw=1.1, color=fs.GREY)
    ax.annotate(f"mid {mid:,.2f}", xy=(hi * 2.6, mid), va="bottom", ha="right",
                fontsize=8, color=fs.GREY)
    ax.annotate("", xy=(hi * 0.55, ap[0]), xytext=(hi * 0.55, bp[0]),
                arrowprops=dict(arrowstyle="<->", color=fs.AMBER, lw=1.5))
    ax.text(hi * 0.62, mid, f"  spread {ap[0]-bp[0]:.2f} USD", va="center",
            fontsize=9, color=fs.AMBER)
    ax.annotate(f"best bid {bp[0]:,.2f}\nlevel 0", xy=(bs[0], bp[0]),
                xytext=(bs[0] * 2.6, bp[0] - 0.45), fontsize=8, color=fs.GREEN,
                arrowprops=dict(arrowstyle="->", color=fs.GREEN, lw=0.9))
    ax.annotate(f"best ask {ap[0]:,.2f}\nlevel 0", xy=(-as_[0], ap[0]),
                xytext=(-as_[0] * 2.6, ap[0] + 0.45), ha="right", fontsize=8,
                color=fs.RED, arrowprops=dict(arrowstyle="->", color=fs.RED, lw=0.9))
    ax.set_ylabel("price (USD)")
    ax.set_title(f"One book row, all 20 levels per side — row {ROW:,}, 12:00:00 UTC 2022-10-01\n"
                 f"bar length = BTC resting at that price; the whole ladder is "
                 f"{ap[-1]-bp[-1]:.2f} USD tall around a {mid:,.0f} USD price", fontsize=10)
    ax.grid(axis="y", alpha=0.2)
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    out = OUT / "book-ladder-20levels.png"   # superseded by docs/img/dataset-book-snapshot.png
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.name)


def chart_cumulative(c):
    """The classic depth chart: BTC available within X USD of the mid.

    `c` is a `measures.depth_curve` result — the distances and cumulative sizes are
    the ones the published numbers are read from, not a second cumsum.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fs.apply(plt)
    fig, ax = plt.subplots(figsize=(10.0, 5.0), dpi=150)
    # cumulative from the touch outwards, straight from the measure. `dist` is an
    # absolute distance, so the bid side is negated: bids sit left of the mid and
    # the gap between the two curves at zero is the spread.
    bcum, bdist = c.bid.cum_btc, c.bid.dist_usd
    acum, adist = c.ask.cum_btc, c.ask.dist_usd
    ax.plot(-bdist, bcum, color=fs.GREEN, lw=1.6, label="bids — cumulative BTC")
    ax.plot(adist, acum, color=fs.RED, lw=1.6, label="asks — cumulative BTC")
    ax.fill_between(-bdist, 0, bcum, color=fs.GREEN, alpha=0.12, lw=0)
    ax.fill_between(adist, 0, acum, color=fs.RED, alpha=0.12, lw=0)
    ax.axvline(0, color=fs.GREY, ls=":", lw=1.0)
    ax.annotate("mid", xy=(0, bcum.max() * 0.96), xytext=(0.05, bcum.max() * 0.9),
                fontsize=9, color=fs.GREY)
    for side, cum, dist, sign, col in (("bid", bcum, bdist, -1.0, fs.GREEN),
                                       ("ask", acum, adist, +1.0, fs.RED)):
        # where does the cumulative reach 1 BTC?
        k = int(np.searchsorted(cum, 1.0))
        if k < len(cum):
            ax.annotate(f"1 BTC within {dist[k]:.2f} USD", xy=(sign * dist[k], cum[k]),
                        xytext=(sign * dist[k] + (0.15 if side == "ask" else -0.15), cum[k] * 0.8),
                        ha="left" if side == "ask" else "right", fontsize=8, color=col,
                        arrowprops=dict(arrowstyle="->", color=col, lw=0.8))
    ax.set_xlabel("distance from the mid (USD)")
    ax.set_ylabel("BTC available, cumulative")
    ax.set_title(f"The same row as a depth curve — row {ROW:,}\n"
                 "how much resting BTC you could trade into at each price, "
                 "summed outwards from the touch", fontsize=10)
    ax.grid(alpha=0.2)
    ax.legend(fontsize=8, loc="upper center")
    fig.tight_layout()
    out = IMG / "book-cumulative-depth.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.name)
    return c


def _stairs(dist, cum):
    """The ladder as a step function: size lands *at* a level and stays until the next."""
    xs = np.repeat(dist, 2)
    ys = np.concatenate(([0.0], np.repeat(cum[:-1], 2), [cum[-1]]))
    return xs, ys


def chart_walk_step(c, d):
    """The walk as a staircase — cumulative BTC against distance from the mid.

    Everything is read off `measures.depth_curve` and `measures.depth_at_row`: the
    dots are the levels the walk lands on, and the six numbers in the box are the
    distances the page publishes.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fs.apply(plt)
    fig, ax = plt.subplots(figsize=(10.0, 5.2), dpi=150)

    for side, sign, col in ((c.bid, -1.0, fs.GREEN), (c.ask, +1.0, fs.RED)):
        xs, ys = _stairs(sign * side.dist_usd, side.cum_btc)
        ax.plot(xs, ys, color=col, lw=1.5)
        for target in d.targets_btc:
            k = int(np.searchsorted(side.cum_btc, target))
            if k >= side.cum_btc.size:
                continue
            x, y = sign * side.dist_usd[k], side.cum_btc[k]
            ax.plot([x, x], [0, y], color=col, lw=0.7, ls=":")
            ax.plot([x], [y], marker="o", ms=4.5, color=col)
            ax.annotate("", xy=(sign * side.dist_usd[k], target), xytext=(0, target),
                        arrowprops=dict(arrowstyle="->", color=col, lw=0.9, alpha=0.75))

    for target in d.targets_btc:
        ax.axhline(target, ls="--", lw=1.0, color=fs.AMBER, alpha=0.8)
        ax.annotate(f"{target:g} BTC", xy=(0.985, target), xycoords=("axes fraction", "data"),
                    ha="right", va="bottom", fontsize=7.5, color=fs.AMBER)

    ax.axvline(0, color=fs.GREY, ls=":", lw=1.0)
    box = ("walk answers, USD from the mid\n"
           f"  bids  0.5 → {d.bid_usd[0]:.2f}   1.0 → {d.bid_usd[1]:.2f}   2.0 → {d.bid_usd[2]:.2f}\n"
           f"  asks  0.5 → {d.ask_usd[0]:.2f}   1.0 → {d.ask_usd[1]:.2f}   2.0 → {d.ask_usd[2]:.2f}")
    ax.annotate(box, xy=(0.5, 0.97), xycoords="axes fraction", ha="center", va="top",
                fontsize=8, color=fs.TEXT, family="monospace")

    ax.set_xlim(-2.7, 2.5)
    ax.set_ylim(0, 7.2)
    ax.set_xlabel("distance from the mid (USD) — bids left, asks right")
    ax.set_ylabel("BTC available, cumulative")
    ax.set_title(f"The walk is a step — row {c.row:,}, both sides\n"
                 "dot = the level whose cumulative size reaches the target; "
                 "arrow = that target, read off the ladder", fontsize=9.5, color=fs.TEXT)
    ax.grid(alpha=0.2)
    fig.tight_layout()
    out = IMG / "depth-walk-step.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.name)


def chart_heatmap(ts_all):
    """60 s of the book: price (y) x time (x), colour = resting size (log)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    start = int(np.searchsorted(ts_all, 1664582400_000_000_000 + 12 * 3600 * 10**9))
    rows = list(range(start, start + WINDOW))
    cols = [f"bid_{i}_{f}" for i in range(LEVELS) for f in ("price", "size")] + \
           [f"ask_{i}_{f}" for i in range(LEVELS) for f in ("price", "size")]
    d = read(cols, rows=rows)
    t0 = ts_all[start]
    n = len(rows)
    bp = np.array([[d[f"bid_{i}_price"][r] for i in range(LEVELS)] for r in range(n)])
    bs = np.array([[d[f"bid_{i}_size"][r] for i in range(LEVELS)] for r in range(n)])
    ap = np.array([[d[f"ask_{i}_price"][r] for i in range(LEVELS)] for r in range(n)])
    as_ = np.array([[d[f"ask_{i}_size"][r] for i in range(LEVELS)] for r in range(n)])

    lo, hi = np.floor(min(bp.min(), ap.min()) * 100) / 100, np.ceil(max(bp.max(), ap.max()) * 100) / 100
    # The mid itself moves ~13 USD in this minute, so absolute prices give a
    # mostly-empty picture. Plot price *relative to the mid*: the ladder stays
    # around zero and you see how far from mid the resting size sits.
    mid = (bp[:, 0] + ap[:, 0]) / 2
    band = 2.0
    grid = np.arange(-band, band + 0.005, 0.01)
    mat = np.full((len(grid), n), np.nan)
    for r in range(n):
        for j in range(LEVELS):
            for px, sz in ((bp[r, j], bs[r, j]), (ap[r, j], as_[r, j])):
                k = int(round((px - mid[r] + band) / 0.01))
                if 0 <= k < len(grid):
                    mat[k, r] = sz
    times = (ts_all[start:start + n] - t0) / 1e9

    fig, ax = plt.subplots(figsize=(10.5, 5.6), dpi=150)
    cmap = plt.get_cmap("viridis").copy()
    cmap.set_bad((0.5, 0.5, 0.5, 0.0))
    im = ax.imshow(np.log10(np.ma.masked_invalid(mat)), origin="lower", aspect="auto",
                   extent=[times[0], times[-1], -band, band], cmap=cmap, interpolation="nearest")
    cb = fig.colorbar(im, ax=ax, pad=0.01)
    cb.set_label("BTC resting at that price (log10)", fontsize=8, color=fs.TEXT)
    ax.axhline(0, color=fs.GREY, ls=":", lw=0.9)
    ax.set_xlabel("seconds from 12:00:00 UTC")
    ax.set_ylabel("price − mid (USD)")
    ax.set_title("Sixty seconds of the book, seen from the mid — time on x, distance from mid on y,\n"
                 "colour = BTC resting at that price. Empty band around 0 = the spread; "
                 "bright rows are walls", fontsize=10)
    fig.tight_layout()
    out = OUT / "book-heatmap-60s.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.name)
    return mat, grid, lo


def chart_heatmap_binned(ts_all, band=2.0, binw=0.1):
    """The 60 s heatmap again, but binned by distance from the mid.

    At 0.01 USD resolution only 8 % of the grid holds a level — each row of the
    ladder is a one-cell dot, which is why the raw picture is unreadable.
    Grouping levels into 0.1 USD distance bins fills ~51 % of the cells and the
    structure (a band around zero, walls that persist) becomes visible.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    start = int(np.searchsorted(ts_all, 1664582400_000_000_000 + 12 * 3600 * 10**9))
    n = WINDOW
    rows = list(range(start, start + n))
    cols = [f"bid_{i}_{f}" for i in range(LEVELS) for f in ("price", "size")] + \
           [f"ask_{i}_{f}" for i in range(LEVELS) for f in ("price", "size")]
    d = read(cols, rows=rows)
    t0 = ts_all[start]
    bp = np.array([[d[f"bid_{i}_price"][r] for i in range(LEVELS)] for r in range(n)])
    bs = np.array([[d[f"bid_{i}_size"][r] for i in range(LEVELS)] for r in range(n)])
    ap = np.array([[d[f"ask_{i}_price"][r] for i in range(LEVELS)] for r in range(n)])
    as_ = np.array([[d[f"ask_{i}_size"][r] for i in range(LEVELS)] for r in range(n)])
    mid = (bp[:, 0] + ap[:, 0]) / 2
    nb = int(round(2 * band / binw))
    mat = np.zeros((nb, n))
    for r in range(n):
        for j in range(LEVELS):
            for px, sz in ((bp[r, j], bs[r, j]), (ap[r, j], as_[r, j])):
                k = int(np.floor((px - mid[r] + band) / binw))
                if 0 <= k < nb:
                    mat[k, r] += sz
    times = (ts_all[start:start + n] - t0) / 1e9
    edges = np.linspace(-band, band, nb + 1)

    fig, ax = plt.subplots(figsize=(10.5, 4.8), dpi=150)
    data = np.ma.masked_where(mat <= 0, np.log10(np.maximum(mat, 1e-9)))
    cmap = plt.get_cmap("viridis").copy()
    cmap.set_bad((0.5, 0.5, 0.5, 0.0))
    im = ax.imshow(data, origin="lower", aspect="auto",
                   extent=[times[0], times[-1], -band, band], cmap=cmap,
                   interpolation="nearest", vmin=np.log10(0.001), vmax=np.log10(8))
    cb = fig.colorbar(im, ax=ax, pad=0.01)
    cb.set_label("BTC resting within 0.1 USD of that distance (log10)", fontsize=8, color=fs.TEXT)
    ax.axhline(0, color=fs.GREY, ls=":", lw=0.9)
    ax.set_xlabel("seconds from 12:00:00 UTC")
    ax.set_ylabel("price − mid (USD)")
    ax.set_title("The same minute, grouped by distance from the mid (0.1 USD bins)\n"
                 "the empty band is the spread; the bright rows are resting size that "
                 "stays put while the mid moves", fontsize=10)
    fig.tight_layout()
    out = OUT / "book-heatmap-60s-binned.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.name)
    return mat


def chart_spread(snap, m):
    """One moment in the book: the best bid, the best ask, the spread and the mid.

    `snap` is a `BookSnapshot` — row `SPREAD_ROW`, chosen for a spread well clear of the
    day's median so the two spans below read as two widths — so every number drawn is
    that row's own; `m` is the day's `measures.spread_and_mid`. Level 1 either side is
    drawn faint: the gap is between two prices of a ladder, not two prices on their own.

    The x axis is **distance from the mid**, as on the depth chart: the mid is 0 and the
    bid side runs negative. Absolute prices are carried by the four labels instead.
    """
    import datetime as dt
    import matplotlib
    from matplotlib.lines import Line2D
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fs.apply(plt)
    bid, ask = snap.best_bid.price_usd, snap.best_ask.price_usd
    mid, spread = snap.mid_usd, snap.spread_usd

    def d(price: float) -> float:
        """Distance from the mid, in USD — the axis, as on the depth chart."""
        return price - mid

    fig, ax = plt.subplots(figsize=(8.6, 4.5), dpi=150)
    ax.set_xlim(-1.0, 1.0)
    ax.set_xticks([-1.0, -0.5, 0.0, 0.5, 1.0])
    ax.set_xticklabels(["-1", "-0.5", "0", "0.5", "1"])
    ax.set_ylim(0.0, 1.0)
    ax.set_yticks([])
    for side in ("left", "right", "top"):
        ax.spines[side].set_visible(False)

    # the ladder behind the touch, faint: level 1 a side, unlabelled (the caption says
    # what they are — two prices 0.2 USD apart are too close to carry text under them)
    for lv in (snap.bids[1], snap.asks[1]):
        ax.plot([d(lv.price_usd)] * 2, [0.26, 0.38], color=fs.GREY, lw=1.0, alpha=0.55)

    # the distance line, the touch, the mid at zero
    ax.plot([-1.0, 1.0], [0.30, 0.30], color=fs.GRID, lw=0.9)
    ax.plot([d(bid)] * 2, [0.22, 0.50], color=fs.GREEN, lw=2.4)
    ax.plot([d(ask)] * 2, [0.22, 0.50], color=fs.RED, lw=2.4)
    ax.plot([0.0, 0.0], [0.34, 0.82], color=fs.GREY, ls=":", lw=1.2)

    # this row's gap, and the day's spread as widths centred on the same mid — the median
    # and mean of the 863,465 snapshots, then the far quantile. The legend carries the
    # numbers, so no span needs a label crowded against it.
    ax.annotate("", xy=(d(ask), 0.78), xytext=(d(bid), 0.78),
                arrowprops=dict(arrowstyle="<->", color=fs.AMBER, lw=1.4))
    handles = [Line2D([], [], color=fs.AMBER, lw=1.4,
                      label=f"this row's spread {spread:.2f} USD")]
    widths = (("median", m.spread_median_usd), ("mean", m.spread_mean_usd),
              ("p99", m.spread_p99_usd))
    for i, (name, width) in enumerate(widths):
        y = 0.50 + i * 0.065
        lo, hi = -width / 2.0, width / 2.0
        ax.plot([lo, hi], [y, y], color=fs.PURPLE, lw=1.1, ls="--")
        for x in (lo, hi):
            ax.plot([x, x], [y - 0.018, y + 0.018], color=fs.PURPLE, lw=1.1, ls="--")
        handles.append(Line2D([], [], color=fs.PURPLE, lw=1.1, ls="--",
                              label=f"day {name} {width:.2f} USD"))
    ax.legend(handles=handles, loc="upper left", fontsize=8)
    ax.text(0.0, 0.92, f"mid {mid:,.3f}", ha="center", va="bottom", fontsize=8.5,
            color=fs.TEXT)
    ax.text(d(bid), 0.16, f"best bid\n{bid:,.2f}", ha="center", va="top", fontsize=8.5,
            color=fs.GREEN)
    ax.text(d(ask), 0.16, f"best ask\n{ask:,.2f}", ha="center", va="top", fontsize=8.5,
            color=fs.RED)

    at = dt.datetime.fromtimestamp(snap.ts_ns / 1e9, dt.UTC)
    ax.set_xlabel(f"distance from the mid, USD — the mid is {mid:,.3f}")
    ax.set_title(
        f"One moment in the book — row {SPREAD_ROW:,}, "
        f"{at:%Y-%m-%d %H:%M:%S}.{at.microsecond // 1000:03d} UTC\n"
        f"the spread is the gap between the best bid and the best ask; the mid is "
        f"halfway between them", fontsize=10)

    # the day underneath: the eight numbers `measures.spread_and_mid` returns, which
    # SPREAD_SQL computes too, so the picture and both implementations share one list
    fig.tight_layout(rect=(0.0, 0.22, 1.0, 1.0))
    fig.text(0.5, 0.150,
             "the day — the eight numbers measures.spread_and_mid returns, and "
             "SPREAD_SQL computes",
             ha="center", va="center", fontsize=8.5)
    fig.text(0.5, 0.065,
             f"{m.snapshots:,} snapshots · spread median {m.spread_median_usd:.2f} · "
             f"mean {m.spread_mean_usd:.3f} · p90 {m.spread_p90_usd:.2f} · "
             f"p99 {m.spread_p99_usd:.2f} · max {m.spread_max_usd:.2f} · "
             f"{m.pct_le_half_usd:.1f} % at 0.50 USD or less · "
             f"mid mean {m.mid_mean_usd:,.1f}",
             ha="center", va="center", fontsize=8)
    out = IMG / "spread-and-mid.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.name)
    print(f"  bid {bid:,.2f}, ask {ask:,.2f}, spread {spread:.2f}, mid {mid:,.3f}")
    print(f"  the day: {m.snapshots:,} snapshots, median {m.spread_median_usd:.2f}, "
          f"mean {m.spread_mean_usd:.3f}, p90 {m.spread_p90_usd:.2f}, "
          f"p99 {m.spread_p99_usd:.2f}, max {m.spread_max_usd:.2f}, "
          f"{m.pct_le_half_usd:.1f} % at 0.50 USD or less, "
          f"mid mean {m.mid_mean_usd:,.1f}")


def chart_histograms(book, m):
    """The day's distribution: the spread on the left, the mid on the right.

    Bars come from `measures.spread_histogram` — 0.05 USD bins, binned in whole ticks —
    and `measures.mid_histogram`, 1.00 USD bands. The lines on the left are the quantiles
    of `measures.spread_and_mid`, so the picture and the table cannot disagree.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import StrMethodFormatter
    fs.apply(plt)
    hs, hm = measures.spread_histogram(book), measures.mid_histogram(book)
    fig, ax = plt.subplots(1, 2, figsize=(11.0, 4.2), dpi=150)

    ax[0].bar(hs.edges_usd[:-1], hs.counts, width=hs.width_usd, align="edge",
              color=fs.BLUE, alpha=0.9, lw=0)
    ax[0].axvline(m.spread_median_usd, color=fs.AMBER, lw=1.3, ls="--",
                  label=f"median {m.spread_median_usd:.2f} USD")
    ax[0].axvline(m.spread_p99_usd, color=fs.PURPLE, lw=1.3, ls="--",
                  label=f"p99 {m.spread_p99_usd:.2f} USD")
    ax[0].set_yscale("log")
    ax[0].set_xlim(0.0, 2.0)
    ax[0].set_xlabel(f"spread (USD), bins of {hs.width_usd:.2f}")
    ax[0].set_ylabel("snapshots (log)")
    ax[0].set_title(f"the spread — {len(hs)} bins, {hs.binned:,} inside them\n"
                    f"{hs.over:,} past 2.00 USD, the widest {m.spread_max_usd:.2f}",
                    fontsize=10)
    ax[0].legend(fontsize=8, loc="best")
    ax[0].grid(alpha=0.25)

    ax[1].bar(hm.edges_usd[:-1], hm.counts, width=hm.width_usd, align="edge",
              color=fs.GREEN, alpha=0.9, lw=0)
    ax[1].axvline(m.mid_mean_usd, color=fs.AMBER, lw=1.3, ls="--",
                  label=f"mean {m.mid_mean_usd:,.1f} USD")
    ax[1].set_xlabel(f"mid (USD), bands of {hm.width_usd:.0f}")
    ax[1].set_ylabel("snapshots")
    ax[1].set_title(f"the mid — {len(hm)} bands, {hm.binned:,} snapshots in them",
                    fontsize=10)
    ax[1].xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax[1].legend(fontsize=8, loc="best")
    ax[1].grid(alpha=0.25)

    fig.suptitle("The day's distribution — Binance BTC/USDT, 2022-10-01, 863,465 snapshots",
                 fontsize=11)
    fig.tight_layout()
    out = IMG / "spread-mid-histogram.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.name)
    print(f"  spread: {len(hs)} bins of {hs.width_usd:.2f} USD, {hs.binned:,} inside, "
          f"{hs.over:,} past the cap, modal bin {int(hs.counts.max()):,}")
    print(f"  mid:    {len(hm)} bands of {hm.width_usd:.0f} USD, {hm.binned:,} inside, "
          f"from {hm.edges_usd[0]:,.0f} to {hm.edges_usd[-1]:,.0f}")


def chart_mid_moves(book):
    """How far the mid moves over 1 s, 10 s and 60 s — and how often that beats a spread.

    The curves are `measures.mid_move_series`; the percentages on the right are the
    `measures.mid_moves` ones, so the chart and the answer table cannot disagree.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fs.apply(plt)
    horizons = (1, 10, 60)
    cols = {1: fs.BLUE, 10: fs.AMBER, 60: fs.GREEN}
    series = {h: measures.mid_move_series(book, h) for h in horizons}
    results = {h: measures.mid_moves(book, h) for h in horizons}

    fig, ax = plt.subplots(1, 2, figsize=(11.0, 4.2), dpi=150)

    for h in horizons:
        move = np.sort(series[h].move_usd)
        xs = move[move > 0]                       # log x: the zeros cannot be plotted
        share = 100.0 * np.searchsorted(move, xs, side="right") / move.size
        ax[0].plot(xs, share, color=cols[h], lw=1.5, label=f"{h} s horizon")
    ref = results[horizons[0]].threshold_usd      # the median spread, derived in measures
    ax[0].axvline(ref, color=fs.RED, lw=1.3, ls="--",
                  label=f"median spread {ref:.2f} USD")
    ax[0].set_xscale("log")
    ax[0].set_xlim(0.01, 200.0)
    ax[0].set_ylim(0.0, 100.0)
    ax[0].set_xlabel("|mid(t + h) − mid(t)| (USD, log)")
    ax[0].set_ylabel("share of windows at or under it (%)")
    ax[0].set_title("the distribution of the move", fontsize=10)
    ax[0].legend(fontsize=8, loc="upper left")
    ax[0].grid(alpha=0.25)

    labels = [f"{h} s" for h in horizons]
    pcts = [results[h].pct_ge_threshold for h in horizons]
    bars = ax[1].bar(labels, pcts, color=[cols[h] for h in horizons], width=0.55)
    for bar, pct in zip(bars, pcts):
        ax[1].annotate(f"{pct:.1f} %",
                       xy=(bar.get_x() + bar.get_width() / 2, pct), xytext=(0, 3),
                       textcoords="offset points", ha="center", fontsize=9, color=fs.TEXT)
    ax[1].set_ylim(0.0, 100.0)
    ax[1].set_ylabel("windows moving at least the spread (%)")
    ax[1].set_title("how often the mid moves further than the whole spread", fontsize=10)
    ax[1].grid(alpha=0.25, axis="y")

    fig.suptitle("How far the mid moves — Binance BTC/USDT, 2022-10-01, 863,465 snapshots",
                 fontsize=11)
    fig.tight_layout()
    out = IMG / "mid-moves.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.name)
    for h in horizons:
        r = results[h]
        print(f"  {h:>2} s: {r.windows:,} windows, median {r.median_usd:.2f}, "
              f"p90 {r.p90_usd:.2f}, p99 {r.p99_usd:.2f}, worst {r.worst_usd:.2f}, "
              f"{r.pct_ge_threshold:.1f} % at or above {r.threshold_usd:.2f} USD")


def main() -> int:
    IMG.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    snap = load.snapshot(BOOK, ROW)
    c = measures.depth_curve(snap, ROW)
    bp, bs, ap, as_, ts = c.bid.price_usd, c.bid.size_btc, c.ask.price_usd, c.ask.size_btc, c.ts_ns
    book = load.book_series(BOOK)
    ts_all = book.ts_ns
    chart_ladder(bp, bs, ap, as_, ts)
    chart_cumulative(c)
    sm = measures.spread_and_mid(book)
    chart_spread(load.snapshot(BOOK, SPREAD_ROW), sm)
    chart_histograms(book, sm)
    chart_mid_moves(book)
    d = measures.depth_at_row(snap, ROW)
    chart_walk_step(c, d)
    chart_heatmap(ts_all)
    chart_heatmap_binned(ts_all)
    # numbers for the page text — from the measure, not recomputed here
    print(f"\nrow {ROW}: mid {c.mid_usd:,.2f}, spread {c.spread_usd:.2f}")
    for label, distances in (("bids", d.bid_usd), ("asks", d.ask_usd)):
        for target, dist in zip(d.targets_btc, distances):
            print(f"  {label}: {target:g} BTC available within {dist:.2f} USD of mid")
    print(f"  best ask {as_[0]:.5f} BTC vs the rung behind it {as_[1]:.5f} BTC")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
