# One day of BTC/USDT — a data study

**Binance BTC/USDT, 2022-10-01**, from Crypto Lake's free sample: **863,465
order-book snapshots** and **2,190,208 printed trades**. What this data is, what it
can support, and what it cannot.

![Depth curve: how much BTC is available at each distance from the mid](img/book-cumulative-depth.png)

*How much BTC you could trade at each distance from the mid, at one snapshot —
**12:00:00.048 UTC**, row 431,744. Bids are negated so the two sides straddle the
mid; the gap at zero is the spread. The arrows are where the cumulative size reaches
1 BTC. [The depth measure, chart first →](project/checks/depth.md)*

![Traded price and volume across the whole day, one minute per point](img/trades-day-view.png)

*The same day from the other side, in 1,440 minutes: the **top** panel is the
volume-weighted average price of each minute's prints, the **bottom** the BTC that
minute traded. [The trades table →](project/dataset-trades.md)*

## The 60-second version

A **market maker** posts two prices all day — *"I'll buy your BTC at 19,322"*, *"I'll
sell you BTC at 19,323"* — and earns the gap between them, the **spread**. The whole
question is where to put those two offers, and the only thing that decides it is what
the book and the tape actually look like at that moment.

On this day the spread is a **median 0.41 USD on a ~19,326 price**. The four numbers
that frame everything else:

- **The book is a 10 Hz sample of a much busier stream.** 98 % of the gaps between
  snapshots are 100.0 or 101.0 ms, and `sequence_number` advances a median of 22 per
  snapshot — the file keeps **2.9 %** of the ~29.5 M book events the exchange actually
  produced that day.
- **The trades are not on that grid at all.** 2.19 M prints, 52 % of the gaps between
  them ≤ 1 ms, and only 1.1 M distinct timestamps among 2.19 M rows.
- **The spread is 0.21 bps and the price moves over it constantly.** The mid moves
  further than the entire spread in **79 % of ten-second windows**; the worst minute
  fell 112 USD.
- **The first rows of the file are a warm-up burst.** Row 0 reads a 1.31 USD spread
  and a 247 ms vendor lag, against medians of 0.41 and 4.65. Quote the first row and
  you are quoting an outlier — the single easiest mistake to make in this file.

| | |
| --- | --- |
| Symbol / exchange / day | BTC-USDT, BINANCE, **2022-10-01** |
| Book snapshots | **863,465** — 20 levels per side, a fixed **10 Hz** grid |
| Trades | **2,190,208** prints — **165,625 BTC ≈ 3.2 bn USD** |
| Mid price | mean **19,325.8** USD (range 19,160.2 – 19,483.9) |
| Spread | median **0.41 USD** — **0.21 bps** of a 19,326 mid |

## Read on

- **[The spread, chart first](project/checks/spread.md)** — the gap between the best
  bid and the best ask, drawn at one instant and across the day.
- **[The depth curve, chart first](project/checks/depth.md)** — how far from the mid
  you must walk to fill 1 BTC.
- **[The dataset](project/dataset.md)** — the two tables, and what each one answers:
  [the book](project/dataset-book.md) says where liquidity *is*, [the trades](project/dataset-trades.md)
  say what actually *happened*.
- **[The four measures, checked](project/checks/index.md)** — the spread, the depth
  curve, how far the mid moves, and per-minute volume, each in Python and SQL with a
  test that says they agree.
- **[The venue](project/binance.md)** — About Binance and [the venue's rules](project/market-rules.md)
  behind the rows.

## What this data cannot support

The honest half of a data study. Each of these is a property of the file, checked
against it, and each closes off a class of question regardless of how the analysis is
written.

- **Nothing faster than 100 ms.** The book is a fixed 10 Hz grid, and the exchange's
  own `sequence_number` counter says ~22 events happened per snapshot — the file keeps
  2.9 % of them. Latency, queue position and sub-second reaction are **not measurable
  here at all**.
- **Receipt time is not exchange time.** Vendor lag is a median **4.65 ms** on the book
  and **5.09 ms** on the trades; on a book whose whole spread is 0.21 bps, 5 ms of lag
  is a decision that changes the answer, not a rounding detail.
- **The first rows are a warm-up burst.** Only **64 of 863,465 rows** exceed 30 ms of
  lag; any statistic quoted from the head of the file is an outlier that looks
  completely plausible.
- **The ladder is 20 levels wide, and sometimes that is not enough.** On **9.2 % of the
  day** it holds less than 2 BTC on one side, so the depth measure has no answer there:
  [the shallow ladder](project/checks/shallow-ladder.md).
- **Nine rows are stamped before the day.** Bin the day to the minute in SQL and you
  get **1,441** minutes in a one-day file.
- **The two tables share no clock.** The book is on a 100 ms grid, the trades are
  event-driven; the join has to be an asof — [worked through here](project/checks/mid-moves.md).
- **No queue, no fills, no fees, no identity.** No conclusion about profitability can
  come from this file.
- **One symbol, one venue, one day.** Nothing here supports a claim about a regime,
  another venue, or another period.

*Written by **Stephen Cryan** in about two working days, in collaboration with the
DeepSeek LLM — every number computed by script from the public sample and reproducible
from the committed code. [Open issues →](project/open-issues.md)*
