# The dataset

What we downloaded, what the two tables are, and what else the source holds.
The two tables have their own pages — this one is the map.

**Jump straight to a table:**
[**The book table →**](dataset-book.md) — the order book, 863,465 snapshots ·
[**The trades table →**](dataset-trades.md) — printed trades, 2,190,208 rows

## The short answer: two tables, and two more that exist but are unused

The analysed repository reads **two** tables, and two is the right classification
for everything it does:

| Table | Rows | One row is | Detail |
| --- | ---: | --- | --- |
| **[`book`](dataset-book.md)** | 863,465 | a snapshot of the top **20 levels per side**, every **100 ms** | [The book table →](dataset-book.md) |
| **[`trades`](dataset-trades.md)** | 2,190,208 | **one executed trade** — someone's order met someone else's | [The trades table →](dataset-trades.md) |

They answer different questions. `book` says where liquidity **is** (resting
orders, a grid of snapshots); `trades` says what actually **happened** (event-driven
prints). The repository loads both and merges them by timestamp
(`utils/load_data.py:95`).

**But the free sample holds more**, for the same symbol and the same day:

| Also present | Rows | What it is | Used here? |
| --- | ---: | --- | --- |
| `level_1` | 713,858 | best bid/ask only (no depth) — `receipt_timestamp`, `bid_0_price`, `ask_0_price`, `bid_0_size`, `ask_0_size` | no |
| `candles` | 1,441 | one row per minute: `open`, `high`, `low`, `close`, `volume`, `trades` | no |

And across other days, symbols and exchanges the bucket also carries `book_1m`,
`book_delta_v2`, `deep_book_1m`, `funding`, `liquidations` and `open_interest` —
none of which have `BINANCE`/`BTC-USDT` data on 2022-10-01. So: **two tables used,
two more available for the same day, six more in the bucket elsewhere.**
`python3 tools/fetch_data.py --list` prints what is actually there.

The downloader discovers the object name rather than assuming it (`level_1` and
`candles` are stored as `converted_<hash>.snappy.parquet` /
`generated_<hash>.snappy.parquet`, not `1.snappy.parquet`) — see
[Getting the data](getting-the-data.md).

## Where it comes from

| | |
| --- | --- |
| Provider | [Crypto Lake](https://crypto-lake.com/), free **sample** tier — `lakeapi.use_sample_data(anonymous_access=True)` |
| Actually is | a public S3 bucket, `sample.crypto.lake`, `eu-west-1`, **anonymous read**: no key, no signup |
| Fetch it | `python3 tools/fetch_data.py` (stdlib only) or a plain `curl` — see [Getting the data](getting-the-data.md) |

## The day at a glance

| | |
| --- | --- |
| Symbol / exchange / day | BTC-USDT, BINANCE, **2022-10-01**, 00:00:00 → 23:59:59 UTC |
| Book snapshots | **863,465** — ten per second, 20 levels per side |
| Trades | **2,190,208** (2.54 per snapshot) |
| Mid price | mean **19,325.8** USD (range 19,160.2 – 19,483.9) |
| Spread | median **0.41**, mean 0.426, p90 0.88, p99 1.36, max 15.62 USD |
| Volume | 165,625 BTC ≈ 3.2 bn USD |
| Vendor lag | median **4.65 ms** (book), 5.09 ms (trades) |
| Per-tick mid vol | std **1.79e-5** ⇒ ≈ 32 % annualised |

![The sample day: mid price, spread, trades per minute, depth](../img/dataset-day.png)

## Read this first: the book is a 10 Hz sample

98 % of the gaps between consecutive book snapshots are within ±1 ms of 100 ms
(94.5 % at 100.0 ms, 5.5 % at 101.0 ms), and `sequence_number` advances a median of
22 per snapshot — so the file keeps **2.9 %** of the raw Binance stream. The trades
table is not on that grid at all (median gap 1 ms). Full working, and what it means
for the analysed repository, is on
[the book table page](dataset-book.md#the-10-hz-grid).

## Full schema

**`book`** — 83 columns: `timestamp`, `receipt_timestamp`, `sequence_number`, then
80 level columns = 20 levels × 2 sides × {price, size}. Timestamps are int64
**nanoseconds**.

**`trades`** — `side`, `amount`, `price`, `id`, `timestamp`, `receipt_timestamp`.

Reading the parquet directly rather than through `lakeapi`: `lakeapi` renames
`timestamp`→`origin_time`, `receipt_timestamp`→`received_time`,
`amount`→`quantity`, and the `exchange`/`symbol`/`dt` values in the paths are
**partition columns**, not columns in the file.

## What it is not

- **Not the raw Binance stream** — 2.9 % of it, resampled to 10 Hz.
- **One symbol, one exchange, one day** (the bucket also holds `DOGE-USDT`, other
  exchanges and 2022-10-02/03).
- **No fees, no queue, no execution model** — prices and sizes only.
- **Not ours to redistribute** — git-ignored, never published.

## Size, and why the charts are aggregates

315 MB on disk, but 863,465 rows × 83 columns is ~570 MB as float64 arrays and over
1 GB once pandas or the repo's `@dataclass` objects are involved; the trades add
2.19 M rows. So every chart on this site is an **aggregate**: 1-minute buckets
(1,440 points per series) for time, fixed-bin histograms for distributions, and a
single row when you want to see what one looks like. Never the row count.

## Reproducing the charts

```bash
# from the repository root
PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc \
    python3 tools/make_dataset_figures.py
```

Writes `docs/img/dataset-day.png`, `dataset-distributions.png` and
`dataset-book-snapshot.png`, and prints the aggregates it used so the numbers on
these pages can be checked. Its fourth figure, `dataset-trades.png`, is retired to
`tools/out/` — the trades page draws its own chart now, from
`tools/make_trades_figures.py` ([the trades table](dataset-trades.md)).

## Read next

- **[The book table →](dataset-book.md)** — what a snapshot is, the first five rows
  of the file, the ladder, the 10 Hz grid.
- **[The trades table →](dataset-trades.md)** — the day as the tape saw it, the rows
  that chart is made of, and the code that reproduces every number.
