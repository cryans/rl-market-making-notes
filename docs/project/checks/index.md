# The four measures, in SQL and in Python

Each page below takes one measure, gives it **twice** — once in SQL
(`src/datastudy/sql_measures_<measure>.sql`, with a `.py` runner beside it) and once in numpy
(`src/datastudy/measures.py`) — and points at the
test that checks them against each other *and* against an answer worked out by hand
on [the worked example](fixture.md): five book snapshots and six trades, committed as
CSV so they can be checked in a spreadsheet.

## Four layers, and why

- **`schema.py` — the types.** `Level`, `BookSnapshot`, `Trade` for a row;
  `BookSeries`, `TradeSeries`, `MinuteBins` for the columns; `SpreadAndMid`,
  `MidMoves`, `DepthAtRow`, `MinuteVolume` for the results. Every field names the
  parquet column it carries *and* its unit (`_ns`, `_ms`, `_usd`, `_btc`), because
  nanoseconds-versus-milliseconds and BTC-versus-USD are the two mistakes this
  dataset invites. **Nothing passes a bare `np.array`.**
- **`load.py` — the only module that reads parquet.** `book_series(path)`,
  `trade_series(path)`, `snapshot(path, row)` return the types above.
- **`measures.py` — the calculation.** Pure functions over those types: no paths, no
  file handling. **series** (`depth_curve`, `mid_move_series`, `minute_bins`, `book_cadence`,
  `trade_cadence`) produce what the charts draw; **measures** (`spread_and_mid`,
  `mid_moves`, `depth_at_row`, `minute_volume`) reduce a series to the numbers these
  pages publish; `spread_histogram` and `mid_histogram` build the day's **distribution**,
  which is a reduction too.
- **`sql_measures_<measure>.sql` + `.py` — the same four in SQL**, the query in the
  `.sql` file a reader can open on its own and the runner beside it, both returning the
  *same result objects*, so the two are compared object to object rather than dict to dict.

**Every chart draws from the series layer, and every number in the text comes from
the measure layer.** The figure scripts do not recompute anything: `make_book_figures.py`
plots `measures.depth_curve(...)` and prints `measures.depth_at_row(...)`; the trades
chart is a view over `measures.minute_bins(...)`; the day figure's panels come from
`load.book_series(...)`. That is why a chart and a sentence cannot disagree — and
`test_figure_scripts_draw_from_the_measures` fails if one of them goes back to
reading the parquet and reducing it locally.

The types are checked: `uv run mypy tools`, configured in `[tool.mypy]` in
`pyproject.toml`. Every type, field and unit is listed on [the types](types.md).

It caught a real inconsistency on the way in: the trades day-chart used to **clip**
the nine pre-day prints into minute 0 while the published measure **excludes** them.
The chart now excludes them too — minute 0 goes from 1,807 to 1,798 prints and from
157.726 to 157.688 BTC. Four of the five published images are otherwise
byte-identical before and after the refactor.

## Why there are three checks and not one

Every claim on this site is a number. **Two implementations agreeing is not evidence
that either is right** — a bug shared by both passes the comparison. So:

1. **Right.** A synthetic fixture — five snapshots, three levels per side, two
   minutes of tape — whose answers can be worked out on paper. Asserted in *both*
   implementations, so a shared bug fails.
2. **Agree.** The same measure from both implementations, compared **unrounded**, to
   1e-9 — on the fixture and on the real sample.
3. **Stable.** The numbers printed on these pages, asserted, so an edit that moves
   one fails the suite.

The fixture is built in the test file from literal numbers; the expected values are
computed by hand in the comments above them.

## Run it

```bash
uv sync                                  # the dev group: pytest, duckdb, numpy, pyarrow, mypy
uv run python tools/fetch_data.py        # the sample, 315 MB
uv run pytest -v                         # 35 passed
                                         # 21 passed, 14 skipped without the sample
```

The fixture is [on its own page](fixture.md), with the arithmetic shown.

| # | measure | SQL | Python | fixture (by hand) | real day | test |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | [spread and mid](spread.md) | `sql_measures_spread_and_mid.sql` | `measures.spread_and_mid` | 5 rows → median **0.40** | 863,465 rows → median **0.41** | `test_spread_and_mid_*_is_right` |
| 2 | [the depth curve](depth.md) | `sql_measures_depth_at_row.sql` | `measures.depth_at_row` | row 0 → **0.20/0.20/0.30** | row 431,744 → **0.44/0.60/0.72** | `test_depth_*_is_right` |
| 3 | [how far the mid moves](mid-moves.md) | `sql_measures_mid_moves.sql` | `measures.mid_moves` | 4 windows → median **0.45** | 79.3 % of 10 s windows |
| 4 | [per-minute volume](minute-volume.md) | `sql_measures_minute_volume.sql` | `measures.minute_volume` | 2 min → median **0.80** | 1,440 min → median **96.5** | `test_minute_volume_*_is_right` |

One page goes a step further: [the spread and the mid](spread.md#the-distribution-over-the-day)
also builds the day's **distribution** — a histogram of the spread in 0.05 USD bins and
of the mid in 1.00 USD bands — in both implementations, compared bin for bin.

All four are also compared directly, and the separation is enforced:

```text
test_python_and_sql_agree_on_the_fixture            PASSED
test_python_and_sql_agree_on_the_real_sample[1]     PASSED
test_python_and_sql_agree_on_the_real_sample[10]    PASSED
test_python_and_sql_agree_on_the_real_sample[60]    PASSED
test_figure_scripts_draw_from_the_measures[x3]      PASSED
test_measures_are_reductions_of_the_series          PASSED
test_the_cadence_the_pages_quote                    PASSED
test_results_are_the_declared_types                 PASSED
test_the_fixture_loader_returns_the_same_row...     PASSED
```

## What this does not cover

- **The fixture exercises the arithmetic, not the volume.** It catches a wrong
  formula; it cannot catch something that only shows up at 863k rows — for that the
  real-sample agreement is the check, and the two implementations are written
  independently enough to differ on it (numpy `searchsorted` vs DuckDB `ASOF JOIN`;
  `np.percentile` vs `quantile_cont`).
- **The fixture cannot exercise a shallow ladder.** Its thinnest row holds exactly
  2.0 BTC, so the 2 BTC walk lands on the last rung instead of past it. The rows where
  the walk has no answer are counted by `measures.ladder_coverage`, from the real
  sample only.
- **Rounding is not tested.** The functions return unrounded floats on purpose; the
  *pages* round. A rounding change would not fail the suite.
- **The figures are not asserted pixel by pixel.** What is asserted is that they
  draw from the measures (`test_figure_scripts_draw_from_the_measures`) and that the
  palette clears its contrast floors (`tools/check_contrast.py`). A chart that plots
  the wrong *slice* of the right series would not be caught.
- **The SQL is not performance-tested.** `sql_measures_mid_moves.sql` sorts 863k rows twice and
  runs an asof join; it takes seconds, and that is all that is claimed.
