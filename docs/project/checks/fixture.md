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
in the real file that cross the partition boundary. It must be **excluded**: leak it
into the minute bins and the two minutes become three, the third holding 9 BTC in the
last minute of the previous day, and the maximum volume becomes **9.0** instead of
1.0 (clamping its timestamp to the day start instead is a different answer again:
minute 0 goes to 9.6 BTC).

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

All four measures can be repeated without Python. Every formula below was entered
into a workbook built from the two committed CSVs, filled down where it says so, and
evaluated by a spreadsheet engine; every number in the *reads* columns is what came
back. They are the same unrounded floats the code produces — `100.2 - 100.0` is
`0.20000000000000284` in binary, and this page rounds it to 0.20 like everywhere else.
(The one thing deliberately not used is a `SUM` down the ladder: the level columns
are not contiguous, see the column map.)

### The column map, first

The level columns come in **pairs, price then size**, which is where an off-by-one
column hides:

| sheet | A | B | C | D | E:F | G:H | I:J | K:L | M:N | O:P |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| book | timestamp | utc | receipt_timestamp | sequence_number | bid_0 | bid_1 | bid_2 | ask_0 | ask_1 | ask_2 |

The touch is `E` and `K`, **not** `H`. (The first version of this section had the
spread as `H2 - E2` — that is `bid_1_size − bid_0_price` = −98 — and the cumulative
sums running through `F`, `G`, `H`, which mixes a size with a price. The prices are
`E, G, I, K, M, O`; the sizes `F, H, J, L, N, P`.) Sheet row 2 is fixture row 0, row 6
is fixture row 4.

| sheet | A | B | C | D | E | F | G |
| --- | --- | --- | --- | --- | --- | --- | --- |
| trades | side | amount | price | id | timestamp | utc | receipt_timestamp |

`timestamp` is the nanosecond integer the parquet holds; `utc` is the same instant as
text, for reading. A sheet shows it as `1.66458E+18` — format the column with 0
decimals to see the digits. The arithmetic below is on the stored value, not the
display.

### 1. Spread and mid

Column `Q` holds the mid and column `W` the spread, one row per snapshot.

| cell | what it is | formula |
| --- | --- | --- |
| `Q2` | the mid — fill down through row 6 | `=(E2+K2)/2` |
| `W2` | the spread — fill down through row 6 | `=K2-E2` |

| cell | answer | formula | reads |
| --- | --- | --- | ---: |
| `R16` | spread median | `=MEDIAN($W$2:$W$6)` | 0.40 |
| `R17` | spread mean | `=AVERAGE($W$2:$W$6)` | 0.44 |
| `R18` | spread p90 | `=PERCENTILE($W$2:$W$6,0.9)` | 0.64 |
| `R19` | spread p99 | `=PERCENTILE($W$2:$W$6,0.99)` | 0.784 |
| `R20` | spread max | `=MAX($W$2:$W$6)` | 0.80 |
| `R21` | share of snapshots ≤ 0.5 USD | `=100*COUNTIF($W$2:$W$6,"<=0.5")/COUNT($W$2:$W$6)` | 80 |
| `R22` | mid mean | `=AVERAGE($Q$2:$Q$6)` | 100.94 |

`PERCENTILE` is the inclusive one (`PERCENTILE.INC`), which sorts by rank and
interpolates between the two neighbours — what `np.percentile` and DuckDB's
`quantile_cont` compute.

### 2. The asof: how far the mid moves in 1 s

This is the one worth doing in a sheet, because the join *is* the measure.
`searchsorted(side="left")` and `ASOF JOIN m b ON b.ts >= a.ts + horizon` both mean
*the first snapshot at or after t plus the horizon*. Four of the cells below spell
it out: `S` finds the last snapshot at or before the target, `T` steps one row forward
unless that snapshot is the target exactly, `U` reads the mid there and `V` takes the
difference.

| cell | what it is | formula |
| --- | --- | --- |
| `Q2` | the mid (from measure 2) — fill down through row 6 | `=(E2+K2)/2` |
| `R2` | the target: this snapshot's time plus 1 s, in ns — fill down through row 6 | `=A2+1000000000` |
| `S2` | last snapshot at or before the target — fill down through row 6 | `=MATCH(R2,$A$2:$A$6,1)` |
| `T2` | first snapshot at or after it — fill down through row 6 | `=S2+IF(INDEX($A$2:$A$6,S2)=R2,0,1)` |
| `U2` | the mid there, blank if there is none — fill down through row 6 | `=IF(T2>ROWS($A$2:$A$6),"",INDEX($Q$2:$Q$6,T2))` |
| `V2` | the move, in USD — fill down through row 6 | `=IF(U2="","",ABS(U2-Q2))` |

`V2:V6` then reads `0.50, 0.30, 1.10, 0.40` and **blank** in row 6 — four windows,
because the last snapshot has no snapshot a second after it, which is the same one
both implementations drop. `COUNT`, `MEDIAN`, `MAX` and `PERCENTILE` all skip that
blank, so it does not have to be filtered out again:

| cell | answer | formula | reads |
| --- | --- | --- | ---: |
| `R9` | windows | `=COUNT($V$2:$V$6)` | 4 |
| `R10` | median | `=MEDIAN($V$2:$V$6)` | 0.45 |
| `R11` | p90 | `=PERCENTILE($V$2:$V$6,0.9)` | 0.92 |
| `R12` | p99 | `=PERCENTILE($V$2:$V$6,0.99)` | 1.082 |
| `R13` | worst | `=MAX($V$2:$V$6)` | 1.10 |
| `R14` | share moving ≥ 0.41 USD | `=100*COUNTIF($V$2:$V$6,">=0.41")/COUNT($V$2:$V$6)` | 50 |

For the 10 s question, change the `1000000000` in `R2` to `10000000000`: the horizon
is that one cell.

Two things that will bite:

- **Do not build the lookup with `COUNTIF` and a timestamp.** `COUNTIF(range,
  "<"&R2)` turns the criterion into *text* first, and Excel converts a number to text
  with at most 15 significant digits — 1.66458E+18 — so the comparison is against a
  value near the target but not equal to it. `MATCH` compares the stored doubles and
  has no such step.
- **`MATCH(…,1)` returns the *last* of a tie where `searchsorted(side="left")`
  returns the first.** The real book file has no two snapshots sharing a timestamp —
  the smallest gap in the day is 98.999808 ms — so for this dataset the two agree, and
  the five fixture rows agree trivially.

### 3. The depth walk: three levels, no interpolation

The mid goes in `B8`:

| cell | what it is | formula |
| --- | --- | --- |
| `B8` | the mid at row 0 | `=(E2+K2)/2` |

Then copy the ladder out level by level into columns `A`–`G`. This block is **not**
filled down: each level reads a different *column* of the same row, and the columns
are not contiguous, so the cumulative size is written out (`=C11+H2`, not a `SUM`).

```text
      A        B          C           D           E           F          G
10  level  bid price   bid cum    bid dist   ask price    ask cum   ask dist
11      0       =E2        =F2   =$B$8-B11        =K2         =L2   =E11-$B$8
12      1       =G2     =C11+H2   =$B$8-B12        =M2      =F11+N2   =E12-$B$8
13      2       =I2     =C12+J2   =$B$8-B13        =O2      =F12+P2   =E13-$B$8
```

It must read bids `100.00 / 99.90 / 99.80` with cumulative sizes `1, 3, 6` and
distances `0.20, 0.30, 0.40`; asks `100.40 / 100.50 / 100.60` with cumulative sizes
`0.5, 1, 2` and distances `0.20, 0.30, 0.40`. A negative distance means the row is
not a book — bids above the mid, or asks below it. Nothing in `schema.py` checks that,
which is why it is worth a column.

Then type the three targets in `A16:A18` and ask which level reaches each. `COUNTIF`
counts the levels whose cumulative size is still *below* the target, and adding 1
gives the first level that reaches it — that is the step definition, so `INDEX` can
return the distance straight out:

| cell | answer | formula | reads |
| --- | --- | --- | ---: |
| `B16` | bid distance at 0.5 / 1.0 / 2.0 BTC — fill down through row 18 | `=INDEX($D$11:$D$13,COUNTIF($C$11:$C$13,"<"&A16)+1)` | 0.20, 0.20, 0.30 |
| `C16` | ask distance at the same targets — fill down through row 18 | `=INDEX($G$11:$G$13,COUNTIF($F$11:$F$13,"<"&A16)+1)` | 0.20, 0.30, 0.40 |

Interpolating between levels instead would answer **0.25** for the 2.0 BTC bid: 2.0
sits halfway between the level at cumulative size 1 (0.20 away) and the one at 3
(0.30 away), so 0.20 + ½ × 0.10. The asks happen to be unchanged here, because 0.5, 1
and 2 are exactly the three cumulative sizes; on the real day they do not coincide,
and [the depth page](depth.md) has the two numbers that move. The walk is the
definition, on the fixture as on the day.

**What the walk cannot answer.** If the target is larger than the total resting size
of the whole ladder, no level reaches it: `COUNTIF` returns the number of levels,
`INDEX` runs off the end of the block and the cell errors — `IFERROR(…,"beyond the
ladder")` is the honest answer. That is not hypothetical on the real day: the top 20
levels hold **less than 2 BTC on one side in 79,510 of the 863,465 snapshots**, so on
those rows the walk has no answer, and neither implementation has one either (numpy
raises `IndexError`, the SQL returns `NULL`). The published row, 431,744, is deep
enough on both sides, which is why the page can quote 0.44/0.60/0.72 and 0.98/0.99/1.10
for it. This is the largest thing the fixture does not exercise — counted, with the
rows worked through, here: **[the shallow ladder](shallow-ladder.md)**.

### 4. Per-minute volume

One helper marks the rows that belong to the day — the 23:59:59.989 print is outside
it — and one works out which minute of the day each print falls in.

| cell | what it is | formula |
| --- | --- | --- |
| `H2` | is this print inside 2022-10-01 UTC? — fill down through row 7 | `=AND(E2>=1664582400000000000,E2<1664668800000000000)` |
| `I2` | minute of the day, blank if outside it — fill down through row 7 | `=IF(H2,INT((E2-1664582400000000000)/60000000000),"")` |

Then one row per minute, the label built from the number so it cannot drift:

| cell | what it is | formula | reads |
| --- | --- | --- | ---: |
| `K11` | the minute as `HH:MM` — fill down through row 12 | `=TEXT(INT(L11/60),"00")&":"&TEXT(MOD(L11,60),"00")` | `00:00`, `00:01` |
| `M11` | BTC in that minute — fill down through row 12 | `=SUMIF($I$2:$I$7,L11,$B$2:$B$7)` | 0.60, 1.00 |
| `N11` | prints in that minute — fill down through row 12 | `=COUNTIF($I$2:$I$7,L11)` | 3, 2 |

Column `L` holds the minute number — `L11` = 0 and `L12` = 1 here, or every minute of
the day for the real file. The blank in `I2:I7` never matches `0` or `1`, so the
excluded print stays out: leak it in as a minute of its own and the table grows a
third row holding 9 BTC.

| cell | answer | formula | reads |
| --- | --- | --- | ---: |
| `M14` | minutes with any prints | `=COUNTIF($M$11:$M$12,">0")` | 2 |
| `M15` | volume median | `=MEDIAN($M$11:$M$12)` | 0.80 |
| `M16` | volume mean | `=AVERAGE($M$11:$M$12)` | 0.80 |
| `M17` | volume max | `=MAX($M$11:$M$12)` | 1.00 |
| `M18` | fewest prints | `=MIN($N$11:$N$12)` | 2 |
| `M19` | busiest minute | `=INDEX($K$11:$K$12,MATCH(MAX($M$11:$M$12),$M$11:$M$12,0))` | `00:01` |

The measure takes its median and mean over the minutes that have prints, which is why
`M14` counts them first: a `SUMIF` over all 1,440 minutes of the real day would drag
the median down with minutes that never traded. (On this day every minute trades, so
the distinction does not move the number.)

### What the sheet is not for

- **Nanoseconds are near the edge of what a spreadsheet can hold.** Excel stores
  numbers as doubles, and at 1.66 × 10¹⁸ the spacing between representable values is
  256 ns. Every timestamp in the two real files is already a multiple of 256, so it is
  held exactly; the one row here that is not is the trade stamped `23:59:59.989`,
  which a sheet reads 64 ns low, and it is excluded from the minute bins anyway. No
  two rows of the day are closer than 98.999808 ms, so no asof answer can turn on it.
- **The day does not fit.** The book file is 863,465 rows and fits in a sheet
  (1,048,576 is the limit); the trades file is 2,190,208 rows and does not. The real
  ladder is 20 levels a side — 44 columns rather than the 16 here — so the walk block
  above becomes 20 rows. The five rows are what a spreadsheet is good for; the day is
  what the two implementations are for.

## Reproduce the files

```bash
python3 src/datastudy/fixture.py --csv docs/project/checks     # the two CSVs
python3 src/datastudy/fixture.py --parquet /tmp/fixture        # the same rows as parquet
```

The tests build exactly these rows through parquet (`fixture.write_parquet`), read
them back with `load.py`, and assert both the numpy and the SQL implementation
against the answers above — see [the four measures](index.md).
