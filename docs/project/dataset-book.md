# The book table — the order book

The order book: what a row is, how to read it, what it can and cannot tell you.

The other table is [the trades table](dataset-trades.md); the overview of both is
[The dataset](dataset.md).

| | |
| --- | --- |
| Object | `book/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet` |
| Size | 255 MiB |
| Rows | **863,465** |
| One row | a **snapshot** of the top **20 price levels per side**, taken every **100 ms** |
| Columns | 83: `timestamp`, `receipt_timestamp`, `sequence_number`, then 80 level columns |

## What one row is

An **order book** is the list of resting limit orders at one moment: what people
are willing to buy at (bids) and sell at (asks). A row of this table is the whole
visible book at one instant — **not a delta**, not "what changed". To replay the
book you walk the rows in `timestamp` order, reading each as the complete picture.

![One row of the book table: 20 bid levels and 20 ask levels around the mid](../img/dataset-book-snapshot.png)

How to read it — this is the only picture you need for the whole project:

1. **Green, right of the middle: the *bids*** — prices at which someone will
   *buy*, and the bar length is how much BTC they want at that price.
   **Red, left: the *asks*** — prices at which someone will *sell*.
2. The two bars nearest the middle are the best ones: **best bid 19,311.71**,
   **best ask 19,312.60**. Nobody offers to buy higher, or to sell lower.
3. **The dotted line is the mid** — 19,312.15, the average of the two. That is
   *"the price"* you see quoted anywhere.
4. **The amber bracket is the spread** — the gap between best bid and best ask,
   **0.89 USD** here (the day's median is 0.41). **That gap is the entire
   business** in this repository.
5. **Note the scale**: the *whole* 20-level book is only **4.31 USD tall** — 0.02 %
   of a 19,312 USD price — and the bar lengths are on a **log scale**, because
   resting sizes run from 0.0006 to 1.43 BTC.

That picture is row **431,744** — 12:00:00.048 UTC, the first snapshot at or after
noon, which is the rule the charts use to find it. Every other row is the same
thing, 100 ms later.

## The first five rows of the file

Unedited apart from dropping 78 of the 83 columns:

| # | `timestamp` | `receipt_timestamp` | `sequence_number` | `bid_0_price` | `bid_0_size` | `ask_0_price` | `ask_0_size` | spread |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 00:00:00.032 | 00:00:00.279 | 25,095,473,073 | 19,422.61 | 0.01822 | 19,423.92 | 0.00150 | **1.31** |
| 1 | 00:00:00.132 | 00:00:00.287 | 25,095,473,151 | 19,422.32 | 0.00675 | 19,423.62 | 0.38000 | 1.30 |
| 2 | 00:00:00.233 | 00:00:00.294 | 25,095,473,227 | 19,422.37 | 0.25742 | 19,423.48 | 0.03066 | 1.11 |
| 3 | 00:00:00.333 | 00:00:00.962 | 25,095,473,285 | 19,422.38 | 0.08603 | 19,423.42 | 0.07898 | 1.04 |
| 4 | 00:00:00.433 | 00:00:00.969 | 25,095,473,369 | 19,422.02 | 0.02000 | 19,423.35 | 0.03066 | 1.33 |

Four things to notice, and three of them are the point:

1. **`timestamp` steps by 100 ms** — .032, .132, .233, .333, .433. That is the
   sampling grid, all day (see [the 10 Hz grid](#the-10-hz-grid) below).
2. **`sequence_number` jumps by 76–84 per row.** Binance's own counter of book
   events — the gap means ~80 real order-book changes happened between two
   snapshots. The file keeps roughly **one in 35**.
3. **`receipt_timestamp` is 61–629 ms after `timestamp` in these rows**, far more
   than the day's median of **4.65 ms**: the top of the file is a warm-up burst
   (only 0.01 % of the day is over 30 ms). **And row 0 is exactly the event the
   author's notebook prints** — `1664582400.032` / `1664582400.279076`, identical
   to the nanosecond — which is how a 1.31 USD spread and a ~250 ms lag came to be
   quoted as if they described the day.
4. `bid_0`/`ask_0` are the **best** bid and ask; `bid_1` … `ask_19` are the
   nineteen levels behind each of them, each a `price`/`size` pair. Sizes are BTC,
   prices are USDT.

## The depth curve

![Depth curve: how much BTC is available at each distance from the mid](../img/book-cumulative-depth.png)

*Distance from the mid on x, cumulative BTC on y: the row above, summed outwards
from the touch.*

The same 20 levels, read as the question a quoter actually asks — *how much can I
trade at each distance from the mid?*:

| | bids | asks |
| --- | ---: | ---: |
| 0.5 BTC available within | **0.44 USD** of the mid | **0.98 USD** |
| 1.0 BTC within | **0.60 USD** | **0.99 USD** |
| 2.0 BTC within | **0.72 USD** | **1.10 USD** |

The bid side is about twice as thick as the ask side near the touch at this
instant. The empty space between the two curves at zero is the spread — 0.89 USD
here, 0.41 USD at the day's median.

It is three lines of numpy once you have a row, and you can draw it for any row of
the day: [Draw the depth curve yourself](#draw-the-depth-curve-yourself).

Row 431,744 is a deep one; the 20-level window is not always enough to answer a 2 BTC
question, and on **9.2 % of the day** the ladder ends before the target does —
counted by `measures.ladder_coverage`.

## One row, field by field

The same row is on [the rows](rows.md) page as a raw CSV line.

All **83 columns** of row 431,744, as the file has them: three bookkeeping fields, then the 20 levels per side named `bid_0_price`, `bid_0_size` … `bid_19_price`, `bid_19_size` and `ask_0_price` … `ask_19_size`.

| field | value |
| --- | ---: |
| `timestamp` | 1664625600048000000 |
| `receipt_timestamp` | 1664625600053483776 |
| `sequence_number` | 25110450458 |

*Both times are int64 nanoseconds since the epoch: `timestamp` is the exchange's, `receipt_timestamp` the vendor's — 5.48 ms later in this row.*

| level | `bid_k_price` | `bid_k_size` | `ask_k_price` | `ask_k_size` |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 19,311.71 | 0.60745 | 19,312.60 | 0.00133 |
| 1 | 19,311.70 | 0.02863 | 19,312.95 | 0.02011 |
| 2 | 19,311.68 | 0.01291 | 19,313.00 | 0.02409 |
| 3 | 19,311.60 | 0.01000 | 19,313.07 | 0.02166 |
| 4 | 19,311.57 | 0.02158 | 19,313.12 | 0.00060 |
| 5 | 19,311.55 | 1.11785 | 19,313.13 | 0.66799 |
| 6 | 19,311.44 | 1.13065 | 19,313.14 | 1.07309 |
| 7 | 19,311.32 | 0.00651 | 19,313.20 | 0.00735 |
| 8 | 19,311.00 | 0.01201 | 19,313.25 | 0.51775 |
| 9 | 19,310.76 | 0.03562 | 19,313.27 | 1.39540 |
| 10 | 19,310.73 | 0.00632 | 19,313.31 | 0.00403 |
| 11 | 19,310.66 | 0.10000 | 19,313.39 | 0.02627 |
| 12 | 19,310.60 | 0.29890 | 19,313.62 | 0.00485 |
| 13 | 19,310.59 | 0.88293 | 19,313.63 | 0.05000 |
| 14 | 19,310.45 | 0.25891 | 19,313.70 | 0.01000 |
| 15 | 19,310.34 | 0.01000 | 19,313.73 | 0.00659 |
| 16 | 19,310.31 | 0.01157 | 19,313.83 | 0.40007 |
| 17 | 19,309.88 | 1.42602 | 19,313.93 | 0.02000 |
| 18 | 19,309.82 | 0.04264 | 19,314.00 | 0.11423 |
| 19 | 19,309.78 | 0.51784 | 19,314.09 | 0.20720 |

mid 19,312.15 · spread 0.89 · the same 20 levels the ladder and the depth curve above draw.
## The 10 Hz grid

The single most important property of this table:

- **98 % of the gaps between consecutive snapshots are within ±1 ms of 100 ms** —
  94.5 % at 100.0 ms and 5.5 % at 101.0 ms (p1 = p10 = p50 = p90 = 100.0 ms,
  p99 = 101.0, mean 100.06, max 300). Not one hole longer than a second in the
  whole day.
- `sequence_number` advances a **median of 22 per snapshot** (mean 34, max 890) —
  so the raw Binance stream carried about **29.5 million events** that day and
  this file retains **2.9 %** of them.

So: a **regular 10-per-second sample of a much busier stream**, not tick data.

![Snapshot cadence and events skipped per snapshot](../img/dataset-distributions.png)

**What that means for any analysis built on it.** The smallest interval this table
can resolve is 100 ms: the shortest measurable move, the fastest quote update, and
the finest mark-out are all one snapshot. A 1 s or 10 s mark-out is 10 or 100
snapshots, and anything faster than 100 ms cannot be measured in this file at all —
which makes it unfit for any question about latency, queue position or sub-second
reaction, no matter how well posed.

## What the day looks like in this table

| | |
| --- | --- |
| Snapshots | 863,465 over 24 h = 9.99/s |
| Mid price | mean **19,325.8** USD (range 19,160.2 – 19,483.9) |
| Spread | median **0.41**, mean 0.426, p90 0.88, p99 1.36, max 15.62 USD; 59.5 % ≤ 0.5 |
| Top-level size | median **0.014 BTC** per side, mean 0.127, p99 1.51 |
| Volatility | per-tick mid vol std **1.79e-5** (≈ 32 % annualised); 300-tick median **1.34e-5** |
| Vendor lag | median **4.65 ms**, p99 7.27 ms |
| Tick size | 0.01 USD |

![The sample day: mid price, spread, trades per minute, depth](../img/dataset-day.png)

## Reading it

Read only the columns you need — the full table is 863k rows × 83 columns:

```python
import pyarrow.parquet as pq
t = pq.read_table(BOOK, columns=["timestamp", "bid_0_price", "ask_0_price"])
```

Three things worth knowing before you rely on the columns:

- **`timestamp` and `receipt_timestamp` are int64 nanoseconds** since the epoch:
  exchange time, then the vendor's. Their difference is the vendor lag — median
  4.65 ms, p99 7.27 ms ([the day's statistics](#what-the-day-looks-like-in-this-table)).
- **`exchange`, `symbol` and `dt` are partition columns**, added by the reader
  (`pyarrow.dataset` with `partitioning="hive"`), not columns in the file. Read one
  object and they are absent; read the directory as a dataset and they appear. A
  loader that renames them away cannot say which day a row belongs to —
  `lakeapi`, for one, renames `timestamp`→`origin_time` and
  `receipt_timestamp`→`received_time` ([The dataset](dataset.md#full-schema)).
- **The 20 levels are ordered outwards from the touch**, so level 0 is the best
  bid/ask and `np.cumsum` over the sizes is the depth curve. Nothing in the file
  says so; it is the one structural assumption everything else rests on.

## What this table cannot tell you

- **Queue position.** What is left at your price after you join it, and where you
  are in that queue, is not in a 10 Hz snapshot.
- **What happened between two samples.** ~80 events per 100 ms are gone.
- **Fills against your own order.** The book says where liquidity *is*; whether
  your order would have traded, and at what price, is an assumption you bring, not
  a fact in the file. This data can tell you the state of the book; it cannot tell
  you what would have happened to you.

## Draw the depth curve yourself

The chart is 15 lines from the parquet file — no library beyond numpy, pyarrow
and matplotlib:

```python
import numpy as np
import pyarrow.parquet as pq
import matplotlib.pyplot as plt

BOOK = ("tools/data/sample.crypto.lake/book/exchange=BINANCE/"
        "symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet")
ROW, LEVELS = 431744, 20            # row 431744 = 12:00:00.048 UTC

cols = [f"bid_{i}_{f}" for i in range(LEVELS) for f in ("price", "size")] + \
       [f"ask_{i}_{f}" for i in range(LEVELS) for f in ("price", "size")]
t = pq.read_table(BOOK, columns=cols)
row = {c: t.column(c)[ROW].as_py() for c in cols}

bid_p = np.array([row[f"bid_{i}_price"] for i in range(LEVELS)])
bid_s = np.array([row[f"bid_{i}_size"] for i in range(LEVELS)])
ask_p = np.array([row[f"ask_{i}_price"] for i in range(LEVELS)])
ask_s = np.array([row[f"ask_{i}_size"] for i in range(LEVELS)])
mid = (bid_p[0] + ask_p[0]) / 2

fig, ax = plt.subplots(figsize=(9, 4))
ax.plot(bid_p - mid, np.cumsum(bid_s), color="#48bb78", label="bids")
ax.plot(ask_p - mid, np.cumsum(ask_s), color="#f56565", label="asks")
ax.axvline(0, ls=":", color="grey")
ax.set_xlabel("distance from the mid (USD)")
ax.set_ylabel("BTC available, cumulative")
ax.legend()
fig.tight_layout()
fig.savefig("depth-curve.png", dpi=150)
```

`np.cumsum` is the whole trick: the levels are sorted outwards from the touch, so
their running sum *is* the depth curve. Swap `ROW` for any other row of the day and
you have that instant's curve. The chart on this page is drawn by
`tools/make_book_figures.py`.

## Reproducing

```bash
python3 tools/fetch_data.py --tables book        # download this table
MPLCONFIGDIR=/tmp/mplc MPLBACKEND=Agg \
  python3 tools/make_dataset_figures.py
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc \
  python3 tools/make_book_figures.py   # the depth curve
```
