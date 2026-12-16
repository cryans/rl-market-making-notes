# The dataset: what is in the sample, and where it comes from

The map: which tables exist, what else the bucket holds, the full schema, and how to
get the files onto disk. The two tables have their own pages —
[the book](dataset-book.md) and [the trades](dataset-trades.md).

## Two tables, and two more that exist but are unused

The sample holds **two** tables that matter, and two is the right classification for
what it can answer:

| Table | Rows | One row is | Detail |
| --- | ---: | --- | --- |
| **[`book`](dataset-book.md)** | 863,465 | a snapshot of the top **20 levels per side**, every **100 ms** | [The book table →](dataset-book.md) |
| **[`trades`](dataset-trades.md)** | 2,190,208 | **one executed trade** — someone's order met someone else's | [The trades table →](dataset-trades.md) |

They answer different questions. `book` says where liquidity **is** (resting
orders, a grid of snapshots); `trades` says what actually **happened** (event-driven
prints). The two are sampled completely differently and must be merged on time
rather than on a key — see [the 10 Hz grid](dataset-book.md#the-10-hz-grid).

**But the free sample holds more**, for the same symbol and the same day:

| Also present | Rows | What it is |
| --- | ---: | --- |
| `level_1` | 713,858 | best bid/ask **only**, no depth: `bid_0_price`, `ask_0_price`, `bid_0_size`, `ask_0_size`, `receipt_timestamp` |
| `candles` | 1,441 | one row per minute: `open`, `high`, `low`, `close`, `volume`, `trades` |

`level_1` is the one worth knowing about: it is a **different feed of the same day**
and should agree with `book` on the spread, so it is a free cross-check on anything
measured here — and with 713,858 rows against `book`'s 863,465 it is also the tell
that the two feeds are sampled on different clocks.

And across other days, symbols and exchanges the bucket also carries `book_1m`,
`book_delta_v2`, `deep_book_1m`, `funding`, `liquidations` and `open_interest` —
none of which have `BINANCE`/`BTC-USDT` data on 2022-10-01. So: **two tables used,
two more available for the same day, six more in the bucket elsewhere.**
`python3 tools/fetch_data.py --list` prints what is actually there.

The downloader discovers the object name rather than assuming it (`level_1` and
`candles` are stored as `converted_<hash>.snappy.parquet` /
`generated_<hash>.snappy.parquet`, not `1.snappy.parquet`).

## Where it comes from

| | |
| --- | --- |
| Provider | [Crypto Lake](https://crypto-lake.com/), free **sample** tier — `lakeapi.use_sample_data(anonymous_access=True)` |
| Actually is | a public S3 bucket, `sample.crypto.lake`, `eu-west-1`, **anonymous read**: no key, no signup |
| Fetch it | `python3 tools/fetch_data.py` — stdlib only, ~315 MB, a few minutes |

That `anonymous_access=True` is not a service with a login: it points `lakeapi` at a
**public S3 bucket**. `tools/fetch_data.py` fetches the same objects directly, so
getting started needs neither `lakeapi` nor `boto3` nor the AWS CLI — only Python's
standard library. The bucket lives in `eu-west-1` and has dots in its name, so the
regional path-style endpoint is the one that works:

```text
https://s3.eu-west-1.amazonaws.com/sample.crypto.lake/<key>
```

## What is available

The free sample covers a handful of days, two symbols and several tables:

| Table | Binance BTC-USDT days | Size per day |
| --- | --- | --- |
| `book` (20 levels per side) | 2022-10-01, 10-02, 10-03 | 255 / 282 / 328 MiB |
| `trades` | 2022-10-01, 10-02, 10-03 | 60 / 83 / 114 MiB |
| `candles` | 2022-10-01…03 and 2023-08-20…09-19 | — |
| `level_1` | 2022-10-01…15 | — |

Also present: other exchanges (ASCENDEX, DYDX, GATEIO) and `DOGE-USDT`. `--days`
and `--tables` take comma-separated lists, so the neighbouring days are one flag
away — which is what makes a walk-forward split possible (measure on 10-01, check
on 10-02).

## Where the files land

The S3 key layout is mirrored, which means `pyarrow` can read the result as a
hive-partitioned dataset and hand you `exchange`, `symbol` and `dt` as columns:

```text
tools/data/sample.crypto.lake/
├── book/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet    255 MiB
└── trades/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet   60 MiB
```

`tools/data/` is **git-ignored**: this is Crypto Lake's free sample, not ours to
redistribute, and it must never be committed or put under `docs/` — everything there
is published to the site. The fetcher is idempotent: a file already on disk at the
right byte count is skipped, downloads land in a `.part` file and are renamed on
success, and a short read deletes the partial rather than leaving a file that looks
complete. `--force` re-downloads.

## Full schema {#full-schema}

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

## Reading it

```python
import pyarrow.parquet as pq
import pyarrow.dataset as ds

base = "tools/data/sample.crypto.lake"
book = f"{base}/book/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet"

pf = pq.ParquetFile(book)
print(pf.metadata.num_rows, pf.schema_arrow.names[:6])   # 863465 timestamp receipt_timestamp ...

t = pq.read_table(book, columns=["timestamp", "bid_0_price", "ask_0_price"])
mid = (t.column("bid_0_price").to_numpy() + t.column("ask_0_price").to_numpy()) / 2

# or as a hive-partitioned dataset, which adds exchange/symbol/dt columns
tab = ds.dataset(f"{base}/book", partitioning="hive").to_table(
    columns=["exchange", "symbol", "dt", "bid_0_price"])
```

Read only the columns you need: the full book table is 863k rows × 83 columns.

## Size, and why the charts are aggregates

315 MB on disk, but 863,465 rows × 83 columns is ~570 MB as float64 arrays and over
1 GB once pandas objects are involved; the trades add 2.19 M rows. So every chart on
this site is an **aggregate**: 1-minute buckets (1,440 points per series) for time,
fixed-bin histograms for distributions, and a single row when you want to see what
one looks like. Never the row count.

## Reproducing the charts

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc python3 tools/make_dataset_figures.py
```

Writes `docs/img/dataset-day.png`, `dataset-distributions.png` and
`dataset-book-snapshot.png`, and prints the aggregates it used so the numbers on
these pages can be checked.
