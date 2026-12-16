# The trades table — what actually traded

Printed trades. **One chart tells the whole story of this dataset** — the day as
the tape saw it — and below it are the rows that chart is built from and the code
that reproduces every number on this page.

The other table is [the book table](dataset-book.md); the overview of both is
[The dataset](dataset.md).

| | |
| --- | --- |
| Object | `trades/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet` |
| Size | 60 MiB |
| Rows | **2,190,208** |
| One row | **one executed trade** — somebody's order met somebody else's |
| Columns | `side`, `amount`, `price`, `id`, `timestamp`, `receipt_timestamp` |

## The day as the tape saw it

![Traded price and volume across the whole day, one minute per point](../img/trades-day-view.png)

*One day, 1,440 minutes, two panels: the **top** is the volume-weighted average
price of each minute's prints, the **bottom** is the BTC that minute traded. Read
them together — the price ticks down over the day while the volume arrives in
bursts, and the two big volume hours are not where the price moves.*

- **Price**: opens at **19,424**, closes at **19,311** — a −0.6 % day — inside a
  range of about 260 USD (per-minute VWAP 19,214 to 19,478; the prints themselves
  ran 19,159 to 19,484).
- **Volume**: a median of **96.5 BTC a minute**, mean 115, and one minute — **11:29
  UTC, 1,175 BTC in 13,856 prints** — is twelve times the median. The busiest hour
  is 05:00 UTC (12,420 BTC), the quietest 21:00 (2,764 BTC).
- **Not one minute of the day is empty**: the fewest prints in any minute is 446.
  There is no hour to hide in — a market maker quoting all day is quoted against
  flow in every single minute of it.

## The rows behind that chart

Five real rows, the first five prints at or after noon — **every column, exactly as
the file has them**:

| # | `side` | `amount` | `price` | `id` | `timestamp` | `receipt_timestamp` |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1,148,084 | sell | 0.00141 | 19312.04 | 1641694326 | 1664625600000000000 | 1664625600028557568 |
| 1,148,085 | buy | 0.00102 | 19312.95 | 1641694327 | 1664625600004000000 | 1664625600028606976 |
| 1,148,086 | buy | **0.19737** | 19312.65 | 1641694328 | 1664625600008000000 | 1664625600028634112 |
| 1,148,087 | sell | 0.00483 | 19312.05 | 1641694329 | 1664625600010999808 | 1664625600028651520 |
| 1,148,088 | buy | 0.00154 | 19312.95 | 1641694330 | 1664625600012000000 | 1664625600028667136 |

*`#` is the row number in the file (not a column). Both times are int64 nanoseconds
since the epoch: `timestamp` is the exchange's, `receipt_timestamp` the vendor's —
16.7 to 28.6 ms later in these five rows, against a day median of 5.09 ms. So
`1664625600000000000` is simply 12:00:00.000 UTC.*

What the columns mean:

| Column | Meaning |
| --- | --- |
| `side` | the **aggressor**: `buy` = someone bought at the ask (lifted the offer); `sell` = someone sold at the bid (hit the bid) |
| `amount` | size in BTC — the column the volume bars above are summed from |
| `price` | price in USDT |
| `id` | the exchange's trade id, increasing through the day |
| `timestamp` / `receipt_timestamp` | exchange time / when Crypto Lake received it (ns) |

The book table says where liquidity **is**; this table says what actually
**happened**: a row exists only when two orders met.

Read the first row as: *at 12:00:00.000, a **seller** hit the book for 0.00141 BTC
at 19,312.04.* The nearest book snapshot (12:00:00.048) had best bid 19,311.71 and
best ask 19,312.60, so that print landed **inside the spread** — one of the 21.5 %
of prints that do. The third row is a large **buy** at 19,312.65, slightly above
the ask: it took the offer and then more, a sweep.

The book and the trades come from two different exchange streams, so a print can
sit at a price the nearest 100 ms snapshot does not show.

### One row, field by field

All **six columns** of row 1,148,086 — the third of the five above, the 0.19737 BTC
sweep — one field to a line:

| field | value |
| --- | ---: |
| `side` | buy |
| `amount` | 0.19737 |
| `price` | 19312.65 |
| `id` | 1641694328 |
| `timestamp` | 1664625600008000000 |
| `receipt_timestamp` | 1664625600028634112 |

That one print is **20× the median print** (0.0100 BTC) and **200× the order the
analysed robot places** (0.001 BTC) — and it is still only 0.0001 % of the day's
165,625 BTC.

## Reproduce the numbers

Every number on this page comes out of one pass over two parquet columns, with
numpy only. `price` for the line, `amount` for the bars, both binned to the minute.

```python
import numpy as np
import pyarrow.parquet as pq

TRADES = ("tools/data/sample.crypto.lake/trades/exchange=BINANCE/"
          "symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet")
t = pq.read_table(TRADES, columns=["timestamp", "amount", "price"])
ts, amt, px = (t.column(c).to_numpy() for c in ("timestamp", "amount", "price"))

# --- the day, in 1-minute bins
DAY0, MIN = 1664582400 * 10**9, 60 * 10**9     # 2022-10-01 00:00 UTC, 1 minute
i = np.clip((ts - DAY0) // MIN, 0, 1439)        # 9 prints are stamped 23:59:59.989
vol = np.bincount(i, weights=amt, minlength=1440)
n = np.bincount(i, minlength=1440)
vwap = np.bincount(i, weights=amt * px, minlength=1440) / np.maximum(vol, 1e-12)
b = int(np.argmax(vol))
print(f"open {px[0]:,.2f}  close {px[-1]:,.2f}  "
      f"per-minute VWAP {vwap.min():,.0f}-{vwap.max():,.0f}")
print(f"minute volume: median {np.median(vol):.1f}  mean {vol.mean():.0f}  "
      f"max {vol.max():.0f} at {b // 60:02d}:{b % 60:02d}")
print(f"empty minutes {(n == 0).sum()}, fewest prints in a minute {n.min()}")
```

It prints, exactly:

```text
open 19,423.93  close 19,310.95  per-minute VWAP 19,214-19,478
minute volume: median 96.5  mean 115  max 1175 at 11:29
empty minutes 0, fewest prints in a minute 446
```

The same session draws the chart — `vol` and `vwap` are the two arrays it needs:

```python
import matplotlib.pyplot as plt

hour = np.arange(1440) / 60                     # 1,440 minutes, one day in hours

fig, (axp, axv) = plt.subplots(2, 1, figsize=(11, 5.6), sharex=True,
                               gridspec_kw=dict(height_ratios=[1.6, 1]))
axp.plot(hour, vwap, lw=1.1, color="#63b3ed")         # the minute's traded price
axv.bar(hour, vol, width=1 / 60, color="#48bb78")     # the BTC that minute
axp.set_ylabel("traded price, USD")
axv.set_ylabel("BTC traded per minute")
axv.set_xlabel("hour of 2022-10-01 (UTC)")
fig.tight_layout()
fig.savefig("trades-day-view.png", dpi=150)
```

The chart on this page is the same one, drawn with its annotations by
`tools/make_trades_figures.py`.

```bash
python3 tools/fetch_data.py --tables trades        # download this table
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc \
  python3 tools/make_trades_figures.py   # the day chart
```

## The day in numbers

| | |
| --- | --- |
| Prints | **2,190,208** — 2.54 per book snapshot, ~25 per second |
| Sides | **1,119,158 buy / 1,071,050 sell** — near 50/50 |
| Size | median **0.010 BTC** (≈ 193 USD), mean 0.076, max 39.85 |
| Volume | **165,625 BTC** ≈ **3.2 bn USD** notional over the day |
| Timing | median gap between prints **1 ms**, 52 % of gaps ≤ 1 ms, p99 526 ms |
| Placement | **78.5 % at or through the touch**, 21.5 % inside the spread |
| Vendor lag | median **5.09 ms**, p99 42 ms |

**What "volume" means here:** the `amount` column of every print, added up — 165,625
BTC, times the day's average price ≈ 3.2 bn USD. It is arithmetic on one column, not
an exchange statistic: the median print is **0.0100 BTC (193 USD)** and the largest
single print **39.85 BTC (770,000 USD)**, while the top 1 % of prints (≥ 1.11 BTC) carry
**23.6 %** of the day's volume. For scale, a retail-sized order of **0.001 BTC
(19 USD)** is a tenth of the median print — which is why the print-size
distribution matters more than the average: 84.9 % of prints are ≤ 0.1 BTC but they
carry only 16.9 % of the volume.

Two things this table adds to the chart: the prints are **event-driven**, not on
the book's 100 ms [grid](dataset-book.md#the-10-hz-grid) — 52 % of the gaps between
prints are ≤ 1 ms and only 1.1 M distinct timestamps exist for 2.19 M rows, so the
two tables are sampled completely differently and are merged by timestamp — and
about a fifth of the prints land **inside the spread**, at a price between the best
bid and the best ask. Those are the trades a market maker's own resting order
competes with.

## Reading it

```python
import pyarrow.parquet as pq
t = pq.read_table(TRADES, columns=["timestamp", "amount", "price"])
```

Four things worth knowing before you rely on the columns:

- **`side` is the aggressor's side**, not the maker's: `buy` means someone lifted
  the offer. There is no maker/taker flag beyond which side crossed, and no account
  or aggressor id — see [what this table cannot tell you](#what-this-table-cannot-tell-you).
- **The two timestamps are the exchange's and the vendor's**, in int64 nanoseconds;
  their difference is the vendor lag — median 5.09 ms, p99 42 ms.
- **Nine rows are stamped before the day.** They sit at `2022-09-30 23:59:59.989`:
  the partition is cut on a slightly different clock than `timestamp`, which is why
  the minute bins above need a `clip`. In SQL the same rows are why you need a
  `WHERE` — without it there are 1,441 minutes in a one-day file
  ([per-minute volume, checked](checks/minute-volume.md)).
- **Size is not a fill limit.** This table records what two other parties did; it
  has no notion of your order. "A 0.0001 BTC print would fill my 0.001 BTC order"
  is an assumption you are adding, not a fact in the file.

## What this table cannot tell you

- **Who** traded: no aggressor id, no account, no maker/taker flag beyond which
  side crossed.
- **Whether the liquidity was resting or arriving** — a `buy` print at the ask
  does not say whether the ask was sitting there for a minute or a millisecond.
- **Whether one big print is one trader or a hundred.** A 0.2 BTC print may be a
  single order or an aggregated sweep of many small ones; the file has one row per
  match, and nothing joins them.
- **Fees, or which venue's book it was against** (this file is Binance only).
