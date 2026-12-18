# 3. How far the mid moves over the spread

![How far the mid moves over 1 s, 10 s and 60 s](../../img/mid-moves.png)

*Left: the share of windows whose mid moved at most the distance on the x axis, for
horizons of 1 s, 10 s and 60 s; the dashed line is the day's median spread,
**0.41 USD**. Right: the same thing read the other way round — the share of windows
that moved further than the whole spread. The curves are `measures.mid_move_series`;
the percentages are the `measures.mid_moves` ones.*

**The question.** The spread is the entire business, so: how often does the mid move
further than the whole spread, over 1 s, 10 s and 60 s?

**Reading the chart.** A window is one snapshot and the first snapshot at or after
`t + h`, so the three curves hold slightly different numbers of them — 863,455 at
1 s, 863,365 at 10 s, 862,865 at 60 s, the tail of the day having nothing late enough
to compare against. The median window moves **0.29 USD** at 1 s, **1.17** at 10 s and
**3.40** at 60 s. Read each curve where it crosses the dashed line and you have the
right-hand panel: the mid moves further than the whole spread in **38.0 %** of
one-second windows, **79.3 %** of ten-second ones and **92.5 %** of minute-long ones.

✓ `test_mid_moves_sql_is_right` · ✓ `test_mid_moves_python_is_right` — [the check](#the-check)

## SQL

`src/datastudy/sql_measures_mid_moves.sql`

```sql
WITH m AS (SELECT timestamp AS ts, (bid_0_price + ask_0_price) / 2 AS mid
           FROM book ORDER BY ts),
     spread_ref AS (SELECT median(ask_0_price - bid_0_price) AS r FROM book)
SELECT count(*)                                                          AS windows,
       median(abs(b.mid - a.mid))                                        AS median,
       quantile_cont(abs(b.mid - a.mid), 0.90)                           AS p90,
       quantile_cont(abs(b.mid - a.mid), 0.99)                           AS p99,
       max(abs(b.mid - a.mid))                                           AS worst,
       100.0 * count(*) FILTER (abs(b.mid - a.mid) >= {ref}) / count(*) AS pct_ge_ref,
       {ref} AS ref
FROM m a
ASOF JOIN m b ON b.ts >= a.ts + CAST({seconds} AS BIGINT) * 1000000000
```

`sql_measures_mid_moves.py` formats `{seconds}` and `{ref}`, runs it, and hands the row to `MidMoves` — the threshold it reports is the one the query returned.

Neither placeholder is a number written into the query: `{seconds}` is the horizon the
caller asks for — **1, 10 and 60** for the three curves on this page, one run per
horizon — and `{ref}` is not a value at all but the scalar subquery
`(SELECT r FROM spread_ref)`, read off the book the run is holding.

The `CAST(... AS BIGINT)` is not decoration: `10 * 1000000000` overflows int32 in
DuckDB and the query fails.

The threshold is **derived, not declared**: `spread_ref` is the median spread of the same
book (`(SELECT r FROM spread_ref)` is what `{ref}` formats to), and the Python takes the
same median off `book.spread_usd`. So the percentage means *moved at least as far as the
spread* on whatever day the file holds — on this one 0.41 USD, on the fixture 0.40, with
no constant in the code to go stale.

## Python

`src/datastudy/measures.py`

```python
def mid_move_series(book: BookSeries, seconds: int) -> MidMoveSeries:
    """The mid's move over `seconds`, one entry per window — what `mid_moves` reduces.

    The horizon is an **asof** join: for each snapshot, the first snapshot at or after
    `t + seconds`. A snapshot with no later one inside the file is dropped, which is
    what the SQL's `ASOF JOIN` does too.
    """
    ts, mid = book.ts_ns, book.mid_usd
    j = np.searchsorted(ts, ts + np.int64(int(seconds) * 10**9), side="left")
    keep = j < ts.size
    return MidMoveSeries(horizon_s=int(seconds), ts_ns=ts[keep],
                         move_usd=np.abs(mid[j[keep]] - mid[keep]))


def mid_moves(book: BookSeries, seconds: int,
              threshold_usd: float | None = None) -> MidMoves:
    """How far the mid moves over `seconds`, and how often that beats the spread.

    A reduction of `mid_move_series`: the windows the chart draws are the windows this
    counts, so a plotted curve and a printed percentage cannot disagree.

    The threshold is the **median spread of the same book** — the reference "did it move
    further than the spread" is measured against — unless the caller passes one. It is
    derived, not declared: on another day the percentage would follow that day's spread
    rather than a number typed into this file.
    """
    move = mid_move_series(book, seconds).move_usd
    threshold = float(np.median(book.spread_usd)) if threshold_usd is None \
        else float(threshold_usd)

    return MidMoves(
        seconds=int(seconds),
        threshold_usd=threshold,
        windows=int(move.size),
        median_usd=float(np.median(move)),
        p90_usd=float(np.percentile(move, 90)),
        p99_usd=float(np.percentile(move, 99)),
        worst_usd=float(move.max()),
        pct_ge_threshold=float(100 * (move >= threshold).mean()),
    )
```

`searchsorted(side="left")` is the asof: the first index whose timestamp is ≥ the
target.

## The join is the hard part

The book is on a fixed 100 ms grid; the trades are event-driven, 52 % of the gaps
between prints ≤ 1 ms. Two things follow, and both bite:

- **The tables share no clock.** An equality join on `timestamp` silently drops most
  of the day.
- **The book itself is not one row per millisecond.** Snapshots are 100.0 ms apart,
  so *t* + 1 s lands on *t* + 10 rows — you want the first snapshot **at or after**
  the horizon, not one at an exact timestamp.

That is an **asof** join: `ASOF JOIN m b ON b.ts >= a.ts + horizon`. Both
implementations drop the snapshots near the end of the file that have no later
snapshot to compare against, and they drop the same ones.

## The answer on the real day

| horizon | median | p90 | p99 | worst | windows moving ≥ 0.41 USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 s | 0.29 | 1.17 | 4.19 | 36.11 | **38.0 %** |
| 10 s | 1.17 | 4.90 | 12.20 | 85.32 | **79.3 %** |
| 60 s | 3.40 | 11.69 | 25.60 | 112.05 | **92.5 %** |

## The check

Fixture mids are `[100.20, 100.70, 100.40, 101.50, 101.90]`, one second apart, so
over a 1 s horizon the four moves are `[0.50, 0.30, 1.10, 0.40]`: median **0.45**,
p90 **0.92**, p99 **1.082**, worst **1.10**, and **3 of 4** above the threshold (75.0 %)
— the threshold being *that book's own* median spread, 0.40 USD, the middle of
`[0.20, 0.40, 0.40, 0.40, 0.80]`.

- `test_mid_moves_sql_is_right`, `test_mid_moves_python_is_right` — both against
  those hand-computed numbers
- `test_python_and_sql_agree_on_the_real_sample[1|10|60]` — the two implementations
  against each other at all three horizons

The asof is also spelled out in four spreadsheet cells in
[the worked example](fixture.md) — `MATCH` for the last snapshot at or before the
target, plus one step, which is the same thing the `ASOF JOIN` and
`searchsorted(side="left")` do.
