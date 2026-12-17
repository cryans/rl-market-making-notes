# 5. The shallow ladder: where the 20 levels run out

**The question.** [Measure 3](depth.md) asks how far from the mid you must go to fill
0.5, 1.0 or 2.0 BTC. That assumes the file shows enough of the book to fill it. It
does not always: the `book` table carries **20 price levels per side**, and on **9.2 %
of the day those 20 levels hold less than 2 BTC**.

So this is not a fifth measure — the four measures are unchanged. It is the boundary
of the third one, counted.

## The claim, in numbers

| | |
| --- | ---: |
| Levels per side in the file | **20** |
| Snapshots | 863,465 |
| BTC in the thinner side's 20 levels, median | **3.77** |
| Distance from the mid to the furthest visible level, median | **1.65 USD** (0.85 bps) |

| target | snapshots whose thin side holds less | share of the day | what that side holds there |
| ---: | ---: | ---: | ---: |
| 0.5 BTC | 2,951 | **0.3 %** | 0.40 BTC |
| 1.0 BTC | 18,457 | **2.1 %** | 0.74 BTC |
| 2.0 BTC | 79,510 | **9.2 %** | 1.47 BTC |

![Where the ladder runs out](../../img/ladder-coverage.png)

The curve is the whole day: for each snapshot, the BTC resting in the thinner side's
20 levels, sorted. A target line is where the depth walk asks its question, and the
share of the day *left of* that line is what the table above counts. The walk is fine
on the 90.8 % of the day that sits to the right of the 2 BTC line. On the rest the
answer is not "0.72 USD" or "1.10 USD" — it is *not in the file*.

## Row 22 — the first snapshot that runs out

**2022-10-01 00:00:02.233999872 UTC** ([the row](../rows.md)), 2.2 seconds into the
day. Mid **19,422.15**,
spread **1.19 USD** against a median of 0.41 — the first minute is the warm-up burst
[the landing page](../../index.md) warns about.

Its 20 levels, both sides, walked outwards from the touch:

| level | bid price | size | cum | dist | ask price | size | cum | dist |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 19,421.55 | 0.377 | 0.377 | 0.60 | 19,422.74 | 0.004 | 0.004 | 0.60 |
| 1 | 19,421.38 | 0.024 | 0.401 | 0.76 | 19,423.14 | 0.061 | 0.065 | 0.99 |
| 2 | 19,421.23 | 0.264 | **0.665** | 0.92 | 19,423.24 | 0.007 | 0.071 | 1.10 |
| 3 | 19,421.22 | 0.812 | **1.478** | 0.92 | 19,423.31 | 0.001 | 0.073 | 1.17 |
| 4 | 19,421.14 | 0.006 | 1.484 | 1.01 | 19,423.48 | 0.007 | 0.079 | 1.33 |
| 5 | 19,421.00 | 0.010 | 1.494 | 1.15 | 19,423.65 | 0.068 | 0.147 | 1.51 |
| 6 | 19,420.98 | 0.013 | 1.507 | 1.17 | 19,423.81 | 0.014 | 0.161 | 1.67 |
| 7 | 19,420.91 | 0.007 | 1.514 | 1.24 | 19,423.85 | 0.180 | 0.341 | 1.70 |
| 8 | 19,420.61 | 0.005 | 1.519 | 1.53 | 19,423.86 | 0.257 | **0.599** | 1.72 |
| 9 | 19,420.01 | 0.735 | **2.254** | 2.14 | 19,424.19 | 0.065 | 0.664 | 2.04 |
| 10 | 19,420.00 | 1.062 | 3.316 | 2.15 | 19,424.20 | 0.027 | 0.691 | 2.06 |
| 11 | 19,419.74 | 0.010 | 3.326 | 2.40 | 19,424.45 | 0.100 | 0.791 | 2.31 |
| 12 | 19,419.69 | 1.586 | 4.912 | 2.46 | 19,424.63 | 0.100 | 0.891 | 2.49 |
| 13 | 19,419.56 | 0.040 | 4.952 | 2.58 | 19,424.67 | 0.001 | 0.891 | 2.52 |
| 14 | 19,419.54 | 0.007 | 4.958 | 2.60 | 19,424.68 | 0.007 | 0.898 | 2.53 |
| 15 | 19,419.47 | 0.010 | 4.968 | 2.67 | 19,424.72 | 0.206 | **1.104** | 2.58 |
| 16 | 19,419.42 | 0.010 | 4.978 | 2.73 | 19,424.73 | 0.118 | 1.222 | 2.58 |
| 17 | 19,419.38 | 0.026 | 5.004 | 2.76 | 19,424.78 | 0.006 | 1.228 | 2.63 |
| 18 | 19,419.19 | 0.012 | 5.016 | 2.96 | 19,424.85 | 0.345 | 1.573 | 2.70 |
| 19 | 19,419.18 | 0.100 | **5.116** | 2.97 | 19,424.98 | 0.024 | **1.597** | 2.83 |

Read the bold cells as the walk. Bids: 0.5 BTC is reached at level 2 (cum 0.665), 1.0
at level 3 (1.478), 2.0 at level 9 (2.254) — so `depth_at_row` answers **0.92, 0.92,
2.14 USD** for the bid side. Asks: 0.5 at level 8 (0.599), 1.0 at level 15 (1.104),
and then the ladder ends at **1.597 BTC** — 0.40 BTC short of the 2 BTC target, with
`depth_at_row` raising `IndexError` rather than answering.

![Row 22: the ladder ends before the target](../../img/ladder-row-22.png)

The red curve is that ask side: it passes the 0.5 and 1.0 BTC lines and stops below
the 2.0 line. The green is the bid side of the *same row*, which has 5.12 BTC in view
— the row is not a dead book, it is a book whose ask side thins out. The dotted curve
is the ask side of the published row 431,744, which reaches 4.57 BTC.

Two features of the row are worth noticing on their own. The **best ask holds 0.004
BTC** — dust at the touch — and the ask side needs 1.72 USD of distance to gather
0.5 BTC, where the bid side needs 0.92. A walk that returned a distance for 2 BTC
here would have had to invent one.

## Is the market thin, or is the window narrow?

Both, and only one of them is visible here.

- **The window is the same width either way.** Distance from the mid to the furthest
  visible level: median **1.65 USD** over all rows, and **1.65 USD** over the short
  rows — and the size resting at that furthest level is 0.0069 BTC either way. So the
  file is cut at the same place on a short row as on any other; it is what sits inside
  the cut that differs.
- **Inside the cut, a short row is genuinely thin.** The thinner side holds 0.40 / 0.74
  / 1.47 BTC on the rows that fail the 0.5 / 1.0 / 2.0 target, against **3.77 BTC**
  median across the day.
- **The short rows are not a corner of the day.** First minute: 38 of them, the first
  at row 22. By quarter of the day: **9 %, 8 %, 6 %, 12 %**.
- **What the file cannot say.** Whether the missing 0.62 BTC (the mean shortfall on the
  2 BTC rows) was there below the cut. A ladder that reaches 1.65 USD from the mid is
  not the book — BTC/USDT has depth beyond 0.85 bps — so the honest reading is that
  the top 20 levels are a **window**, not a market, and on these rows the target is
  outside it.

## What the code does on those rows

Nothing checks for it, and the two implementations do not fail the same way:

- **SQL** — `min(CASE WHEN cum >= target THEN … END)` returns `NULL` when no level
  reaches the target, and `float(None)` in `sql_measures.depth_at_row` raises
  `TypeError`.
- **numpy** — `depth_at_row` does `np.searchsorted(cum, target)` on the ladder. A
  target above the last cumulative value returns 20, one past the end, and
  `dist_usd[20]` raises `IndexError`. Row 22 is the first row that does.
- **The tests do not reach it.** The fixture's thinnest row holds exactly 2.0 BTC, so
  the 2 BTC walk lands on the last rung instead of past it, and the published row
  holds 4.57 BTC. Every depth test passes on a row where the question is answerable.

The docstring of `depth_at_row` now says this out loud; the code is unchanged, and
`ladder_coverage` is what counts the rows.

## How to check it

The numbers above come from one reduction of the per-snapshot totals, written twice.
In SQL:

```sql
WITH u AS (UNPIVOT (SELECT row_number() OVER ()            AS rn,
                           (bid_0_price + ask_0_price) / 2 AS mid,
                           bid_19_price                AS bid_last,
                           ask_19_price                AS ask_last,
                           COLUMNS('(bid|ask)_[0-9]+_size$')
                    FROM book)
           ON COLUMNS('(bid|ask)_[0-9]+_size$') INTO NAME col VALUE size),
     l AS (SELECT rn,
                  any_value(mid)                     AS mid,
                  any_value(bid_last)                AS bid_last,
                  any_value(ask_last)                AS ask_last,
                  sum(size) FILTER (col LIKE 'bid%') AS bid_total,
                  sum(size) FILTER (col LIKE 'ask%') AS ask_total
           FROM u GROUP BY rn),
     s AS (SELECT least(bid_total, ask_total)           AS thin_total,
                  least(mid - bid_last, ask_last - mid) AS window_usd
           FROM l),
     n AS (SELECT count(*)            AS snapshots,
                  median(thin_total)  AS med_all,
                  median(window_usd)  AS med_window
           FROM s)
SELECT CAST(g.target AS DOUBLE)                  AS target_btc,
       count(s.thin_total)                       AS rows_short,
       100.0 * count(s.thin_total) / n.snapshots AS pct_short,
       median(s.thin_total)                      AS thin_side_median_btc,
       n.snapshots                               AS snapshots,
       n.med_all                                 AS thin_side_median_all_btc,
       n.med_window                              AS window_median_usd
FROM (VALUES (0.5), (1.0), (2.0)) AS g(target)
CROSS JOIN n
LEFT JOIN s ON s.thin_total < g.target
GROUP BY g.target, n.snapshots, n.med_all, n.med_window
ORDER BY g.target
```

`sql_measures.ladder_coverage(con)` returns **the same `LadderCoverage`** from DuckDB
and answers **one row per target**, which is the shape the Python returns as three
tuples aligned with `targets_btc`. Both are the same three numbers per target — how
many snapshots are short, their share of the day, what the thin side holds — and the
two are compared unrounded, as the four measures are.

And in Python:

```python
from datastudy import load, measures

lad = load.ladder_series(BOOK)          # every level, both sides, per snapshot
cov = measures.ladder_coverage(lad)     # LadderCoverage

cov.levels_visible      # 20
cov.rows_short          # (2951, 18457, 79510)
cov.pct_short           # (0.34, 2.14, 9.21)
cov.thin_side_median_btc    # (0.40, 0.74, 1.47)
cov.thin_side_median_all_btc  # 3.77
cov.window_median_usd   # 1.65
```

The Python is a plain loop:
`min(bid_total_btc, ask_total_btc)` per snapshot, then count, share and median for each
target. Nothing is vectorised and nothing needs to be: 863,465 snapshots is a fifth of
a second.

Three ways to see it for yourself:

```bash
uv run python tools/make_ladder_figures.py     # prints the numbers, redraws both figures
uv run pytest -k shallow_ladder                # the numbers this page prints, asserted
uv run pytest -k ladder_coverage               # the two implementations against each other
```

Three tests hold the page's feet to the fire, in the two tiers the suite has:

- **`test_ladder_coverage_is_one_entry_per_target`** — unit, no download at all. Six
  snapshots built from literals, including one that runs out on the bid side and one on
  the ask side, and a target nothing comes up short of (the median there is `nan`, not
  a crash). It also asserts the shape: one entry per target, four fields aligned with
  `targets_btc`.
- **`test_the_shallow_ladder_the_page_quotes`** — integration. Every number in the
  tables above, on the real sample; an edit that moves one fails.
- **`test_ladder_coverage_python_and_sql_agree`** — integration. The same
  `LadderCoverage` out of both implementations — `assert_same` checks the type first,
  so the two must return the same shape — and the per-snapshot totals compared element
  by element, which pins the two queries to the same rows.

## What this is not

- **Not a claim that the market was empty.** It is a claim about the top 20 levels of
  one table.
- **Not a correction to any published number.** The depth answers on
  [the depth page](depth.md) are for row 431,744, which holds 6.54 BTC on the bid side
  and 4.57 on the ask side. They stand.
- **Not the end of the book.** A deeper ladder — more levels per side — or the
  incremental order stream would settle whether the missing BTC was there. This sample
  has neither: it keeps **2.9 %** of the exchange's book events and 20 levels of each
  snapshot, so the depth below the cut and the 100 ms between snapshots are both
  invisible.
