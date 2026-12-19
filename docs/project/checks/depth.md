# 2. The depth curve from 20 levels

![Depth curve: how much BTC is available at each distance from the mid](../../img/book-cumulative-depth.png)

*Distance from the [mid](spread.md) on x, cumulative BTC on y: how much you would
trade into moving outwards from the touch. Bids are negated, so the two sides straddle
the mid and the gap at zero is the spread. One snapshot of one row, taken at
**12:00:00.048 UTC** on 2022-10-01 — row 431,744, [the data](../rows.md); the two
arrows are where the cumulative size reaches 1 BTC.*

**The question.** Not *what does the book look like* but **based on current asks, what
do I need to do to fill an order for 1.0 BTC right now.**

**Note.** We assume you will take any price to fill the order immediately — a market
order, walked down the asks until the size is done.

**Reading the chart.** Find the size you need on the vertical axis, follow it across
to the curve and drop down to the horizontal one: that distance from the mid is the
answer. At this instant **1 BTC is 0.99 USD from the mid** on the ask side and
**0.60** on the bid — the ask ladder is the thinner of the two near the touch, so the
walk is longer. The 20 levels this file keeps span only **4.31 USD**, 0.02 % of a
19,312 price, so the curve stops there — and on 9.2 % of the day it stops before the
target.

✓ `test_depth_sql_is_right` · ✓ `test_depth_python_is_right` — [the check](#the-check)

## SQL

The 20 levels are 40 columns, so the SQL unpivots them back into rows, cumulative-
sums with a window function, and takes the first level that reaches each target:

`src/datastudy/sql_measures_depth_at_row.sql`

```sql
WITH r AS (SELECT * FROM book LIMIT 1 OFFSET {row}),
     mid AS (SELECT (bid_0_price + ask_0_price) / 2 AS m FROM r),
     sz AS (UNPIVOT r ON COLUMNS('(bid|ask)_[0-9]+_size$')  INTO NAME col VALUE size),
     px AS (UNPIVOT r ON COLUMNS('(bid|ask)_[0-9]+_price$') INTO NAME col VALUE price),
     lv AS (SELECT regexp_extract(col, '(bid|ask)_([0-9]+)_size', 1)  AS side,
                   CAST(regexp_extract(col, '(bid|ask)_([0-9]+)_size', 2)  AS INTEGER) AS lvl,
                   size FROM sz),
     lp AS (SELECT regexp_extract(col, '(bid|ask)_([0-9]+)_price', 1) AS side,
                   CAST(regexp_extract(col, '(bid|ask)_([0-9]+)_price', 2) AS INTEGER) AS lvl,
                   price FROM px),
     curve AS (SELECT lv.side, lv.lvl, lp.price,
                      sum(lv.size) OVER (PARTITION BY lv.side ORDER BY lv.lvl) AS cum
               FROM lv JOIN lp USING (side, lvl))
SELECT side,
       (SELECT m FROM mid) AS mid,
       min(CASE WHEN cum >= {t0} THEN abs(price - (SELECT m FROM mid)) END) AS "d0",
       min(CASE WHEN cum >= {t1} THEN abs(price - (SELECT m FROM mid)) END) AS "d1",
       min(CASE WHEN cum >= {t2} THEN abs(price - (SELECT m FROM mid)) END) AS "d2"
FROM curve GROUP BY side ORDER BY side
```

`sql_measures_depth_at_row.py` formats `{row}` and the three targets, runs it, and reads the row per side into `DepthAtRow`.

Neither the row nor the target is written into the query: **both are parameters**, and the
numbers on this page are the result of one call,
`sql_depth_at_row(con, 431744)` — the row it is asked about and `TARGETS_BTC`, the
module's default `(0.5, 1.0, 2.0)`, formatted into `{t0}`, `{t1}`, `{t2}`. The row is
itself derived rather than declared: 431,744 is what `measures.row_at(book, NOON_NS)`
returns for the first snapshot at or after noon, and it reaches the SQL as `{row}`. Ask
about another instant by formatting another row — nothing in the `.sql` changes.

The `COLUMNS('(bid|ask)_[0-9]+_size$')` pattern is a **regex**, not a LIKE: `*_size`
is compiled as a regex and fails on the `*`. And note `min(CASE WHEN cum >= target
…)` over an already-cumulative column — that is the walk, not an interpolation.

## Python

`src/datastudy/measures.py`

```python
def depth_at_row(snapshot: BookSnapshot, row: int = 0,
                 targets: tuple[float, ...] = TARGETS_BTC) -> DepthAtRow:
    """How far from the mid you must go to fill each target, walking the book.

    This is the **step** definition: the distance to the first price level at which
    the cumulative resting size reaches the target. Linear interpolation between
    levels gives a different — and wrong — answer for a book you walk, not average.
    """
    curve = depth_curve(snapshot, row)

    def distances(side: DepthCurveSide) -> tuple[float, ...]:
        return tuple(float(side.dist_usd[int(np.searchsorted(side.cum_btc, target))])
                     for target in targets)

    return DepthAtRow(row=row, mid_usd=curve.mid_usd, targets_btc=tuple(targets),
                      bid_usd=distances(curve.bid), ask_usd=distances(curve.ask))
```

## The walk, worked through

You **walk the book**: take the asks in turn until the size is done, and report how
far from the mid the last rung you touch sits.

The ask ladder, and what a 1 BTC market order takes from each rung — row 508,616,
[the data](../rows.md):

| level | ask price | USD from the mid | resting there | you take | cumulative taken |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 19,319.47 | 0.24 | 0.68681 BTC | **0.68681** | 0.68681 |
| 1 | 19,319.70 | 0.47 | 0.00057 BTC | **0.00057** | 0.68738 |
| 2 | 19,319.73 | **0.50** | 1.31262 BTC | **0.31262** | **1.00000** |

Three steps, and the measure's answer falls out of the third: **0.50 USD** from the
mid.

1. **Level 0** is the best ask, 0.24 USD above the mid, and it holds 0.68681 BTC. You
   take all of it — 0.69 BTC of the order is done and 0.31319 is still to fill.
2. **Level 1** holds **0.00057 BTC**. That is not a typo: a rung with half a
   thousandth of a coin on it. You take it, and it moves the cumulative from 0.68681
   to 0.68738 — a step so small you cannot see it on the chart.
3. **Level 2** holds 1.31262 BTC at 0.50 USD from the mid. You need 0.31262 of it, so
   this is the rung where the order finishes — and it is **the rung the measure
   reports**, because that is the first level whose cumulative size reaches the
   target. You leave 1.00000 BTC of it resting.

**What that costs.** The same three rungs in cash — `ask price × you take`, accumulated
down the table:

| level | ask price | USD from the mid | you take | total USD cost |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 19,319.47 | 0.24 | 0.68681 | 13,268.8052 |
| 1 | 19,319.70 | 0.47 | 0.00057 | 13,279.8174 |
| 2 | 19,319.73 | 0.50 | 0.31262 | **19,319.5514** |

*`you take` is BTC; the last column is USD, accumulated down the table.*

**What is the spread on this 1 BTC transaction?** The *quoted* spread is **0.48 USD**
(19,319.47 − 19,318.99) and it is the same for any size. What this order **pays** is
each rung's distance from the mid, weighted by the size taken there:

```text
Σ you take × USD from the mid = 0.1648344 + 0.0002679 + 0.1563100 = 0.3214123 USD
VWAP − mid                    = 19,319.5514 − 19,319.2300          = 0.3214123 USD
```

Both routes give the same number, because a fill's distance from the mid *is* its price
minus the mid. **0.3214123 USD** (0.17 bps) is the spread this trade pays.

Why weighted, and why from the mid:

- **From the mid, not from the touch.** The mid is the price both sides agree is fair,
  so it is the natural zero. A rung 0.24 USD from the mid costs 0.24 whatever the
  spread happens to be; measured from the best ask instead, the touch would read as
  free.
- **Weighted by size, because the order fills at three prices.** 0.68681 BTC at the
  touch, 0.00057 a rung out, 0.31262 two rungs out. One price would either ignore the
  walk or overstate it. The last rung carries **31 % of the size and 49 % of the
  cost** — which is why the answer is nearer 0.50 than 0.24.
- **One-sided.** You cross the asks only, so the cost is the distance paid over the
  mid, not twice it.

The **half-spread** — 0.24 USD, mid to best ask — is what a very small order pays. This
one pays 0.3214123: **34 % more**, the extra **0.0814 USD** being the price of its size.
If you meet *effective spread* in the literature, that is **2 × |price − mid|**, i.e.
**0.6428 USD** (0.33 bps) here — twice the number above, because a spread is two-sided
and a market order is not. Worth saying which convention you mean; on this page "what
the trade pays" is always the one-sided distance over the mid.

## The answer on the real day (row 431,744, 12:00:00.048 UTC)

Row 431,744, [as the file has it](../rows.md):

| | bids | asks |
| --- | ---: | ---: |
| 0.5 BTC within | **0.44** USD | **0.98** USD |
| 1.0 BTC within | **0.60** USD | **0.99** USD |
| 2.0 BTC within | **0.72** USD | **1.10** USD |

![The walk as a staircase, both sides](../../img/depth-walk-step.png)

*The same row, both sides, drawn from `measures.depth_curve` and
`measures.depth_at_row`. The dotted drop from each dot to the axis is the published
answer — where the walk stops; the arrow at that height is the target it was asked
for. Bids are negated so the two sides straddle the mid, and the gap at zero is the
spread. The three bid answers all sit inside 0.72 USD of the mid while the ask side
needs more than a dollar: the book is not symmetric at this instant.*

## The check

Fixture row 0: mid 100.20; bid prices `[100.00, 99.90, 99.80]` with cumulative sizes
`[1.0, 3.0, 6.0]`; ask prices `[100.40, 100.50, 100.60]` with cumulative sizes
`[0.5, 1.0, 2.0]`.

- bids: 0.5 → level 0 → **0.20**; 1.0 → level 0 → **0.20**; 2.0 → level 1 → **0.30**
- asks: 0.5 → level 0 → **0.20**; 1.0 → level 1 → **0.30**; 2.0 → level 2 → **0.40**

`test_depth_sql_is_right`, `test_depth_python_is_right`, and the two agreement tests.
The sweep above is pinned level by level in
`test_the_sweep_the_page_walks_through` (integration): the three rungs, the 0.00057 BTC
one, the exact 2.00000 total, and the bid side's 0.00161 BTC shortfall at 0.94 USD.
The same walk, on the same row, can be done in a spreadsheet — the three-row ladder
and the `INDEX`/`COUNTIF` that picks the level are in
[the worked example](fixture.md).

**The walk assumes the target is reachable**, and on 9.2 % of the day it is not: the
top 20 levels hold less than 2 BTC on one side, and `depth_at_row` raises
`IndexError` rather than answering. The count is `measures.ladder_coverage` — the
window runs out, not the market.
