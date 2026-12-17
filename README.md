# One day of BTC/USDT — a data study

**Read the notes → [`docs/index.md`](docs/index.md)**

A study of **one day of Binance BTC/USDT market data** — 2022-10-01, from Crypto
Lake's free sample: **863,465 order-book snapshots** and **2,190,208 printed
trades**. What the data is, what it can support, and what it cannot.

Written by **Stephen Cryan** in about two working days, in collaboration with the
DeepSeek LLM, under a harness that fetches the data, computes the numbers and draws
the figures. Scope is **the data only** — no model, no trading view. The sample came to
my attention through [Arthur Cosson's](https://github.com/CossonArthur)
[`RL-Market-Making`](https://github.com/CossonArthur/RL-Market-Making), which reads
this day; his project is untouched here and is not the subject of these notes.

## Layout

```text
pyproject.toml          the project: dependencies, the dev group, pytest, mypy
uv.lock                 the locked resolution
src/datastudy/          the calculation
  schema.py               the types — row, column and result, units in the field names
  load.py                 the only module that reads the parquet files
  measures.py             pure functions over those types: the four published measures
  sql_measures_*.sql      the same measures in SQL, one query per measure — DuckDB
  sql_measures_*.py         the runner for each: load the .sql, run it, return the type
  sql_measures_connect.py   the connection and the two helpers they share
  fixture.py              five snapshots and six trades, answers worked out by hand
tools/                  the scripts: fetch_data, fetch_market_rules, archive_sources,
                        the four figure builders, the palette check, the ladder viewer
sources/                the manifest and the copies that licensing allows to be
                        published; the copyrighted one stays git-ignored
tests/                  the checks — 35 of them
docs/                   the notes: 15 pages, 9 charts, the fixture CSVs
.github/workflows/      type-check, test, and a strict docs build
```

The calculation is a package so the tests and the scripts import it as one
(`from datastudy import measures`) rather than by putting a directory on `sys.path`.

## Read the notes

- **[Overview](docs/index.md)** — the 60-second
  version, the day at a glance, and what the data cannot support
- **[The dataset](docs/project/dataset.md)** — the map: which tables exist, what else the source holds, how to fetch it
- **[The book table](docs/project/dataset-book.md)** — a snapshot every 100 ms: the ladder, the depth curve, the 10 Hz grid
- **[The trades table](docs/project/dataset-trades.md)** — the day as the tape saw it, and the code that reproduces it
- **[About Binance](docs/project/binance.md)** — the venue behind the rows: what
  regulators alleged, and what Binance and its founder admitted
- **[The venue's rules](docs/project/market-rules.md)** — the tick, the step, the
  notional floor from Binance's own API, and the fee it does not publish
- **[The four measures, checked](docs/project/checks/index.md)** — each measure in SQL and in Python, with the test that says they agree
- **[The worked example](docs/project/checks/fixture.md)** — five rows in a CSV you can check in Excel

## The data, in four lines

Everything is **one day — 2022-10-01** — of the Binance BTC/USDT market, from Crypto
Lake's free sample: an order book of **863,465 snapshots** on a fixed 10 Hz grid
(20 price levels per side, only **2.9 %** of the ~29.5 M raw exchange events) and
**2,190,208 printed trades**, 165,625 BTC ≈ 3.2 bn USD. The book says where
liquidity *is*; the trades say what actually *happened*. The spread is a median
**0.41 USD** — 0.21 bps — and the mid moves further than it in **79 % of ten-second
windows**. The median print is **0.0100 BTC**.

## What is here, and what is not

One input, fetched on demand and never committed:

```bash
uv run python tools/fetch_data.py      # -> tools/data/   the Crypto Lake sample, 315 MB
```

The sample is Crypto Lake's free sample and is not ours to redistribute, so
`tools/data/` is git-ignored. **Nothing else is needed** — no other repository, no
clone. Reading the site needs even less: `mkdocs build` reads `docs/` and
`mkdocs.yml` only.

## Reproduce a chart

`pyproject.toml` defines everything: the site's dependencies, the checks' dependencies
(the `dev` group), the test layout and the type-check. [uv](https://docs.astral.sh/uv/)
reads it; `uv.lock` is committed.

```bash
uv sync                                    # .venv from uv.lock
uv run python tools/fetch_data.py          # the day's data, 315 MB
uv run python tools/make_trades_figures.py # the trades page's chart
uv run pytest                              # 35 tests: Python vs SQL vs hand-computed
uv run mypy tools                          # the calculation is typed
uv run python -m datastudy.fixture --csv /tmp  # the 5-row worked example as CSV
uv run python tools/check_contrast.py      # the figure palette, measured
```

The scripts need `numpy`, `pyarrow` and `matplotlib`; `duckdb` for the SQL. Every
page ends with the commands for its own numbers.

## Provenance and licence

- The market data is Crypto Lake's free sample, fetched from their public bucket at
  read time — not redistributed here.
- The articles cited on [About Binance](docs/project/binance.md) are archived copies,
  retrieved 2026-12-16. The ones that may be republished — US Government works (DOJ,
  CFTC, SEC, Treasury) and Wikipedia (CC BY-SA 4.0) — are committed under
  `docs/sources/` with a `MANIFEST.json` of URLs, licences and sha256; the one
  copyrighted article stays out, in the git-ignored `sources/archive/`. The page links
  the original and the copy.
- **Prose and figures** (`docs/`) are licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
  — see `LICENSE-docs`. **The scripts** (`tools/`) are [MIT](LICENSE).

## Build the site

```bash
uv sync                           # installs mkdocs-material too
uv run mkdocs serve               # http://127.0.0.1:8000/
uv run mkdocs build --strict      # HTML into site/
```

Checked by GitHub Actions on every push to `main` (`.github/workflows/ci.yml`): the
type-check, the 35 tests and a strict docs build. **Nothing is published** — the
notes are read in the repository under [`docs/`](docs/index.md), and
`mkdocs build --strict` stays in CI so a broken relative link, a missing image or a
page left out of the nav cannot land on `main`.
