# The types

`tools/schema.py` defines what the calculation is allowed to hold. Nothing passes a
bare `np.array` or a dict: a function that needs the spread takes a `BookSeries` and
returns a `SpreadAndMid`.

Every field names the parquet column it carries **and its unit** — `_ns`, `_ms`,
`_usd`, `_btc` — because nanoseconds-versus-milliseconds and BTC-versus-USD are the
two mistakes this dataset invites, and a unit in the name is the cheapest way to
make them impossible to mix.

The field tables below are read out of `tools/schema.py`; if a field is added there
and not here, the page is wrong.

## The one rule

**`tools/load.py` is the only module that reads parquet.** `tools/measures.py` takes
the types and never sees a path; the figure scripts take the types and never see a
column. `mypy.ini` type-checks `schema.py`, `load.py`, `measures.py`,
`sql_measures_*.py` and `fixture.py` with `disallow_untyped_defs`, and
`test_results_are_the_declared_types` asserts the four measures return what they
declare.

```python
book = load.book_series(BOOK)                # BookSeries   — reads the parquet, once
snap = load.snapshot(BOOK, 431744)           # BookSnapshot — one row, all 20 levels
stats = measures.spread_and_mid(book)        # SpreadAndMid  — a number the page quotes
moves = measures.mid_moves(book, seconds=10) # MidMoves
depth = measures.depth_at_row(snap, 431744)  # DepthAtRow
```

## The three layers

| layer | types | built by | used by |
| --- | --- | --- | --- |
| **row** | `Level`, `BookSnapshot`, `Trade` | `load.snapshot`, `load.trades`, `fixture` | one row at a time; the fixture |
| **column** | `BookSeries`, `TradeSeries`, `MinuteBins`, `MidMoveSeries`, `LadderSeries` | `load.book_series`, `load.trade_series`, `measures.minute_bins`, `measures.mid_move_series`, `load.ladder_series` | the measures, the charts |
| **result** | `SpreadAndMid`, `MidMoves`, `DepthAtRow`, `LadderCoverage`, `MinuteVolume`, `Histogram`, `DepthCurve`, `BookCadence`, `TradeCadence` | `measures.*`, `sql_measures_*.py` | the pages, the tests |

Row types exist because one row is what you can look at — and what
[the worked example](fixture.md) is written in. Column types exist because 863,465
`BookSnapshot` objects is not a thing to hold in memory. Both describe the same rows.

## Row types

### `Level`

| field | type | parquet column |
| --- | --- | --- |
| `price_usd` | `float` | `bid_k_price` / `ask_k_price` |
| `size_btc` | `float` | `bid_k_size` / `ask_k_size` |

### `BookSnapshot`

One row of the `book` table. `bids` and `asks` are ordered outwards from the touch,
so index 0 is the best price on its side — nothing in the file states that, and it is
the one structural assumption the depth measures rest on.

| field | type | parquet column |
| --- | --- | --- |
| `ts_ns` | `int` | `timestamp` |
| `receipt_ts_ns` | `int` | `receipt_timestamp` |
| `sequence_number` | `int` | `sequence_number` |
| `bids` | `(datastudy.Level, …)` | `bid_0_*` … `bid_19_*` |
| `asks` | `(datastudy.Level, …)` | `ask_0_*` … `ask_19_*` |

Derived, never stored: `best_bid`, `best_ask`, `mid_usd`, `spread_usd`, `levels`.

### `Trade`

One row of the `trades` table. `side` is the **aggressor** — `"buy"` means someone
lifted the offer. The file has no maker/taker flag beyond it.

| field | type | parquet column |
| --- | --- | --- |
| `ts_ns` | `int` | `timestamp` |
| `receipt_ts_ns` | `int` | `receipt_timestamp` |
| `trade_id` | `int` | `id` |
| `side` | `str` | `side` — the aggressor |
| `amount_btc` | `float` | `amount` |
| `price_usd` | `float` | `price` |

## Column types

### `BookSeries`

| field | type | parquet column |
| --- | --- | --- |
| `ts_ns` | `I64` | `timestamp`, sorted |
| `receipt_ts_ns` | `I64` | `receipt_timestamp` |
| `sequence_number` | `I64` | `sequence_number` |
| `bid_usd` | `F64` | `bid_0_price` |
| `ask_usd` | `F64` | `ask_0_price` |
| `depth_btc` | `F64` | Σ `bid_i_size` + Σ `ask_i_size`, top *N* levels |

Derived properties: `mid_usd`, `spread_usd`, `lag_ms` (`receipt − exchange`),
`gaps_ms` (to the previous snapshot), and `len(book)` rows.

### `TradeSeries`

| field | type | parquet column |
| --- | --- | --- |
| `ts_ns` | `I64` | `timestamp` |
| `receipt_ts_ns` | `I64` | `receipt_timestamp` |
| `amount_btc` | `F64` | `amount` |
| `price_usd` | `F64` | `price` |
| `side` | `str array | None` | `side` — only when asked for (`with_side=True`) |

Derived properties: `lag_ms`, `gaps_ms`, `len(trades)`.

### `MinuteBins`

The tape in one-minute bins of a single UTC day — 1,440 entries, indexed by minute.

| field | type | parquet column |
| --- | --- | --- |
| `vol_btc` | `F64` | Σ `amount` per minute, in-day rows only |
| `prints` | `I64` | count of prints per minute |
| `vwap_usd` | `F64` | Σ amount·price / Σ amount per minute |
| `in_day` | `B1` | which rows of the `TradeSeries` were kept |

Derived properties: `minutes`, `present` (which minutes have prints).

**The nine rows stamped `2022-09-30 23:59:59.989` are excluded, not clipped.** A
clipped bin disagrees with the SQL, which filters them out — that disagreement was
live in the trades chart until the chart was pointed at `minute_bins`.

### `MidMoveSeries`

The mid's move over one horizon — one entry per snapshot that has a later snapshot to
compare against. `mid_moves` is a reduction of it, and the mid-moves chart draws it.

| field | type | parquet column |
| --- | --- | --- |
| `horizon_s` | `int` | — the horizon the window was cut at |
| `ts_ns` | `I64` | `timestamp` of the snapshot the window opens on |
| `move_usd` | `F64` | \|mid(t + h) − mid(t)\|, from `bid_0_price` and `ask_0_price` |

Derived: `len()` — the number of windows. The **asof** join drops the tail of the day:
863,455 windows at 1 s, 863,365 at 10 s and 862,865 at 60 s, which is the 100 ms grid's
worth of snapshots with nothing late enough to compare against.

### `LadderSeries`

The whole visible ladder per snapshot — **every** level the file carries, not the top
*N*. `BookSeries.depth_btc` sums a few levels for one chart; this sums all of them and
keeps the sides apart, which is what says whether the top of the book can fill a size.

| field | type | parquet column |
| --- | --- | --- |
| `ts_ns` | `I64` | `timestamp`, sorted |
| `mid_usd` | `F64` | `(bid_0_price + ask_0_price) / 2` |
| `bid_total_btc` | `F64` | Σ `bid_i_size`, every level |
| `ask_total_btc` | `F64` | Σ `ask_i_size`, every level |
| `bid_window_usd` | `F64` | `mid − bid_19_price` |
| `ask_window_usd` | `F64` | `ask_19_price − mid` |
| `levels` | `int` | levels per side the file carries (20 here) |

Derived properties: `thin_total_btc` (the side that runs out first), `window_usd` (the
narrower of the two windows), `len(ladder)`.

## Result types

| result | returned by | the number it carries |
| --- | --- | --- |
| `SpreadAndMid` | `measures.spread_and_mid` | [the spread and the mid](spread.md) |
| `MidMoves` | `measures.mid_moves` | [how far the mid moves](mid-moves.md) |
| `DepthAtRow` | `measures.depth_at_row` | [the depth curve](depth.md) |
| `LadderCoverage` | `measures.ladder_coverage` | the rows where the 20 levels run out before the target |
| `MinuteVolume` | `measures.minute_volume` | [per-minute volume](minute-volume.md) |
| `DepthCurve` | `measures.depth_curve` | the two curves the depth chart draws |
| `BookCadence`, `TradeCadence` | `measures.book_cadence`, `measures.trade_cadence` | the 10 Hz grid and the vendor lags |

the `sql_measures_*.py` runners return these **same objects**, which is what makes the two
implementations comparable: `assert_same` checks the type first, then every field.

### `SpreadAndMid`

| field | type |
| --- | --- |
| `snapshots` | `int` |
| `spread_median_usd` | `float` |
| `spread_mean_usd` | `float` |
| `spread_p90_usd` | `float` |
| `spread_p99_usd` | `float` |
| `spread_max_usd` | `float` |
| `pct_le_half_usd` | `float` |
| `mid_mean_usd` | `float` |

### `MidMoves`

| field | type |
| --- | --- |
| `seconds` | `int` |
| `threshold_usd` | `float` |
| `windows` | `int` |
| `median_usd` | `float` |
| `p90_usd` | `float` |
| `p99_usd` | `float` |
| `worst_usd` | `float` |
| `pct_ge_threshold` | `float` |

### `DepthAtRow`

| field | type |
| --- | --- |
| `row` | `int` |
| `mid_usd` | `float` |
| `targets_btc` | `(float, …)` |
| `bid_usd` | `(float, …)` |
| `ask_usd` | `(float, …)` |

`bid_usd` and `ask_usd` are aligned positionally with `targets_btc`: index *i* is the
distance to fill `targets_btc[i]`.

### `LadderCoverage`

A reduction of `LadderSeries`: on how many snapshots the thinner side holds less than a
target at all — the boundary of `DepthAtRow`, which assumes the walk reaches it.

| field | type |
| --- | --- |
| `snapshots` | `int` |
| `levels_visible` | `int` |
| `targets_btc` | `(float, …)` |
| `rows_short` | `(int, …)` |
| `pct_short` | `(float, …)` |
| `thin_side_median_btc` | `(float, …)` |
| `thin_side_median_all_btc` | `float` |
| `window_median_usd` | `float` |

`rows_short`, `pct_short` and `thin_side_median_btc` are aligned positionally with
`targets_btc`.

### `MinuteVolume`

| field | type |
| --- | --- |
| `n_minutes` | `int` |
| `vol_median_btc` | `float` |
| `vol_mean_btc` | `float` |
| `vol_max_btc` | `float` |
| `busiest_minute` | `str` |
| `fewest_prints` | `int` |

### `Histogram`

The shape of one column over the day — the distribution, not a summary of it.

| field | type | what it holds |
| --- | --- | --- |
| `width_usd` | `float` | the bin width |
| `edges_usd` | `F64` | one entry more than `counts`: bin *i* is `[edges[i], edges[i+1])` |
| `counts` | `I64` | snapshots in each bin |
| `over` | `int` | values at or beyond the last edge — the spread's tail past the cap |

Derived: `len()` (the number of bins), `binned` (how many values fell inside them).
Both implementations return this type: `measures.spread_histogram` / `mid_histogram` and
`sql_measures_spread_histogram.py` / `sql_measures_mid_histogram.py`, compared bin for bin.

### `DepthCurve` and `DepthCurveSide`

| field | type |
| --- | --- |
| `row` | `int` |
| `ts_ns` | `int` |
| `mid_usd` | `float` |
| `spread_usd` | `float` |
| `bid` | `<class 'datastudy.DepthCurveSide'>` |
| `ask` | `<class 'datastudy.DepthCurveSide'>` |

| field | type |
| --- | --- |
| `price_usd` | `F64` |
| `size_btc` | `F64` |
| `dist_usd` | `F64` |
| `cum_btc` | `F64` |

`dist_usd` is always positive. The chart negates the bid side so the curves straddle
the mid and the gap at zero is the spread — plotting the distances as they come puts
both sides on the right and loses that.

### `BookCadence`, `TradeCadence`

| field | type |
| --- | --- |
| `n` | `int` |
| `gap_median_ms` | `float` |
| `gap_p99_ms` | `float` |
| `gap_max_ms` | `float` |
| `share_within_1ms` | `float` |
| `share_at_100ms` | `float` |
| `share_at_101ms` | `float` |
| `step_median` | `float` |
| `step_mean` | `float` |
| `step_max` | `float` |
| `lag_median_ms` | `float` |
| `lag_p99_ms` | `float` |
| `retained_pct` | `float` |

| field | type |
| --- | --- |
| `n` | `int` |
| `gap_median_ms` | `float` |
| `gap_p99_ms` | `float` |
| `share_gap_le_1ms` | `float` |
| `lag_median_ms` | `float` |
| `lag_p99_ms` | `float` |
| `distinct_ts` | `int` |

## What the types do not do

- **They do not carry the file.** No type holds a path; reading is `load.py`'s job.
- **They do not validate the data.** `BookSnapshot` will happily hold a bid above its
  ask. Nothing here checks that levels are monotonic, that timestamps order, or that
  a snapshot is internally consistent — that is a gap, and the checks in
  [the four measures](index.md) do not cover it.
- **They do not express units to the checker.** `price_usd: float` is a `float` to
  mypy; the unit is in the name, not enforced by the type.
