# 3. The depth curve from 20 levels

**The question.** Not *what does the book look like* but **how far from the mid must
I go to fill a given size** — 0.5, 1.0 and 2.0 BTC, on each side.

## The definition matters more than the code

You **walk the book**: take price levels outwards from the touch until the
cumulative resting size reaches the target, and report the distance to that level.
That is a **step** function. Linear interpolation between levels gives a different
answer — my own first attempt at this page used interpolation and reported 0.62 USD
where the walk gives 0.60, and 1.06 where it gives 1.10. Both implementations here
use the walk.

## Python — `src/datastudy/measures.py`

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

## SQL — `src/datastudy/sql_measures.py`

The 20 levels are 40 columns, so the SQL unpivots them back into rows, cumulative-
sums with a window function, and takes the first level that reaches each target:

```sql
WITH r AS (SELECT * FROM book LIMIT 1 OFFSET 431744),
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
       min(CASE WHEN cum >= 0.5 THEN abs(price - (SELECT m FROM mid)) END) AS "d0",
       min(CASE WHEN cum >= 1.0 THEN abs(price - (SELECT m FROM mid)) END) AS "d1",
       min(CASE WHEN cum >= 2.0 THEN abs(price - (SELECT m FROM mid)) END) AS "d2"
FROM curve GROUP BY side ORDER BY side
```

The `COLUMNS('(bid|ask)_[0-9]+_size$')` pattern is a **regex**, not a LIKE: `*_size`
is compiled as a regex and fails on the `*`. And note `min(CASE WHEN cum >= target
…)` over an already-cumulative column — that is the walk, not an interpolation.

## The answer on the real day (row 431,744, 12:00:00.048 UTC)

| | bids | asks |
| --- | ---: | ---: |
| 0.5 BTC within | **0.44** USD | **0.98** USD |
| 1.0 BTC within | **0.60** USD | **0.99** USD |
| 2.0 BTC within | **0.72** USD | **1.10** USD |

## The check

Fixture row 0: mid 100.20; bid prices `[100.00, 99.90, 99.80]` with cumulative sizes
`[1.0, 3.0, 6.0]`; ask prices `[100.40, 100.50, 100.60]` with cumulative sizes
`[0.5, 1.0, 2.0]`.

- bids: 0.5 → level 0 → **0.20**; 1.0 → level 0 → **0.20**; 2.0 → level 1 → **0.30**
- asks: 0.5 → level 0 → **0.20**; 1.0 → level 1 → **0.30**; 2.0 → level 2 → **0.40**

`test_depth_python_is_right`, `test_depth_sql_is_right`, and the two agreement tests.
