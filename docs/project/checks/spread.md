# 1. The spread and the mid

![The spread and the mid at one moment in the book](../../img/spread-and-mid.png)

*Row 431,744 of [the book table](../dataset-book.md) — one snapshot of the ladder, and
the same row the depth chart draws — [the raw data](../rows.md). Best bid **19,311.71**,
best ask **19,312.60**: the spread is the gap between them, **0.89 USD**, and the mid is
halfway, **19,312.155**. The x axis is
**distance from the mid** in USD — the mid sits at 0 and the bid side runs negative, the
same convention as the depth chart. The faint ticks a level behind the touch are levels
1 — the ladder continues outwards from there. The three dashed spans are the day's own
spread as widths centred on the same mid — median **0.41**, mean **0.426** and p99
**1.36** USD, over all 863,465 snapshots — to read this row's gap against. The strip along
the bottom is the day: the eight numbers `measures.spread_and_mid` returns, which the SQL
below computes too. (The row worked through further down is a different snapshot — row
431,763, whose 0.41 USD spread sits on the median.)*

**The question.** Every snapshot has a best bid and a best ask. What is the
distribution of the spread and the mid over the day?

> **What a spread is.** The gap between the price you can sell at and the price you
> can buy at — *"the difference between the prices quoted … for an immediate sale
> (ask) and an immediate purchase (bid)"*, in
> [Wikipedia's *Bid–ask spread*](https://en.wikipedia.org/wiki/Bid%E2%80%93ask_spread)
> (retrieved 2026-12-17). On this day: a median **0.41 USD** on a **0.01 USD** tick —
> 0.21 bps of a 19,325.8 mid.

**Reading the chart.** The spread is one number for the whole book at one instant: the
distance between the best price a seller is quoting and the best price a buyer is
bidding. This row's is **0.89 USD**. The three dashed spans are the same number for the
day, on the same axis: median **0.41 USD** — the width half the snapshots sit at or
under — mean **0.426**, p99 **1.36**. The mean sitting that close to the median is the
shape of the distribution: a **0.01 USD** tick, 0.21 bps of a 19,325.8 mid, a thin tail
that reaches **15.62 USD**, and **59.5 %** of the 863,465 snapshots at 0.50 USD or less.
The mid, halfway between bid and ask, is the zero every other page measures from.

✓ `test_spread_and_mid_sql_is_right` · ✓ `test_spread_and_mid_python_is_right` — [the check](#the-check)

## SQL

`src/datastudy/sql_measures_spread_and_mid.sql`

```sql
SELECT count(*)                                                   AS snapshots,
       median(spread)                                             AS spread_median,
       avg(spread)                                                AS spread_mean,
       quantile_cont(spread, 0.90)                                AS spread_p90,
       quantile_cont(spread, 0.99)                                AS spread_p99,
       max(spread)                                                AS spread_max,
       100.0 * count(*) FILTER (spread <= 0.5) / count(*)         AS pct_le_half,
       avg(mid)                                                   AS mid_mean
FROM (SELECT (bid_0_price + ask_0_price) / 2 AS mid,
             ask_0_price - bid_0_price       AS spread
      FROM book)
```

`sql_measures_spread_and_mid.py` is the runner: it reads this file, runs it — there are no placeholders to fill — and hands the row to `SpreadAndMid`.

## Python

`src/datastudy/measures.py`

```python
def spread_and_mid(book: BookSeries) -> SpreadAndMid:
    """Spread and mid over the day's snapshots."""
    spread, mid = book.spread_usd, book.mid_usd
    return SpreadAndMid(
        snapshots=len(book),
        spread_median_usd=float(np.median(spread)),
        spread_mean_usd=float(spread.mean()),
        spread_p90_usd=float(np.percentile(spread, 90)),
        spread_p99_usd=float(np.percentile(spread, 99)),
        spread_max_usd=float(spread.max()),
        pct_le_half_usd=float(100 * (spread <= 0.5).mean()),
        mid_mean_usd=float(mid.mean()),
    )
```

`quantile_cont` and `np.percentile` both interpolate linearly at position
`(n − 1)·q`. That is an assumption, not a coincidence, and the test is what holds it.

## The distribution over the day

![The spread and the mid as histograms](../../img/spread-mid-histogram.png)

*Left: the spread of all 863,465 snapshots in 0.05 USD bins, on a log count — 40 bins up
to 2.00 USD, with the **1,020** snapshots past that counted instead of binned (the widest
is **15.62 USD**); the dashed lines are the median and p99. Right: the mid in 1.00 USD
bands — 324 of them, 19,160 to 19,483 — with the day's mean marked.*

**Reading it.** The spread is not one number over a day. The modal bin is **0.00–0.05
USD**, holding **207,076** snapshots — **24.0 %** of the file at four ticks or less, and
**177,022** of those at exactly one tick, 0.01 USD. Above it the bins thin out slowly,
which is why the median (0.41) sits well above the mode and the mean (0.426) barely above
the median. The mid is a different shape: it ranged **323.68 USD** over the day, 19,160.19
to 19,483.87, and the 324 bands say where the price spent its time.

✓ `test_the_histograms_python_are_right` · ✓ `test_the_histograms_sql_are_right` — [the check](#the-check)

### SQL

The spread is binned in **whole ticks** — `round(spread / 0.01)` first, then integer
division — because the day's prices sit on the 0.01 grid, and binning `spread / 0.05`
would put 0.15 USD on the wrong side of a boundary. Bin **-1** is the tail past the cap.

`src/datastudy/sql_measures_spread_histogram.sql`

```sql
SELECT CASE WHEN b < {bins} THEN b ELSE -1 END AS bin,
       count(*)                                AS n
FROM (SELECT CAST(round((ask_0_price - bid_0_price) / 0.01) AS BIGINT) // {bin_ticks} AS b
      FROM book)
GROUP BY 1 ORDER BY 1
```

The first query is `sql_measures_spread_histogram.py`'s: it formats `{bin_ticks}` and `{bins}`, runs it, and fills the empty bins with zeros on the way into `Histogram`.

Both are parameters, not grid sizes baked into the SQL: the call behind the picture is the
default one, `bin_ticks=5` (a 0.05 USD bin) and `bins = cap_ticks // bin_ticks = 200 // 5 = 40`
— 40 bins to 2.00 USD, everything past that in bin **-1**. Widen the bins and the query is
the same query with two other numbers formatted into it.

The mid is an average and not a quoted price, so it needs no grid — and the bands the
`GROUP BY` never returns (an hour with no snapshot in it) read as zero in the wrapper:

`src/datastudy/sql_measures_mid_histogram.sql`

```sql
SELECT CAST(floor((bid_0_price + ask_0_price) / 2 / {bin_usd}) AS BIGINT) AS band,
       count(*)                                                          AS n
FROM book
GROUP BY band ORDER BY band
```

`sql_measures_mid_histogram.py` formats `{bin_usd}` — **1.0** USD for the 324 bands quoted
above — and rebuilds the range from the lowest and highest band the query returned, since
`GROUP BY` says nothing about an empty one.

### Python

`src/datastudy/measures.py`

```python
def spread_histogram(book: BookSeries, bin_ticks: int = SPREAD_BIN_TICKS,
                     cap_ticks: int = SPREAD_CAP_TICKS) -> Histogram:
    """The shape of the spread: how many snapshots sit in each bin of the tick grid.

    Bins are whole ticks — `round(spread / 0.01)` first, then integer division — so the
    bin edge cannot land either side of a value the way `spread / 0.05` can: 0.15 USD is
    2.9999999999999996 bins of 0.05 and would fall in the bin below its own. The tail
    past `cap_ticks` is counted in `over` rather than binned.
    """
    ticks = np.rint(book.spread_usd / TICK_USD).astype(np.int64)
    bin_of = ticks // bin_ticks
    bins = cap_ticks // bin_ticks
    inside = bin_of < bins
    width_usd = bin_ticks * TICK_USD
    return Histogram(
        width_usd=width_usd,
        edges_usd=np.arange(bins + 1) * width_usd,
        counts=np.bincount(bin_of[inside], minlength=bins).astype(np.int64),
        over=int((~inside).sum()),
    )


def mid_histogram(book: BookSeries, bin_usd: float = MID_BIN_USD) -> Histogram:
    """The shape of the mid: how long the price spent in each `bin_usd` band.

    The bands start at the bottom of the lowest occupied one and end one past the top,
    so every snapshot is inside a bin and `over` is zero. The mid is an average and not
    a quoted price, so there is no tick grid to bin on.
    """
    band_of = np.floor(book.mid_usd / bin_usd).astype(np.int64)
    lo, hi = int(band_of.min()), int(band_of.max())
    return Histogram(
        width_usd=float(bin_usd),
        edges_usd=np.arange(lo, hi + 2) * bin_usd,
        counts=np.bincount(band_of - lo, minlength=hi - lo + 1).astype(np.int64),
        over=0,
    )
```

`np.bincount` and `count(*) … GROUP BY` are the same count: the test compares the two
histograms **bin for bin**, edges and tail included, on the fixture and on the whole day.

## One row, by hand

Row 431,763 — [raw data](../rows.md).

| | (USD) |
| --- | ---: |
| best bid — `bid_0_price` | 19,309.48 |
| best ask — `ask_0_price` | 19,309.89 |
| **spread** = ask − bid | **0.41** |
| **mid** = (bid + ask) / 2 | **19,309.685** |

The bid side of the same row, measured from the mid:

| level | bid price | USD from the mid | resting there |
| ---: | ---: | ---: | ---: |
| 0 | 19,309.48 | **0.205** | 0.00523 BTC |
| 1 | 19,309.12 | 0.565 | 0.20000 BTC |
| 2 | 19,308.99 | 0.695 | 0.05371 BTC |
| 3 | 19,308.95 | 0.735 | 0.12807 BTC |
| 4 | 19,308.94 | 0.745 | 0.05439 BTC |
| 5 | 19,308.93 | 0.755 | 0.02500 BTC |
| 6 | 19,308.41 | 1.275 | 0.05371 BTC |
| 7–19 | | | (remaining 13 rows omitted) |

The ask side of the same row, measured from the mid:

| level | ask price | USD from the mid | resting there |
| ---: | ---: | ---: | ---: |
| 0 | 19,309.89 | **0.205** | 0.02000 BTC |
| 1 | 19,310.19 | 0.505 | 0.15000 BTC |
| 2 | 19,310.49 | 0.805 | 0.00400 BTC |
| 3 | 19,310.50 | 0.815 | 0.10053 BTC |
| 4 | 19,310.64 | 0.955 | 0.12069 BTC |
| 5 | 19,310.68 | 0.995 | 0.04630 BTC |
| 6 | 19,310.85 | 1.165 | 0.01000 BTC |
| 7–19 | | | (remaining 13 rows omitted) |

These two numbers are one definition among several — a size-weighted mid, for one —
which is [an open issue](../open-issues.md).

## The answer on the real day

| | |
| --- | ---: |
| Snapshots | 863,465 |
| Spread median / mean | **0.41** / 0.426 |
| p90 / p99 / max | 0.88 / 1.36 / 15.62 |
| Spread ≤ 0.5 USD | 59.5 % |
| Mid mean | 19,325.8 |

## The check

The fixture is five snapshots whose spreads are `[0.40, 0.20, 0.40, 0.40, 0.80]`.
Worked by hand: median **0.40**, mean **0.44**, p90 **0.64** (0.4 + 0.6·0.4), p99
**0.784**, max **0.80**, mid mean **100.94**.

- `test_spread_and_mid_python_is_right` — the numpy result against those numbers
- `test_spread_and_mid_sql_is_right` — the DuckDB result against the same
- `test_python_and_sql_agree_on_the_fixture`, `…_real_sample` — the two against each
  other, and the real day's numbers against the published ones

And the two distributions, worked by hand on the same fixture: spreads `[0.40, 0.20, 0.40,
0.40, 0.80]` are ticks 40, 20, 40, 40, 80 — so in bins of five ticks, **1** in bin 4
(0.20–0.25), **3** in bin 8 (0.40–0.45), **1** in bin 16 (0.80–0.85), nothing past the cap;
mids `[100.20, 100.70, 100.40, 101.50, 101.90]` fall in bands 100 and 101, so **3** then
**2**.

- `test_the_histograms_python_are_right`, `test_the_histograms_sql_are_right` — the bins
  above, from numpy and from DuckDB
- `test_python_and_sql_agree_on_the_real_histograms` — the two implementations, bin for
  bin, edges and tail included, on the whole day
- `test_the_histograms_the_page_quotes` — the numbers under the histogram, asserted
