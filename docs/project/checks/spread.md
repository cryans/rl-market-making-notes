# 1. The spread and the mid

![The spread and the mid at one moment in the book](../../img/spread-and-mid.png)

*Row 460,405 of [the book table](../dataset-book.md) — one snapshot of the ladder,
[the raw data](../rows.md). Best bid **19,274.90**, best ask **19,275.45**: the spread is
the gap between them, **0.55 USD**, and the mid is halfway, **19,275.175**. The x axis is
**distance from the mid** in USD — the mid sits at 0 and the bid side runs negative, the
same convention as the depth chart. The faint ticks a level behind the touch are levels
1 — the ladder continues outwards from there. The four dashed spans are the day's own
spread as widths centred on the same mid — median **0.41**, mean **0.426**, p90 **0.88**
and p99 **1.36** USD, over all 863,465 snapshots — to read this row's gap against. The
strip along the bottom is the day: the eight numbers `measures.spread_and_mid` returns,
which the SQL below computes too. (The row worked through further down is a different
snapshot — row 431,763, whose 0.41 USD spread sits on the median.)*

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
bidding. This row's is **0.55 USD**. The four dashed spans are the same number for the
day, on the same axis: median **0.41 USD** — the width half the snapshots sit at or
under — mean **0.426**, p90 **0.88**, p99 **1.36**. The mean sitting that close to the
median is the shape of the distribution: a **0.01 USD** tick, 0.21 bps of a 19,325.8 mid,
**59.5 %** of the 863,465 snapshots at 0.50 USD or less, and a thin tail that reaches
**15.62 USD**. The mid, halfway between bid and ask, is the zero every other page
measures from.

✓ `test_spread_and_mid_sql_is_right` · ✓ `test_spread_and_mid_python_is_right` — [the check](#the-check)

## SQL — `src/datastudy/sql_measures.py`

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

## Python — `src/datastudy/measures.py`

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
