# Getting the data

How to obtain the market data the analysed repository was written against — and
what it actually contains, now that it has been downloaded and measured.

## The short version

```bash
# from the repository root
python3 tools/fetch_data.py            # ~315 MB, no credentials, a few minutes
python3 tools/fetch_data.py --list     # what is available, downloads nothing
```

That fetches the author's day — Binance BTC/USDT order book and trades for
2022-10-01 — into `tools/data/`, git-ignored.

## What you need, and what you do not

Two inputs, both fetched, neither committed:

```mermaid
flowchart TB
    subgraph R["this repository — what is committed"]
        docs["docs/ — 22 pages, 14 charts, the cited PDF"]
        tools["tools/ — the scripts"]
        pages["mkdocs.yml + Pages workflow"]
    end

    subgraph X["fetched on demand — git-ignored, never committed"]
        data["tools/data/ — Crypto Lake sample<br/>863,465 book snapshots<br/>2,190,208 prints · 315 MB"]
        repo["deps/RL-Market-Making/ — the analysed repo<br/>pinned at 55ee16d · 20.6 MB"]
    end

    S3["sample.crypto.lake<br/>public S3 bucket"]
    GH["github.com/CossonArthur/<br/>RL-Market-Making"]

    S3 -->|"python3 tools/fetch_data.py"| data
    GH -->|"python3 tools/fetch_repo.py"| repo

    data -->|"make_dataset_figures.py · make_trades_figures.py<br/>make_book_figures.py · measure_inventory.py"| tools
    repo -->|"make_figures.py · run_comparison.py<br/>make_walkthrough.py · measure_inventory.py"| tools
    tools -->|"writes the charts"| docs
    docs --> pages
```

The market data (`tools/data/`, 315 MB) is Crypto Lake's free sample — not ours to
redistribute. The analysed repository (`deps/RL-Market-Making/`, 20.6 MB) is the
project these notes are *about*: its strategy code, its simulator and its two shipped
Q-tables are read by the scripts, never modified, and it is fetched at the commit the
notes describe. `tools/repo.py` is the one place that resolves the second of the two.

Reading the site needs neither: `mkdocs build` reads `docs/` and `mkdocs.yml` only.

## Where the data comes from

`utils/load_data.py:8` in the analysed repository calls

```python
lakeapi.use_sample_data(anonymous_access=True)
```

which is not a service with a login: it points `lakeapi` at a **public S3
bucket**, `sample.crypto.lake`, readable anonymously. `tools/fetch_data.py`
fetches the same objects directly, so getting started needs neither `lakeapi`
nor `boto3` nor the AWS CLI — only Python's standard library.

The bucket lives in `eu-west-1` and has dots in its name, so the regional
path-style endpoint is the one that works:

```text
https://s3.eu-west-1.amazonaws.com/sample.crypto.lake/<key>
```

## What is available

The free sample covers a handful of days, two symbols, and several tables:

| Table | Binance BTC-USDT days | Size per day |
| --- | --- | --- |
| `book` (20 levels per side) | 2022-10-01, 10-02, 10-03 | 255 / 282 / 328 MiB |
| `trades` | 2022-10-01, 10-02, 10-03 | 60 / 83 / 114 MiB |
| `candles` | 2022-10-01…03 and 2023-08-20…09-19 | — |
| `level_1` | 2022-10-01…15 | — |

Also present: `book_1m`, `book_delta_v2`, `deep_book_1m`, `funding`,
`liquidations`, `open_interest`, other exchanges (ASCENDEX, DYDX, GATEIO) and
`DOGE-USDT`. `--days` and `--tables` take comma-separated lists, so the
neighbouring days are one flag away — which is what makes a walk-forward test
possible (train on 10-01, test on 10-02).

## Where the files land

The S3 key layout is mirrored, which means `pyarrow` can read the result as a
hive-partitioned dataset and hand you `exchange`, `symbol` and `dt` as columns:

```text
tools/data/sample.crypto.lake/
├── book/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet    255 MiB
└── trades/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet   60 MiB
```

`tools/data/` is **git-ignored** (see `.gitignore`). This is Crypto Lake's free
sample: it is not ours to redistribute, and it must never be committed or put
anywhere under `docs/` — everything under `docs/` is published to the site.

The fetcher is idempotent: a file already on disk at the right byte count is
skipped, downloads land in a `.part` file and are renamed on success, and a
short read deletes the partial rather than leaving a file that looks complete.
`--force` re-downloads.

## What you get

This page is the *how*: getting the files onto disk. The *what* lives in
**[The dataset](the-dataset.md)** — five real example rows, a snapshot drawn as a
ladder, the day's statistics with charts, the full schema, and the one caveat that
matters (the book is a fixed 10 Hz sample of a much busier stream).

Worth knowing before you quote anything from the analysed repository: the spread
this data actually shows is **median 0.41 USD** (not the 1.31 its notebook prints)
and the vendor lag is **median 4.65 ms** (not ~250 ms). The dataset page shows
where those two numbers came from — row 0 of the file.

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

## What this unblocks, and what it does not

| | |
| --- | --- |
| **Unblocked** | Measuring the two strategy curves on real rather than synthetic data: fill probability vs. distance from mid, and mark-out vs. distance. That is one pass over 863k snapshots. |
| **Unblocked** | Checking the author's published numbers (29,639 naive fills over 350,000 ticks, mean 0.000239, ADF p 0.5689) against the day they came from. |
| **Unblocked** | A genuine walk-forward test: train on 2022-10-01, test on 2022-10-02. |
| **Still blocked** | Re-running the notebooks end to end. They need `lakeapi` (not installed here), `statsmodels` and `seaborn` (not installed here), and ~2.2 h of CPU per RL ensemble. The data is now on disk; the environment is the remaining gap. |

## Reproducing the measurements on this page

```bash
PY=python3   # needs numpy + pyarrow
$PY - <<'EOF'
import pyarrow.parquet as pq, numpy as np
book = ("tools/data/sample.crypto.lake/book/exchange=BINANCE/"
        "symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet")
t = pq.read_table(book, columns=["timestamp", "receipt_timestamp",
                                 "bid_0_price", "ask_0_price"])
ts, rts = t.column("timestamp").to_numpy(), t.column("receipt_timestamp").to_numpy()
spread = t.column("ask_0_price").to_numpy() - t.column("bid_0_price").to_numpy()
print("snapshots", len(ts), "| spread median", np.median(spread),
      "| lag median ms", np.median((rts - ts) / 1e6))
EOF
```
