"""Charts of the real Crypto Lake sample day (tools/data -> docs/img).

Every panel is an AGGREGATE, deliberately: the book table has 863,465 rows and
the trade table 2,190,208, and plotting either raw would be both unreadable and
unfair to the reader's browser. Time series are binned to 1-minute buckets
(1,440 points across the day); distributions are fixed-bin histograms.

Run:
    PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc \
      python3 tools/make_dataset_figures.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import figure_style

figure_style.apply(plt)
from figure_style import AMBER, GREEN, RED, BLUE, PURPLE, GREY, DARK  # noqa: E402

HERE = Path(__file__).resolve().parent
BASE = HERE / "data" / "sample.crypto.lake"
BOOK = BASE / "book/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet"
TRADES = BASE / "trades/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet"
IMG = HERE.parent / "docs" / "img"
OUT = HERE / "out"           # set-aside figures: kept out of docs/ (not published)

DAY = 86400e9  # ns
BIN = 60e9     # 1-minute bins


def minute_index(ts, t0):
    return ((ts - t0) // BIN).astype(np.int64)


def agg(idx, values, n, how="mean"):
    """Per-minute aggregate of `values` by minute index `idx`."""
    if how == "sum":
        return np.bincount(idx, weights=values, minlength=n)
    if how == "count":
        return np.bincount(idx, minlength=n)
    if how == "mean":
        s = np.bincount(idx, weights=values, minlength=n)
        c = np.bincount(idx, minlength=n)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(c > 0, s / np.maximum(c, 1), np.nan)
    raise ValueError(how)



def book_ladder(out_path, levels=20):
    """One order-book snapshot, drawn to be read by someone who has never seen one.

    A single annotated panel: the 20 bid levels below the mid and the 20 ask
    levels above it, bar length = BTC resting at that price. Sizes span two
    orders of magnitude (median 0.014, max ~1.5 BTC), so the size axis is
    symlog — on a linear axis all but the largest level are invisible slivers.
    """
    pf = pq.ParquetFile(BOOK)
    ts = pq.read_table(BOOK, columns=["timestamp"]).column("timestamp").to_numpy()
    target = ts[0] - ts[0] % DAY + 12 * 3600 * 10**9      # 12:00:00 UTC
    i0 = int(np.searchsorted(ts, target))

    rows_per_group = [pf.metadata.row_group(g).num_rows
                      for g in range(pf.metadata.num_row_groups)]
    acc = 0
    for g, n in enumerate(rows_per_group):
        if i0 < acc + n:
            group, off = g, i0 - acc
            break
        acc += n

    cols = [f"bid_{i}_{f}" for i in range(levels) for f in ("price", "size")] + \
           [f"ask_{i}_{f}" for i in range(levels) for f in ("price", "size")]
    tab = pf.read_row_group(group, columns=cols)
    bp = np.array([tab.column(f"bid_{j}_price").to_numpy()[off] for j in range(levels)])
    bs = np.array([tab.column(f"bid_{j}_size").to_numpy()[off] for j in range(levels)])
    ap = np.array([tab.column(f"ask_{j}_price").to_numpy()[off] for j in range(levels)])
    as_ = np.array([tab.column(f"ask_{j}_size").to_numpy()[off] for j in range(levels)])
    mid = (bp[0] + ap[0]) / 2
    spread = ap[0] - bp[0]

    fig, ax = plt.subplots(figsize=(11, 6.5))
    # bids to the right (green), asks to the left (red) — the usual ladder reading
    ax.barh(bp, bs, height=0.004, color=GREEN, label=f"bids — what you can SELL into ({levels} levels)")
    ax.barh(ap, -as_, height=0.004, color=RED, label=f"asks — what you can BUY from ({levels} levels)")

    ax.set_xscale("symlog", linthresh=0.01)
    ax.set_xlim(-max(as_.max(), bs.max()) * 2.2, max(as_.max(), bs.max()) * 2.2)
    ticks = [-1, -0.1, -0.01, 0, 0.01, 0.1, 1]
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{abs(x):g}" for x in ticks])
    ax.set_xlabel("BTC resting at that price  (log scale; bids right, asks left)")

    ax.axhline(mid, ls=":", lw=1.2, color=GREY)
    ax.annotate("mid", xy=(ax.get_xlim()[1] * 0.75, mid), va="bottom", ha="right",
                fontsize=9, color=GREY)

    # the spread, drawn as an arrow between the two best levels
    ax.annotate("", xy=(ax.get_xlim()[1] * 0.30, ap[0]), xytext=(ax.get_xlim()[1] * 0.30, bp[0]),
                arrowprops=dict(arrowstyle="<->", color=AMBER, lw=1.6))
    ax.text(ax.get_xlim()[1] * 0.33, mid, f"  spread\n  {spread:.2f} USD",
            va="center", fontsize=10, color=AMBER, fontweight="bold")

    ax.annotate(f"best bid {bp[0]:,.2f}", xy=(bs[0], bp[0]),
                xytext=(bs[0] * 3.0, bp[0] - 0.06), fontsize=9, color=GREEN,
                arrowprops=dict(arrowstyle="->", color=GREEN, lw=1))
    ax.annotate(f"best ask {ap[0]:,.2f}", xy=(-as_[0], ap[0]),
                xytext=(-as_[0] * 3.0, ap[0] + 0.06), fontsize=9, color=RED,
                arrowprops=dict(arrowstyle="->", color=RED, lw=1))

    ax.set_ylabel("price (USD)")
    ax.set_title(
        f"One row of the book table — 12:00:00 UTC, {len(ts):,} rows like this in the day\n"
        f"the entire visible book is only {ap[-1]-bp[-1]:.2f} USD tall, around a "
        f"{mid:,.0f} USD price", fontsize=11)
    ax.grid(axis="y", alpha=0.2)
    ax.legend(fontsize=9, loc="lower right")
    fig.tight_layout()
    fig.savefig(out_path, dpi=110)
    plt.close(fig)
    print("wrote", Path(out_path).name)



def trades_figure(out_path):
    """What the trades table is made of, in four aggregated panels."""
    tr = pq.read_table(TRADES, columns=["timestamp", "side", "amount", "price"])
    tts = tr.column("timestamp").to_numpy()
    amt = tr.column("amount").to_numpy()
    px = tr.column("price").to_numpy()
    side = np.array(tr.column("side").to_pylist())

    # prevailing book at each trade, for the "inside the spread" panel
    b = pq.read_table(BOOK, columns=["timestamp", "bid_0_price", "ask_0_price"])
    bts = b.column("timestamp").to_numpy()
    bid = b.column("bid_0_price").to_numpy()
    ask = b.column("ask_0_price").to_numpy()
    i = np.clip(np.searchsorted(bts, tts, side="right") - 1, 0, len(bts) - 1)
    bidv, askv = bid[i], ask[i]
    inside = ((side == "buy") & (px < askv - 1e-9)) | ((side == "sell") & (px > bidv + 1e-9))

    # NOTE: the trades file opens with 9 prints stamped 2022-09-30 23:59:59.989 (they
    # cross the partition boundary). `tts[0] - tts[0] % DAY` therefore floors to the
    # day *before*: the axis came out 48 hours wide, with 1,440 empty minutes on the
    # left and the whole day squeezed into the right half. Bin from the day the file
    # is labelled with instead, and keep those 9 prints in minute 0.
    t0 = tts[0] - tts[0] % DAY
    if tts[-1] - t0 >= DAY:
        t0 += DAY
    n = int((tts[-1] - t0) // BIN) + 1
    ti = np.clip(minute_index(tts, t0), 0, n - 1)
    hours = np.arange(n) / 60.0

    fig, ax = plt.subplots(2, 2, figsize=(13, 7), sharex=False)

    vol = agg(ti, amt, n, how="sum")
    ax[0, 0].bar(hours, vol, width=1 / 60.0, color=GREEN)
    ax[0, 0].set_ylabel("BTC traded per minute")
    ax[0, 0].set_title(f"Volume — {amt.sum():,.0f} BTC over the day", fontsize=10)
    ax[0, 0].set_xlabel("hours into 2022-10-01 (UTC)")
    ax[0, 0].grid(alpha=0.25)

    bins = np.logspace(np.log10(0.00001), np.log10(40), 60)
    ax[0, 1].hist(amt, bins=bins, color=BLUE)
    ax[0, 1].set_xscale("log")
    ax[0, 1].set_yscale("log")
    ax[0, 1].axvline(np.median(amt), color=AMBER, lw=1.6,
                     label=f"median {np.median(amt):.3f} BTC")
    ax[0, 1].set_xlabel("trade size (BTC, log)")
    ax[0, 1].set_ylabel("prints (log)")
    ax[0, 1].set_title("Trade size — half the prints are 0.01 BTC or less", fontsize=10)
    ax[0, 1].legend(fontsize=8)
    ax[0, 1].grid(alpha=0.25)

    # per-minute price envelope of the prints themselves
    lo = np.full(n, np.nan); hi = np.full(n, np.nan); me = agg(ti, px, n)
    order = np.argsort(ti); ti_s, px_s = ti[order], px[order]
    starts = np.searchsorted(ti_s, np.arange(n))
    ends = np.searchsorted(ti_s, np.arange(n), side="right")
    for m in range(n):
        if ends[m] > starts[m]:
            seg = px_s[starts[m]:ends[m]]
            lo[m], hi[m] = seg.min(), seg.max()
    ax[1, 0].fill_between(hours, lo, hi, color=BLUE, alpha=0.35, label="min–max of prints")
    ax[1, 0].plot(hours, me, lw=1.2, color=AMBER, label="mean print price")
    ax[1, 0].set_ylabel("price (USD)")
    ax[1, 0].set_xlabel("hours into 2022-10-01 (UTC)")
    ax[1, 0].set_title("Trade prices per minute — 1,440 points, not 2.19 m", fontsize=10)
    ax[1, 0].legend(fontsize=8)
    ax[1, 0].grid(alpha=0.25)

    share = agg(ti, inside.astype(float), n)
    ax[1, 1].plot(hours, 100 * share, lw=1.2, color=PURPLE)
    ax[1, 1].axhline(100 * inside.mean(), color=AMBER, lw=1.4, ls="--",
                     label=f"day average {100*inside.mean():.1f}%")
    ax[1, 1].set_ylabel("% of prints inside the spread")
    ax[1, 1].set_xlabel("hours into 2022-10-01 (UTC)")
    ax[1, 1].set_title("Prints that trade inside the current spread (a mid-point fill)", fontsize=10)
    ax[1, 1].legend(fontsize=8)
    ax[1, 1].grid(alpha=0.25)

    fig.suptitle("The trades table — 2,190,208 executed prints on 2022-10-01, aggregated",
                 fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(out_path, dpi=110)
    plt.close(fig)
    print("wrote", Path(out_path).name)


def main() -> int:
    if not BOOK.exists():
        raise SystemExit(f"missing {BOOK} - run tools/fetch_data.py first")

    cols = ["timestamp", "receipt_timestamp", "sequence_number",
            "bid_0_price", "ask_0_price"] + \
           [f"bid_{i}_size" for i in range(5)] + [f"ask_{i}_size" for i in range(5)]
    b = pq.read_table(BOOK, columns=cols)
    ts = b.column("timestamp").to_numpy()
    rts = b.column("receipt_timestamp").to_numpy()
    seq = b.column("sequence_number").to_numpy()
    bid = b.column("bid_0_price").to_numpy()
    ask = b.column("ask_0_price").to_numpy()
    depth5 = sum(b.column(f"bid_{i}_size").to_numpy() for i in range(5)) + \
             sum(b.column(f"ask_{i}_size").to_numpy() for i in range(5))
    mid = (bid + ask) / 2.0
    spread = ask - bid

    tr = pq.read_table(TRADES, columns=["timestamp", "receipt_timestamp", "amount", "price"])
    tts = tr.column("timestamp").to_numpy()
    tlag = (tr.column("receipt_timestamp").to_numpy() - tts) / 1e6
    amt = tr.column("amount").to_numpy()

    t0 = min(ts[0], tts[0])
    if t0 % DAY:                      # start the axis at the labelled day, not at the
        t0 += DAY - t0 % DAY          # 9 trade rows that cross the midnight boundary
    n = int((max(ts[-1], tts[-1]) - t0) // BIN) + 1     # exactly 1,440 bins, not 1,441
    bi = minute_index(ts, t0)
    ti = np.clip(minute_index(tts, t0), 0, n - 1)
    hours = np.arange(n) / 60.0

    # ---------------- Figure A: the day in four panels ----------------
    fig, ax = plt.subplots(2, 2, figsize=(13, 7), sharex=True)

    mid_m = agg(bi, mid, n)
    ax[0, 0].plot(hours, mid_m, lw=1.2, color="#63b3ed")
    ax[0, 0].set_ylabel("mid (USD)")
    ax[0, 0].set_title("Mid price — 1-minute mean of 863,465 snapshots", fontsize=10)
    ax[0, 0].grid(alpha=0.3)

    sp_m = agg(bi, spread, n)
    ax[0, 1].plot(hours, sp_m, lw=1.2, color="#ed8936")
    ax[0, 1].axhline(np.median(spread), ls="--", lw=1, color="#8a93a3")
    ax[0, 1].text(0.5, np.median(spread), f" day median {np.median(spread):.2f}",
                  va="bottom", fontsize=8, color="#8a93a3")
    ax[0, 1].set_ylabel("best ask − best bid (USD)")
    ax[0, 1].set_title("Spread — 1-minute mean", fontsize=10)
    ax[0, 1].grid(alpha=0.3)

    ax[1, 0].bar(hours, agg(ti, np.ones_like(amt), n, how="count"),
                 width=1 / 60.0, color="#48bb78")
    ax[1, 0].set_ylabel("trades per minute")
    ax[1, 0].set_title("Trade prints — 2,190,208 over the day", fontsize=10)
    ax[1, 0].set_xlabel("hours into 2022-10-01 (UTC)")
    ax[1, 0].grid(alpha=0.3)

    ax[1, 1].plot(hours, agg(bi, depth5, n), lw=1.2, color="#b794f4")
    ax[1, 1].set_ylabel("BTC in the top 5 levels, both sides")
    ax[1, 1].set_title("Book depth — sum of 10 levels, 1-minute mean", fontsize=10)
    ax[1, 1].set_xlabel("hours into 2022-10-01 (UTC)")
    ax[1, 1].grid(alpha=0.3)

    fig.suptitle("Crypto Lake sample day — Binance BTC/USDT, 2022-10-01 (real data, 1-minute aggregates)",
                 fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(IMG / "dataset-day.png", dpi=110)
    plt.close(fig)
    print("wrote dataset-day.png")

    # ---------------- Figure B: distributions ----------------
    fig, ax = plt.subplots(2, 2, figsize=(13, 7))

    ax[0, 0].hist(spread, bins=np.linspace(0, 2.0, 120), color="#ed8936")
    ax[0, 0].axvline(np.median(spread), color="#f56565", lw=1.4,
                     label=f"median {np.median(spread):.2f}")
    ax[0, 0].axvline(np.percentile(spread, 99), color="#63b3ed", lw=1.2, ls="--",
                     label=f"p99 {np.percentile(spread,99):.2f}")
    ax[0, 0].set_yscale("log")
    ax[0, 0].set_xlabel("spread (USD)")
    ax[0, 0].set_ylabel("snapshots (log)")
    ax[0, 0].set_title("Spread distribution — 863,465 snapshots", fontsize=10)
    ax[0, 0].legend(fontsize=8)
    ax[0, 0].grid(alpha=0.3)

    lag = (rts - ts) / 1e6
    ax[0, 1].hist(np.clip(lag, 0, 30), bins=120, color="#63b3ed")
    ax[0, 1].axvline(np.median(lag), color="#f56565", lw=1.4,
                     label=f"median {np.median(lag):.2f} ms")
    ax[0, 1].set_yscale("log")
    ax[0, 1].set_xlabel("receipt_timestamp − timestamp (ms), clipped at 30")
    ax[0, 1].set_ylabel("snapshots (log)")
    ax[0, 1].set_title("Vendor receive lag — the book feed", fontsize=10)
    ax[0, 1].legend(fontsize=8)
    ax[0, 1].grid(alpha=0.3)

    # the sampling finding: snapshot gaps and sequence-number steps
    gaps = np.diff(ts) / 1e6
    ax[1, 0].hist(np.clip(gaps, 0, 400), bins=200, color="#8a93a3")
    ax[1, 0].set_yscale("log")
    ax[1, 0].set_xlabel("gap between consecutive snapshots (ms)")
    ax[1, 0].set_ylabel("count (log)")
    ax[1, 0].set_title(
        f"Snapshot cadence — a fixed ~10 Hz grid "
        f"({((gaps >= 99) & (gaps <= 101)).mean():.0%} of gaps within ±1 ms of 100 ms)", fontsize=10)
    ax[1, 0].grid(alpha=0.3)

    step = np.diff(seq)
    ax[1, 1].hist(np.clip(step, 0, 400), bins=200, color="#b794f4")
    ax[1, 1].set_yscale("log")
    ax[1, 1].set_xlabel("sequence_number advance per snapshot (raw events skipped)")
    ax[1, 1].set_ylabel("count (log)")
    ax[1, 1].set_title(
        f"Events skipped per snapshot — median {int(np.median(step))}, "
        f"only {100*len(ts)/(seq[-1]-seq[0]):.1f}% of the raw stream retained", fontsize=10)
    ax[1, 1].grid(alpha=0.3)

    fig.suptitle("What the sample data is made of — distributions, not scatter", fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(IMG / "dataset-distributions.png", dpi=110)
    plt.close(fig)
    print("wrote dataset-distributions.png")

    # ---------------- Figure C: one snapshot as a ladder ----------------
    book_ladder(IMG / "dataset-book-snapshot.png")

    # ---------------- Figure D: the trades table (RETIRED) ----------------
    # The four panels here are the trades page's two story charts (price, volume)
    # plus two duplicates — so the page now draws `trades-day-view.png` and
    # `trade-size-curve.png` instead (tools/make_trades_figures.py) and this one
    # lives in tools/out/, set aside, not published. Kept because it still shows
    # the "share of prints inside the spread" panel that neither story chart has.
    OUT.mkdir(parents=True, exist_ok=True)
    trades_figure(OUT / "dataset-trades.png")

    print(f"\nchecks: snapshots {len(ts):,} | trades {len(amt):,} | "
          f"minutes {n:,} | mid mean {mid.mean():,.1f} | spread median {np.median(spread):.3f} | "
          f"lag median {np.median(lag):.2f} ms | gap within 1ms of 100ms {((gaps>=99)&(gaps<=101)).mean():.1%} | "
          f"retained {100*len(ts)/(seq[-1]-seq[0]):.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
