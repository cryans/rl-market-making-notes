# One day of BTC/USDT — a data study

**Binance BTC/USDT, 2022-10-01**, from Crypto Lake's free sample: **863,465
order-book snapshots** and **2,190,208 printed trades**. What this data is, what it
can support, and what it cannot.

> **How this was made — read this first**
>
> Written by **Stephen Cryan**, **2026-12-15/16 UTC**, in about **two working days**
> from a cold start on an unfamiliar dataset, **in collaboration with the DeepSeek
> LLM**
> under a harness that fetches the data, computes the numbers and draws the
> figures. The collaboration is part of the point: this is what one person with
> the right tooling gets to in two days on a dataset they have never seen.
>
> **What is verified, and how.** Every number on these pages is computed by
> script from the public sample and is reproducible from the committed code —
> all five figures regenerate **byte-identically**, and the headline measures are
> also given in SQL and checked against the Python
> ([the four measures](project/checks/index.md)). Where
> something could not be established, the text says so.
>
> **Scope: the data, and only the data.** This is a study of what is in the file
> and what can honestly be said from it. I have not formed a view on what a
> trading model should do with it and I am not offering one — that needs more
> than two days, and it is a different piece of work. The sample came to my
> attention through Arthur Cosson's public repository
> [`RL-Market-Making`](https://github.com/CossonArthur/RL-Market-Making), which
> reads this day; his project is untouched here, and he is on the panel these
> notes were written for. The data turned out to deserve the two days on its own.
> **Any error in these notes is mine.**

| | |
| --- | --- |
| Symbol / exchange / day | BTC-USDT, BINANCE, **2022-10-01** |
| Book snapshots | **863,465** — 20 levels per side, a fixed **10 Hz** grid |
| Trades | **2,190,208** prints — **165,625 BTC ≈ 3.2 bn USD** |
| Mid price | mean **19,325.8** USD (range 19,160.2 – 19,483.9) |
| Spread | median **0.41 USD** — **0.21 bps** of a 19,326 mid |
| Written by | **Stephen Cryan** — ~2 working days, in collaboration with the DeepSeek LLM |

## The 60-second version

A **market maker** posts two prices all day — *"I'll buy your BTC at 19,322"*,
*"I'll sell you BTC at 19,323"* — and earns the gap between them, the **spread**. The
whole question is where to put those two offers, and the only thing that decides it
is what the book and the tape actually look like at that moment.

On this day the spread is a **median 0.41 USD on a ~19,326 price**. The four numbers
that frame everything else:

- **The book is a 10 Hz sample of a much busier stream.** 98 % of the gaps between
  snapshots are 100.0 or 101.0 ms, and `sequence_number` advances a median of 22 per
  snapshot — so the file keeps **2.9 %** of the ~29.5 M book events the exchange
  actually produced that day.
- **The trades are not on that grid at all.** 2.19 M prints, 52 % of the gaps
  between them ≤ 1 ms, and only 1.1 M distinct timestamps among 2.19 M rows.
- **The spread is 0.21 bps and the price moves over it constantly.** The mid moves
  further than the entire spread in **79 % of ten-second windows**; the worst minute
  fell 112 USD.
- **The first rows of the file are a warm-up burst.** Row 0 reads a 1.31 USD spread
  and a 247 ms vendor lag, against medians of 0.41 and 4.65. Quote the first row and
  you are quoting an outlier — the single easiest mistake to make in this file.

## 1. The data

Two tables, and they answer different questions. The **book** says where liquidity
*is* — resting orders, sampled on a clock. The **trades** say what actually
*happened* — event-driven prints. Nothing else in the sample covers this symbol and
day ([The dataset](project/dataset.md)).

| Table | Rows | One row is | Detail |
| --- | ---: | --- | --- |
| **[`book`](project/dataset-book.md)** | 863,465 | the top **20 levels per side**, every **100 ms** | [The book table →](project/dataset-book.md) |
| **[`trades`](project/dataset-trades.md)** | 2,190,208 | **one executed trade** | [The trades table →](project/dataset-trades.md) |

### 1.1 The book

![Depth curve: how much BTC is available at each distance from the mid](img/book-cumulative-depth.png)

*Distance from the [mid](project/checks/spread.md) on x, cumulative BTC on y: how much
you would trade into moving outwards from the touch. One snapshot of one row, taken at
**12:00:00.048 UTC** on 2022-10-01 — row 431,744, [the data](project/rows.md).*

The question a quoter actually asks is not *what does the book look like* but **[fill
an order for 1 BTC using the published book](project/checks/depth.md)** — the chart
above:

| | bids | asks |
| --- | ---: | ---: |
| 0.5 BTC available within | **0.44 USD** of the mid | **0.98 USD** |
| 1.0 BTC within | **0.60 USD** | **0.99 USD** |
| 2.0 BTC within | **0.72 USD** | **1.10 USD** |

At that instant the whole 20-level book is only **4.31 USD tall** — 0.02 % of a
19,312 price — and the bid side is about twice as thick as the ask near the touch.
Over the day: **863,465 snapshots = 9.99 per second**, mid mean **19,325.8**, spread
median **0.41** (mean 0.426, p90 0.88, p99 1.36, max 15.62), **59.5 %** of snapshots
at a spread of 0.5 USD or less, top-level size median **0.014 BTC** per side.

The 20 levels, the first five rows of the file, and **the 10 Hz grid** that decides
what can be measured here at all: **[The book table →](project/dataset-book.md)**.

### 1.2 The trades

![Traded price and volume across the whole day, one minute per point](img/trades-day-view.png)

*The same day from the other side, in 1,440 minutes: the **top** panel is the
volume-weighted average price of each minute's prints, the **bottom** the BTC that
minute traded.*

**165,625 BTC ≈ 3.2 bn USD** over the day. The price opens at **19,424** and closes
at **19,311**, a −0.6 % day, inside a range of about 260 USD. The median minute
trades **96.5 BTC** and the busiest — **11:29 UTC, 1,175 BTC in 13,856 prints** — is
twelve times the median. The busiest hour is 05:00 (12,420 BTC), the quietest 21:00
(2,764). **Not one minute of the day is empty**: the fewest prints in any minute is
446.

The size distribution is the part that matters most and the average hides it: the
median print is **0.0100 BTC** while the mean is 0.076, because the top 5 % of prints
carry **55.2 %** of the volume and the top 1 % carry **23.6 %**. 84.9 % of prints are
≤ 0.1 BTC and carry 16.9 % of the volume.

The rows behind that chart, the full schema, and the code that reproduces every
number: **[The trades table →](project/dataset-trades.md)**.

## 2. What the day looks like at desk scale

The spread is the entire business, so the first thing to establish is how big it is
against how far the price moves.

| | |
| --- | ---: |
| Median spread | **0.41 USD** |
| As a fraction of the mid (19,326) | **0.21 bps** |
| Half the spread — what one passive fill earns relative to the mid | **0.10 bps** |
| Snapshots in a 1 s / 10 s mark-out | 10 / 100 |

Measured on the mid price across the day:

| move in the mid | median | p90 | p99 | worst | windows where it moves ≥ the 0.41 USD spread |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 s | 0.29 USD | 1.17 | 4.19 | 36.11 | **37.8 %** |
| 10 s | 1.17 | 4.90 | 12.20 | 85.32 | **79.2 %** |
| 60 s | 3.40 | 11.69 | 25.60 | 112.05 | **92.5 %** |

**The price moves further than the entire spread in four out of five ten-second
windows**, and the worst minute of the day fell **112 USD**, ending 11:29:44 UTC —
the same minute the tape was busiest. Per-tick mid volatility is **1.79e-5** (≈ 32 %
annualised); over 300 ticks the median is 1.37e-5.

Put a size on it. For a maker whose clip is 0.001 BTC (≈ 19 USD) and whose inventory
band is ±0.1 BTC (≈ ±1,940 USD), a passive fill captures about 0.0002 USD of
half-spread. A 10 USD adverse move while holding 0.1 BTC costs **1.00 USD** — about
**5,000** such fills, and at the fill rate this tape could plausibly give a
touch-quoter that is a long run of perfect trading. This is the arithmetic that
decides whether a quoting rule can work at all, and it is arithmetic on this data.

## 3. What this data cannot support

The honest half of a data study. Each of these is a property of the file, checked
against it, and each one closes off a class of question regardless of how the
analysis is written.

**Nothing faster than 100 ms.** The book is a fixed 10 Hz grid — 94.5 % of gaps at
100.0 ms, 5.5 % at 101.0 ms, 98 % within ±1 ms, max 300 ms — and the exchange's own
`sequence_number` counter says ~22 events happened per snapshot, ~29.5 M over the
day, of which the file keeps 2.9 %. So latency, queue position and sub-second
reaction are **not measurable here at all**. A 1 s mark-out is 10 snapshots.

**Receipt time is not exchange time, and the gap is material.** The vendor lag is a
median **4.65 ms** on the book and **5.09 ms** on the trades, p99 7.27 and 42 ms.
Both clocks are in the file, so the choice is yours — but on a book whose whole
spread is 0.21 bps, 5 ms of lag is a decision that changes the answer, not a rounding
detail.

**The first rows are a warm-up burst.** Row 0 reads a **1.31 USD** spread and a
**247 ms** lag against medians of 0.41 USD and 4.65 ms; over the first ten rows the
lag runs 629 → 62 ms. Only **64 of 863,465 rows** exceed 30 ms. Any statistic quoted
from the head of the file is an outlier, and it looks completely plausible.

**The ladder is 20 levels wide, and sometimes that is not enough.** A snapshot shows
the top 20 levels per side: a median **1.65 USD** from the mid (0.85 bps), holding a
median **3.77 BTC** on the thinner side. On **9.2 % of the day** that is less than
2 BTC, so the walk measure 3 makes has no answer there — the target is outside the
window, not beyond the market. Counted, with the rows:
[the shallow ladder](project/checks/shallow-ladder.md).

**Nine rows are stamped before the day.** They sit at `2022-09-30 23:59:59.989` —
the partition is cut on a slightly different clock than `timestamp`. Bin the day to
the minute without handling them and you get a minute that does not exist; do it in
SQL and you get **1,441** minutes in a one-day file.

**The two tables share no clock.** The book is on a 100 ms grid, the trades are
event-driven (52 % of inter-print gaps ≤ 1 ms; 1.1 M distinct timestamps for 2.19 M
prints). An equality join on `timestamp` silently drops most of the day; the join
has to be an asof — [worked through here](project/checks/mid-moves.md).

**No queue, no fills, no fees, no identity.** The file has prices and sizes. It does
not know where you are in the queue at a price, whether your order would have
traded, who traded, or what either side paid. A 0.0001 BTC print fills nothing by
itself — "it would fill my 0.001 BTC order" is an assumption you add. And there is
no fee anywhere in it: at 0.21 bps of whole spread, a 1 bp maker fee is five times
the entire edge before adverse selection. **No conclusion about profitability can
come from this file.**

**One symbol, one venue, one day.** 2022-10-01 on Binance only. The bucket holds
2022-10-02 and 10-03 for the same symbol, so a walk-forward split is one flag away —
but nothing here supports a claim about a regime, another venue, or another period.

## 4. What I would do next

1. **Pull 2022-10-02 and 10-03** and check every number above survives the day
   change — especially the 10 Hz grid, the lag distribution and the spread in bps.
2. **Join the book to the tape properly** (asof, behind the touch) and measure
   mark-out at 1 s and 10 s by distance from the mid. That is one pass over 863k
   snapshots and it is the measurement this data is actually good for.
3. **Quantify the 10 Hz sampling bias** against `sequence_number`: you can tell how
   many events each snapshot skipped, so you can bound what a faster sampler would
   have seen.
4. **Add `level_1` (713,858 rows, best bid/ask only)** as a cross-check: a different
   feed of the same day, and it should agree on the spread.

## How these notes were produced

Everything claimed here is measured on the downloaded data or checked by running
something:

- the day's statistics, the depth curve and the mid-move table come from one pass
  each over the two parquet files; the scripts print the numbers they plot
  (`tools/make_dataset_figures.py`, `make_book_figures.py`,
  `make_trades_figures.py`, `make_ladder_figures.py`);
- the four measures are implemented twice — numpy and DuckDB — and the two are
  asserted against each other and against a hand-computed fixture of five snapshots
  and six trades, committed as CSV
  ([the worked example](project/checks/fixture.md), `uv run pytest`,
  35 tests, [the four measures](project/checks/index.md));
- the calculation is typed: `src/datastudy/schema.py` defines the row, column and result
  types ([the types](project/checks/types.md)), `src/datastudy/load.py` is the only module
  that reads parquet, and `src/datastudy/measures.py` is pure functions over those types
  (`uv run mypy tools` is clean);
- the palette is checked against WCAG contrast rather than by eye
  (`tools/check_contrast.py`);
- the figures regenerate byte-identically from the committed scripts and the public
  sample.

What was **not** done: no cross-day, cross-venue or cross-symbol check; no
walk-forward split; no model of any kind. This is a study of one day of one file.

> **Provenance**
>
> The data is Crypto Lake's free sample, fetched from their public bucket at read
> time — git-ignored, never redistributed here. `docs/` (prose and figures) is
> CC BY 4.0; the scripts in `tools/` are MIT.

## Current state

- **These notes:** 16 pages in 5 navigation groups, 10 charts, built from `docs/` with
  `mkdocs build --strict`, and 35 tests passing (`uv run pytest`; 21 passed and 14 skipped
  before the sample is fetched).
- Two days of work, one dataset, no model.
