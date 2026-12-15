"""Two charts of the trades table, and the numbers the trades page quotes.

1. `docs/img/trades-day-view.png` — **the** chart on the trades page: the traded
   price (per-minute VWAP of the prints) above the volume (BTC per minute) below,
   across the whole 24 h day, in 1,440 minute bins.
2. `tools/out/trade-size-curve.png` — **retired** from the page (the day chart
   tells the story on its own): every print of 2022-10-01 sorted by size, drawn
   twice — the share of prints at or below each size and the share of the volume
   those prints carry. Set aside in tools/out/, never published; still drawn
   because the numbers it shows are quoted elsewhere on the site.

Run:
    MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc \
        python3 tools/make_trades_figures.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import figure_style as fs  # noqa: E402

TRADES = (HERE / "data" / "sample.crypto.lake" / "trades" / "exchange=BINANCE"
          / "symbol=BTC-USDT" / "dt=2022-10-01" / "1.snappy.parquet")
IMG = HERE.parent / "docs" / "img"
OUT = HERE / "out"      # set-aside figures: kept out of docs/, never published

ROBOT = 0.001           # the notebook's TRADE_SIZE (strategies/*.py default 0.01)
THRESHOLDS = (0.001, 0.01, 0.1, 1.0)
DAY0 = 1664582400 * 10**9   # 2022-10-01 00:00:00 UTC, the day the file is labelled with
MIN = 60 * 10**9            # 1-minute bins
MINUTES = 1440


class SizeCurve:
    """The empirical CDF of the day's print sizes, by count and by volume."""

    def __init__(self, amount: np.ndarray):
        self.s = np.sort(amount)
        self.n = self.s.size
        self.vol = float(self.s.sum())
        self.cum_vol = np.cumsum(self.s) / self.vol

    def share(self, x: float) -> tuple[float, float]:
        """(% of prints at or below x, % of volume at or below x)."""
        k = int(np.searchsorted(self.s, x, side="right"))
        prints = 100.0 * k / self.n
        volume = 100.0 * self.cum_vol[k - 1] if k else 0.0
        return prints, volume

    def top_share(self, frac: float) -> float:
        """% of the day's volume carried by the largest `frac` of prints."""
        k = int(round(frac * self.n))
        return 100.0 * self.s[self.n - k:].sum() / self.vol

    def start_of_top(self, frac: float) -> float:
        """The size at which the largest `frac` of prints begins."""
        return float(self.s[self.n - int(round(frac * self.n))])


def chart_size_curve(c: SizeCurve) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fs.apply(plt)

    xs = np.logspace(np.log10(c.s[0]), np.log10(c.s[-1]), 1200)
    prints = np.array([c.share(x)[0] for x in xs])
    volume = np.array([c.share(x)[1] for x in xs])
    p_robot, v_robot = c.share(ROBOT)
    top5_start, top5_share = c.start_of_top(0.05), c.top_share(0.05)
    top5_at = c.share(top5_start)[1]

    fig, ax = plt.subplots(figsize=(10.0, 5.4), dpi=150)
    ax.set_xscale("log")
    ax.fill_between(xs, volume, prints, color=fs.GREY, alpha=0.10, lw=0)
    ax.plot(xs, prints, color=fs.BLUE, lw=1.8, label="share of prints")
    ax.plot(xs, volume, color=fs.AMBER, lw=1.8, label="share of the BTC volume")

    # the one marker: the robot's own order
    ax.axvline(ROBOT, color=fs.GREY, ls=":", lw=1.1)
    ax.plot([ROBOT], [p_robot], "o", color=fs.BLUE, ms=5)
    ax.plot([ROBOT], [v_robot], "o", color=fs.AMBER, ms=5)
    ax.annotate("", xy=(ROBOT, p_robot), xytext=(ROBOT, v_robot),
                arrowprops=dict(arrowstyle="<->", color=fs.GREY, lw=1.4))
    # The label sits at the top of the marker line, where nothing else is drawn:
    # the two curves only reach the top band beyond 10 BTC (prints) / 20 BTC (volume).
    ax.text(ROBOT * 1.1, 98,
            f"the robot's own order — {ROBOT} BTC\n"
            f"{p_robot:.1f} % of prints, {v_robot:.1f} % of the volume",
            fontsize=8, color=fs.TEXT, va="top", ha="left", linespacing=1.5)

    # the other end: where the volume actually lives. The text sits inside the
    # wedge between the curves, which is widest around 0.05 BTC.
    ax.plot([top5_start], [top5_at], "o", ms=5, color=fs.AMBER)
    ax.annotate(f"the biggest 5 % of prints\ncarry {top5_share:.0f} % of the volume",
                xy=(top5_start, top5_at), xytext=(0.021, 50), fontsize=8,
                color=fs.AMBER, linespacing=1.5, va="center",
                arrowprops=dict(arrowstyle="->", color=fs.AMBER, lw=1.0))

    ax.set_xlim(c.s[0], c.s[-1] * 1.6)
    ax.set_ylim(0, 104)
    ax.set_yticks([0, 20, 40, 60, 80, 100])
    # Decimal sizes, not 10^-3: this axis is BTC, and the ladder chart on the book
    # page labels its size axis the same way.
    ticks = [1e-5, 1e-4, 1e-3, 1e-2, 1e-1, 1, 10]
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{t:g}" if t >= 1 else f"{t:.5f}".rstrip("0") for t in ticks])
    ax.xaxis.set_minor_formatter(plt.NullFormatter())
    ax.set_xlabel("trade size (BTC, log scale)")
    ax.set_ylabel("share of the day, cumulative (%)")
    ax.set_title("What size is the flow coming at me?\n"
                 f"every print of 2022-10-01, BINANCE BTC-USDT, sorted smallest to "
                 f"largest — {c.n:,} prints, {c.vol:,.0f} BTC",
                 fontsize=10)
    # Major gridlines only: the minor ones on a 6.8-decade log axis draw 50-odd
    # extra lines and turn the whole plot grey.
    ax.grid(alpha=0.2, which="major", axis="y")
    ax.grid(alpha=0.12, which="major", axis="x")
    ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(0.005, 0.99))
    fig.tight_layout()
    # RETIRED from the page (the user cut the whole size section: the day chart tells
    # the story on its own), so it is written to tools/out/ and never published. Still
    # drawn because the numbers it shows are quoted elsewhere on this site.
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / "trade-size-curve.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.relative_to(HERE.parent))


class DayBins:
    """The day in 1-minute bins: traded price, volume, prints.

    One bin per minute of 2022-10-01 (UTC), 1,440 of them, no empty minutes. The nine
    prints the file stamps 2022-09-30 23:59:59.989 fall in minute 0.
    """

    def __init__(self, ts: np.ndarray, amount: np.ndarray, price: np.ndarray):
        i = np.clip((ts - DAY0) // MIN, 0, MINUTES - 1)
        self.volume = np.bincount(i, weights=amount, minlength=MINUTES)
        self.prints = np.bincount(i, minlength=MINUTES)
        notional = np.bincount(i, weights=amount * price, minlength=MINUTES)
        self.vwap = notional / np.maximum(self.volume, 1e-12)
        self.hours = np.arange(MINUTES) / 60.0


def chart_day_view(d: DayBins) -> None:
    """The whole day as the tape saw it: the traded price above, the volume below."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fs.apply(plt)

    fig, (axp, axv) = plt.subplots(
        2, 1, figsize=(11.0, 5.6), dpi=150, sharex=True, layout="constrained",
        gridspec_kw=dict(height_ratios=[1.6, 1.0], hspace=0.05))

    axp.plot(d.hours, d.vwap, lw=1.1, color=fs.BLUE)
    hi, lo = int(np.argmax(d.vwap)), int(np.argmin(d.vwap))
    # labels off the point, into the plot: the high is in the first half hour, so a
    # centred label above it hangs out of the axes into the tick labels
    for i, off, ha, va in ((hi, (7, 0), "left", "center"), (lo, (0, -7), "center", "top")):
        axp.plot([d.hours[i]], [d.vwap[i]], "o", ms=4, color=fs.BLUE)
        axp.annotate(f"{d.vwap[i]:,.0f}", xy=(d.hours[i], d.vwap[i]), xytext=off,
                     textcoords="offset points", fontsize=8, color=fs.BLUE,
                     ha=ha, va=va)
    axp.set_ylabel("traded price, USD")
    axp.set_title("The day as the tape saw it — traded price above, volume below\n"
                  f"each minute's volume-weighted average of its own prints; "
                  f"{d.prints.sum():,} prints, {d.volume.sum():,.0f} BTC, "
                  "BINANCE BTC-USDT, 2022-10-01",
                  fontsize=10, loc="left")
    axp.grid(alpha=0.2)
    span = d.vwap.max() - d.vwap.min()
    axp.set_ylim(d.vwap.min() - span * 0.18, d.vwap.max() + span * 0.18)

    busy = int(np.argmax(d.volume))
    axv.bar(d.hours, d.volume, width=1 / 60.0, color=fs.GREEN)
    axv.annotate(f"{busy // 60:02d}:{busy % 60:02d} — {d.volume[busy]:,.0f} BTC in one minute,\n"
                 f"the busiest of the day",
                 xy=(d.hours[busy], d.volume[busy]), xytext=(d.hours[busy] + 1.4, d.volume[busy] * 0.80),
                 fontsize=8, color=fs.GREEN, linespacing=1.5,
                 arrowprops=dict(arrowstyle="->", color=fs.GREEN, lw=1.0))
    axv.set_ylabel("BTC traded per minute")
    axv.set_title(f"Volume — median minute {np.median(d.volume):,.0f} BTC, "
                  f"mean {d.volume.mean():,.0f} BTC", fontsize=10, loc="left")
    axv.set_xlabel("hour of 2022-10-01 (UTC)")
    axv.set_xlim(0, 24)
    axv.set_xticks(range(0, 25, 4))
    axv.grid(alpha=0.2)

    IMG.mkdir(parents=True, exist_ok=True)
    out = IMG / "trades-day-view.png"
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out.relative_to(HERE.parent))


def main() -> int:
    t = pq.read_table(TRADES, columns=["timestamp", "amount", "price"])
    amount = t.column("amount").to_numpy()
    c = SizeCurve(amount)
    chart_size_curve(c)
    d = DayBins(t.column("timestamp").to_numpy(), amount, t.column("price").to_numpy())
    chart_day_view(d)
    print(f"\nper minute: prints {d.prints.min()}–{d.prints.max()}, "
          f"volume {d.volume.min():.0f}–{d.volume.max():.0f} BTC, "
          f"vwap {d.vwap.min():,.0f}–{d.vwap.max():,.0f} USD")
    print(f"  empty minutes: {(d.prints == 0).sum()}; "
          f"first minute vwap {d.vwap[0]:,.2f}, last {d.vwap[-1]:,.2f}")
    b = int(np.argmax(d.volume))
    print(f"  busiest minute {b//60:02d}:{b%60:02d} = {d.volume[b]:.0f} BTC, "
          f"{d.prints[b]:,} prints")
    hourly = d.volume.reshape(24, 60).sum(axis=1)
    print("  BTC by hour: " + " ".join(f"{v:.0f}" for v in hourly))

    print(f"\n{c.n:,} prints, {c.vol:,.3f} BTC, median {np.median(c.s):.5f}, "
          f"mean {c.s.mean():.3f}, max {c.s.max():.2f}, min {c.s[0]:g}")
    for t in THRESHOLDS:
        p, v = c.share(t)
        print(f"  <= {t:>6} BTC: {p:5.1f} % of prints, {v:5.1f} % of volume")
    print(f"  prints bigger than the robot's order: {100 - c.share(ROBOT)[0]:.1f} %")
    for f in (0.05, 0.01, 0.001):
        print(f"  the top {f*100:g} % of prints (>= {c.start_of_top(f):.2f} BTC) "
              f"carry {c.top_share(f):.1f} % of the volume")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
