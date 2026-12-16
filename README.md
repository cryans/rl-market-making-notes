# RL-Market-Making — exploration notes

**Read the notes → <https://cryans.github.io/rl-market-making-notes/>**

Read-only exploration notes on
[`CossonArthur/RL-Market-Making`](https://github.com/CossonArthur/RL-Market-Making),
a tabular-RL market maker over one captured day of Binance BTC/USDT data — **Arthur
Cosson's** public repository, cloned read-only and not modified. An exposition of
the data it runs on, the code, and what we found in it: not an audit of the
author's project and not a judgement call on its value.

**Work in progress.** These notes are here to show *how we approach a dataset and a
codebase* — what we look at first, what we measure, and how we check it.

## Read the notes

- **[The dataset](https://cryans.github.io/rl-market-making-notes/project/the-dataset/)** — the map: which tables exist, what else the source holds
- **[The book table](https://cryans.github.io/rl-market-making-notes/project/dataset-book/)** — a snapshot every 100 ms: the ladder, the depth curve, the 10 Hz grid
- **[The trades table](https://cryans.github.io/rl-market-making-notes/project/dataset-trades/)** — the day as the tape saw it, the rows, and the code that reproduces them
- **[Findings](https://cryans.github.io/rl-market-making-notes/assessment/findings/)** — eleven defects, with `file:line` evidence

## The data, in four lines

Everything the analysed robot ever sees comes from **one day — 2022-10-01** — of the
Binance BTC/USDT market, from Crypto Lake's free sample: an order book of **863,465
snapshots** on a fixed 10 Hz grid (20 price levels per side, only 2.9 % of the raw
exchange stream) and **2,190,208 printed trades**, 165,625 BTC ≈ 3.2 bn USD. The book
says where liquidity *is*; the trades say what actually *happened*. The spread is a
median **0.41 USD**; the median print is **0.0100 BTC**.

That is the short version — [The dataset](https://cryans.github.io/rl-market-making-notes/project/the-dataset/)
is the long one.

## What is here, and what is not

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

```bash
python3 tools/fetch_data.py      # -> tools/data/              the Crypto Lake sample
python3 tools/fetch_repo.py      # -> deps/RL-Market-Making/   the analysed repo @ 55ee16d
```

Neither is committed: the sample is not ours to redistribute, and the analysed
repository is a third-party project (its strategy code, simulator and two shipped
Q-tables are read from the clone, never modified). Both directories are git-ignored,
so `git add -A` cannot pick them up. `tools/repo.py` is the one place that resolves
the clone; the scripts that need the data resolve `tools/data/` relative to `tools/`.
Reading the site needs neither: `mkdocs build` reads `docs/` and `mkdocs.yml` only.

## Reproduce a chart

The scripts need `numpy`, `pyarrow` and `matplotlib` (`pandas` and `scipy` for the
comparison run). The ones that import the analysed repository also need
`PYTHONDONTWRITEBYTECODE=1`, so Python never writes `__pycache__` into it.

```bash
python3 tools/fetch_data.py                       # the day's data
MPLBACKEND=Agg python3 tools/make_trades_figures.py   # the trades page's chart
```

Every page ends with the commands for its own numbers.

## Provenance and licence

- The analysed repository is a public GitHub project, cloned read-only: no local
  modifications, and no file inside it was written to. The notes quote short
  excerpts and line references for review purposes, and reproduce no figure from it.
- The market data is Crypto Lake's free sample, fetched from their public bucket at
  read time — not redistributed here.
- **Prose and figures** (`docs/`) are licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
  — see `LICENSE-docs`. **The scripts** (`tools/`) are [MIT](LICENSE).

## Build the site

```bash
pip install -r requirements.txt   # mkdocs-material
mkdocs serve                      # http://127.0.0.1:8000/
mkdocs build --strict             # HTML into site/
```

The site is published by GitHub Actions on every push to `main`
(`.github/workflows/pages.yml`; repository setting: Pages → Source → GitHub Actions).
