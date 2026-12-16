# The worked example: five rows you can check in Excel

Two implementations agreeing proves nothing if they share a bug. So every measure is
also asserted against a handful of synthetic rows whose answers fit on this page —
five book snapshots and six trades, in `src/datastudy/fixture.py`.

**[fixture-book.csv](fixture-book.csv)** · **[fixture-trades.csv](fixture-trades.csv)** —
committed, open them in Excel or a spreadsheet of your choice.

## The book: five snapshots, one second apart, three levels per side

| 2022-10-01 00:00:00.000000000 | 100.00 | 1 | 99.90 | 2 | 99.80 | 3 | 100.40 | 0.5 | 100.50 | 0.5 | 100.60 | 1 |
| 2022-10-01 00:00:01.000000000 | 100.60 | 2 | 100.50 | 1 | 100.40 | 1 | 100.80 | 0.5 | 100.90 | 1 | 101.00 | 1 |
| 2022-10-01 00:00:02.000000000 | 100.20 | 1 | 100.10 | 1 | 100.00 | 1 | 100.60 | 0.5 | 100.70 | 1 | 100.80 | 1 |
| 2022-10-01 00:00:03.000000000 | 101.30 | 1 | 101.20 | 1 | 101.10 | 1 | 101.70 | 1 | 101.80 | 1 | 101.90 | 1 |
| 2022-10-01 00:00:04.000000000 | 101.50 | 1 | 101.40 | 1 | 101.30 | 1 | 102.30 | 1 | 102.40 | 1 | 102.50 | 1 |

The two derived columns, straight off the sheet (`spread = ask_0_price − bid_0_price`,
`mid = (bid_0_price + ask_0_price) / 2`):

| row | spread | mid |
| ---: | ---: | ---: |
| 0 | 0.40 | 100.20 |
| 1 | 0.20 | 100.70 |
| 2 | 0.40 | 100.40 |
| 3 | 0.40 | 101.50 |
| 4 | 0.80 | 101.90 |

Levels are ordered outwards from the touch, so index 0 is the best price on its side.

## The trades: six prints, one of them before the day

| # | utc | side | amount (BTC) | price (USD) | id |
| ---: | --- | --- | ---: | ---: | ---: |
| 0 | 2022-09-30 23:59:59.989000000 | buy | 9 | 100.00 | 0 |
| 1 | 2022-10-01 00:00:00.000000000 | sell | 0.1 | 100.00 | 1 |
| 2 | 2022-10-01 00:00:01.000000000 | sell | 0.2 | 100.10 | 2 |
| 3 | 2022-10-01 00:00:02.000000000 | buy | 0.3 | 100.20 | 3 |
| 4 | 2022-10-01 00:01:00.000000000 | buy | 0.5 | 100.30 | 4 |
| 5 | 2022-10-01 00:01:01.000000000 | buy | 0.5 | 100.40 | 5 |

Row 0 is stamped **2022-09-30 23:59:59.989** — the fixture's version of the nine rows
in the real file that cross the partition boundary. It must be **excluded**: if it
leaks into the minute bins the two minutes become three, and the maximum volume
becomes 10 BTC instead of 1.

## The four answers, worked by hand

**Spread and mid.** Spreads are `0.40, 0.20, 0.40, 0.40, 0.80` → median **0.40**,
mean **0.44**, p90 = `0.4 + 0.6 × 0.4` = **0.64**, p99 = `0.4 + 0.96 × 0.4` = **0.784**,
max **0.80**, and 4 of 5 are ≤ 0.5 (80 %). Mids are `100.20, 100.70, 100.40, 101.50,
101.90` → mean `504.70 / 5` = **100.94**.

**How far the mid moves in 1 s.** The five mids give four windows of one second:
`|100.70−100.20| = 0.50`, `|100.40−100.70| = 0.30`, `|101.50−100.40| = 1.10`,
`|101.90−101.50| = 0.40`. Sorted `0.30, 0.40, 0.50, 1.10` → median **0.45**,
p90 = `0.5 + 0.7 × 0.6` = **0.92**, p99 = `0.5 + 0.97 × 0.6` = **1.082**, worst
**1.10**, and 2 of 4 are ≥ 0.41 (**50 %**).

**Depth at row 0.** Mid 100.20. Bids are `100.00, 99.90, 99.80` with cumulative sizes
`1, 3, 6`; asks are `100.40, 100.50, 100.60` with cumulative sizes `0.5, 1, 2`.
Walking outwards to reach each target:

| target | bids: first level reaching it | distance | asks: first level reaching it | distance |
| ---: | --- | ---: | --- | ---: |
| 0.5 BTC | 100.00 (cum 1) | **0.20** | 100.40 (cum 0.5) | **0.20** |
| 1.0 BTC | 100.00 (cum 1) | **0.20** | 100.50 (cum 1) | **0.30** |
| 2.0 BTC | 99.90 (cum 3) | **0.30** | 100.60 (cum 2) | **0.40** |

**Per-minute volume.** Minute 0: `0.1 + 0.2 + 0.3` = **0.6 BTC** in 3 prints. Minute 1:
`0.5 + 0.5` = **1.0 BTC** in 2 prints. Two minutes, median **0.80**, mean **0.80**,
max **1.00**, busiest **00:01**, fewest prints **2**.

## Doing it in Excel

The book sheet is shaped so the walk is a single `SUM` down the ladder. With the CSV
as written (`A` = timestamp, `B` = utc, `C` = receipt_timestamp, `D` =
sequence_number, `E:F` = bid_0, `G:H` = bid_1, …):

```text
spread        = H2 - E2
mid           = (E2 + H2) / 2
bid cum (row 2, three levels)   = SUM(F$2:F2)      ' then = SUM(F$2:G2), = SUM(F$2:H2)
```

and the depth answer is the first level whose cumulative sum reaches the target —
which is a `MATCH(TRUE, cumsum >= target, 0)`, or just eyeballing the three numbers.

## Reproduce the files

```bash
python3 src/datastudy/fixture.py --csv docs/project/checks     # the two CSVs
python3 src/datastudy/fixture.py --parquet /tmp/fixture        # the same rows as parquet
```

The tests build exactly these rows through parquet (`fixture.write_parquet`), read
them back with `load.py`, and assert both the numpy and the SQL implementation
against the answers above — see [the four measures](index.md).
