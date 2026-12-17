"""View one book row as a ladder — ASCII in the terminal and a PNG in tools/out/.

Reads a single row of the sample `book` table (default: the first snapshot at or
after 12:00:00 UTC on 2022-10-01 — row 431,744, the row the published ladder picture
draws) and shows all 20 price levels per side with the size resting at each.

Run:
    python3 tools/book_ladder_view.py [--row N]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import figure_style as fs  # noqa: E402
from datastudy.measures import NOON_NS  # noqa: E402

BOOK = (HERE / "data" / "sample.crypto.lake" / "book" / "exchange=BINANCE"
        / "symbol=BTC-USDT" / "dt=2022-10-01" / "1.snappy.parquet")
OUT = HERE / "out"
LEVELS = 20


def noon_row() -> int:
    """The first snapshot at or after 12:00:00 UTC — `measures.row_at`, off the file."""
    ts = pq.read_table(BOOK, columns=["timestamp"]).column("timestamp").to_numpy()
    return int(np.searchsorted(ts, np.int64(NOON_NS), side="left"))


def read_row(row: int):
    cols = ["timestamp", "receipt_timestamp", "sequence_number"] + \
           [f"bid_{i}_{f}" for i in range(LEVELS) for f in ("price", "size")] + \
           [f"ask_{i}_{f}" for i in range(LEVELS) for f in ("price", "size")]
    d = pq.read_table(BOOK, columns=cols).to_pydict()
    bp = np.array([d[f"bid_{i}_price"][row] for i in range(LEVELS)])
    bs = np.array([d[f"bid_{i}_size"][row] for i in range(LEVELS)])
    ap = np.array([d[f"ask_{i}_price"][row] for i in range(LEVELS)])
    as_ = np.array([d[f"ask_{i}_size"][row] for i in range(LEVELS)])
    return bp, bs, ap, as_, d["timestamp"][row], d["receipt_timestamp"][row], d["sequence_number"][row]


def bar(size, lo, hi, width=36):
    """Log-scaled bar, so 6e-4 and 1.4 BTC are both visible."""
    f = (np.log10(size) - np.log10(lo)) / (np.log10(hi) - np.log10(lo))
    return "#" * max(1, int(round(f * width)))


def ascii_ladder(bp, bs, ap, as_, lo, hi):
    print(f"{'':4s} {'level':>5s} {'price':>11s} {'size BTC':>10s} {'gap':>5s}  size (log scale)")
    for i in range(LEVELS - 1, -1, -1):                      # asks, far -> touch
        gap = f"{ap[i+1]-ap[i]:.2f}" if i < LEVELS - 1 else "   -"
        print(f" ASK {i:5d} {ap[i]:11,.2f} {as_[i]:10.5f} {gap:>5s}  {bar(as_[i], lo, hi)}")
    print(f"{'':4s} {'':5s} {'spread':>11s} = {ap[0]-bp[0]:.2f}   mid {(ap[0]+bp[0])/2:,.2f}")
    for i in range(LEVELS):                                   # bids, touch -> far
        gap = f"{bp[i]-bp[i+1]:.2f}" if i < LEVELS - 1 else "   -"
        print(f" BID {i:5d} {bp[i]:11,.2f} {bs[i]:10.5f} {gap:>5s}  {bar(bs[i], lo, hi)}")


def chart(bp, bs, ap, as_, out_path, row):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fs.apply(plt)
    fig, ax = plt.subplots(figsize=(10.5, 6.6), dpi=150)

    # bars: bids to the right of the price axis (green), asks to the left (red)
    ax.barh(bp, bs, height=0.02, color=fs.GREEN, label="bids — 20 price levels")
    ax.barh(ap, -as_, height=0.02, color=fs.RED, label="asks — 20 price levels")
    ax.set_xscale("symlog", linthresh=0.01)
    hi = max(bs.max(), as_.max())
    ax.set_xlim(-hi * 3.2, hi * 3.2)
    ticks = [-1, -0.1, -0.01, 0, 0.01, 0.1, 1]
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{abs(t):g}" for t in ticks])
    ax.set_xlabel("BTC resting at that price  (log scale · bids right, asks left)")

    # level index next to each bar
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
    ax.set_title(
        f"One book row, all 20 levels per side — row {row:,}, 12:00:00 UTC 2022-10-01\n"
        f"bar length = BTC resting at that price; the whole ladder is "
        f"{ap[-1]-bp[-1]:.2f} USD tall around a {mid:,.0f} USD price", fontsize=10)
    ax.grid(axis="y", alpha=0.2)
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)
    print("wrote", out_path)


def main() -> int:
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--row", type=int, default=None,
                     help="row index; the default is the noon snapshot")
    a = ap_.parse_args()
    row = a.row if a.row is not None else noon_row()
    bp, bs, ap, as_, ts, rts, seq = read_row(row)
    print(f"row {row}  timestamp {ts}  receipt {rts}  sequence_number {seq}\n")
    lo, hi = 5e-4, 1.5
    ascii_ladder(bp, bs, ap, as_, lo, hi)
    print(f"\ntotals: bids {bs.sum():.3f} BTC over {LEVELS} levels, asks {as_.sum():.3f} BTC; "
          f"ladder spans {ap[-1]-bp[-1]:.2f} USD")
    OUT.mkdir(exist_ok=True)
    chart(bp, bs, ap, as_, OUT / f"ladder-row-{a.row}.png", a.row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
