# RL-Market-Making — exploration notes

**A public repository by Arthur Cosson
([`CossonArthur`](https://github.com/CossonArthur) on GitHub), which we came
across on his LinkedIn page** — and an attempt to understand it. These are the
notes from that attempt: the data it runs on, the code, and what we found in it.

!!! note "What these notes are — and are not"
    **Work in progress.** They were written to show *how we approach a dataset and
    a codebase*: what we look at first, what we measure, and how we check it. They
    are not an audit of the author's project and not a judgement call on its value
    — an exposition, with the measurements left in so they can be checked.

    The repository is a third party's and was cloned read-only; nothing inside it
    was modified. Any error in these notes is ours.

| | |
| --- | --- |
| Repository | `https://github.com/CossonArthur/RL-Market-Making` — Arthur Cosson's public project, cloned read-only (**not** modified) |
| Also needs | the analysed repository itself — a dependency, fetched read-only and pinned at `55ee16d` (`python3 tools/fetch_repo.py`) |
| What it is | A **market-making simulator**: replay one day of real Binance BTC/USDT order-book data, let a robot quote prices all day, and learn by trial and error **how far from the mid price to put its two offers** |
| Code | ~1,800 lines of Python in 7 modules, 2 notebooks, 2 saved Q-tables |
| Status | Frozen at commit `55ee16d` (2024-07-02). No tests, no CI, no licence |
| These notes | Written 2026-12-15 UTC from a static read, the real market data, and targeted experiments. **Work in progress**, and not an audit |

*Paths in these notes are **relative to this repository's root**. Two inputs are
fetched, never committed: the market data (`python3 tools/fetch_data.py` → `tools/data/`)
and the analysed repository itself (`python3 tools/fetch_repo.py` → `deps/RL-Market-Making/`,
pinned at commit `55ee16d`).*

## The 60-second version

A **market maker** is the bureau de change at the airport: it posts two prices all
day — *"I'll buy your BTC at 19,322"*, *"I'll sell you BTC at 19,323"* — and earns
the gap between them, called the **spread**. The catch: if everyone sells to it,
it ends up holding a pile it bought while the price falls.

So the only real question is: **given how much BTC I'm holding and what the
market looks like right now, where should I put my two offers?**

The author answers it three ways and compares them: a **naive** rule (always at
the best bid and ask), a **textbook formula** (Avellaneda–Stoikov), and a
**robot that learns the rule itself** with Q-learning. The comparison turns out
to be the weak part of the project — see [§4](#4-what-actually-happened).

## 1. The data: one day of the Bitcoin market {#the-data}

Everything the robot ever sees comes from one day — **2022-10-01** — of the Binance
BTC/USDT market, downloaded from Crypto Lake's free sample (315 MB,
`tools/fetch_data.py`). It is two tables: the **book** (where liquidity *is*) and the
**trades** (what actually *happened*). [The dataset](project/the-dataset.md) is the
map of both.

### 1.1 The book

![Depth curve: how much BTC is available at each distance from the mid](img/book-cumulative-depth.png)

*Distance from the mid on x, cumulative BTC on y: the total resting size you would
trade into moving outwards from the touch. Row 431,744, 12:00:00.048 UTC.*

A row of the book is the whole visible book at one instant — twenty prices on the bid
side (what buyers offer), twenty on the ask side (what sellers ask), each with the BTC
resting at that price — and there is a new one every 100 ms.

The question a quoter actually asks is not *what does the book look like* but **how
much can I trade at each distance from the mid?** — which is the chart above:

| | bids | asks |
| --- | ---: | ---: |
| 0.5 BTC available within | **0.44 USD** of the mid | **0.98 USD** |
| 1.0 BTC within | **0.60 USD** | **0.99 USD** |
| 2.0 BTC within | **0.72 USD** | **1.10 USD** |

**The empty gap between the two curves at zero is the spread** — **0.89 USD** here,
**0.41 USD** at the day's median — and **that gap is the entire business**: a market
maker posts an offer on each side of it, trying to buy at the bid and sell at the ask,
and lives off the difference. Everything else in this repository is a rule about where
to put your own two offers.

863,465 rows for the day. The 20 price levels the curve is drawn from — the ladder, the
fields in the file, and the 10 Hz grid that decides what the robot can see:
**[The book table →](project/dataset-book.md)**.

### 1.2 The trades

![Traded price and volume across the whole day, one minute per point](img/trades-day-view.png)

*The same day from the other side, in 1,440 minutes: the **top** panel is the
volume-weighted average price of each minute's prints, the **bottom** the BTC that
minute traded.*

2,190,208 prints and **165,625 BTC ≈ 3.2 bn USD** over the day. The price opens at
**19,424** and closes at **19,311**, a −0.6 % day. The median minute trades 96.5 BTC
and the busiest — 11:29 UTC — **1,175 BTC**; no minute of the day is quiet, the fewest
prints in one is 446.

The rows this chart is made of, and the code that reproduces every number:
**[The trades table →](project/dataset-trades.md)**.

## 2. The problem: get paid the spread without getting run over

Two numbers set the scale. The order the robot places is **0.001 BTC** (about
19 USD) and it is allowed to hold **±0.1 BTC** (about ±1,940 USD).

| | |
| --- | --- |
| Earned when a passive order fills | roughly half the spread: `0.001 × 0.41/2` ≈ **0.0002 USD** |
| Earned when a bid *and* an ask both fill | ≈ **0.0004 USD** per round trip |
| Round trips needed to make 1 USD | **≈ 2,400** |
| Costs the author's simulator does not model | **fees** (the whole spread is 0.21 bps; a 1 bp maker fee is 5× the edge), queue position, and being picked off |

### "Run over": what it means, and what a bad minute costs

You are **run over** when the price goes *through* your resting quotes and keeps
going. The fill is not the spread — it is the beginning of a loss: you bought at
19,400 and the market is now at 19,390, so the BTC you are holding is worth less
than you paid for it, and you are still holding it. You earn a fifth of a cent
per fill and lose dollars when that happens, so one bad minute undoes a long run
of good ones.

Measured on the day, on the mid price:

| move in the mid | median | p90 | p99 | worst | windows where it moves ≥ the 0.41 USD spread |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 s | 0.29 USD | 1.17 | 4.19 | 36.11 | **38 %** |
| 10 s | 1.17 | 4.90 | 12.20 | 85.32 | **79 %** |
| 60 s | 3.40 | 11.69 | 25.60 | 112.05 | **92.5 %** |

**The price moves further than the entire spread in four out of five ten-second
windows.** A bad minute, concretely: you are at your 0.1 BTC limit and the mid
falls 10 USD over the next minute — the whole day's median 60-second move is 3.4
USD, the p90 is 11.7, and the worst fell **112 USD**, ending 11:29:44 UTC. The
position loses 0.1 × 10 = **1.00 USD**. That is **2,500 round trips** of edge at
0.0004 USD each — about **20 minutes** of perfect trading at the observed fill
rate.

Two risks produce it, and they are what every market maker manages:

- **Inventory risk.** Every fill leaves you holding BTC you did not want. Quote
  symmetrically while already long and you keep getting filled on the way down.
- **Adverse selection.** Passive orders fill fastest exactly when the price is
  about to move against you. A rule that ignores the state of the book is
  collecting pennies in front of a steamroller.

So the whole project reduces to one question: *how far from the mid price should
I quote, given my inventory and the state of the book?*

## 3. The approach: a formula, and a table that learns {#the-approach}

### The formula — Avellaneda–Stoikov

The textbook answer, from Marco Avellaneda and Sasha Stoikov, *"High-frequency
trading in a limit order book"*, Quantitative Finance 8(3), 2008 —
[**offline copy**](refs/avellaneda-stoikov-2008.pdf) ·
[online](https://people.orie.cornell.edu/sfs33/LimitOrderBook.pdf) ·
[DOI](https://doi.org/10.1080/14697680701381228). The paper every market-making
implementation starts from, and the one this repo implements in
`strategies/baselines.py`:

```text
reservation price   r_t = m_t − q · γ · σ² · (T − t)
optimal total spread  δ = γ · σ² · (T − t) + (2/γ) · ln(1 + γ/k)
your two quotes     bid = r_t − δ/2        ask = r_t + δ/2
```

The idea in one picture:

![Avellaneda–Stoikov: flat inventory quotes symmetrically around the mid; long inventory slides the whole pair down](img/stoikov-quotes.png)

Flat (`q = 0`), your bid and ask straddle the mid evenly. Hold BTC (`q > 0`) and
the **centre slides down** — the ask gets closer, so you are easier to sell to,
while the bid drops away, so you are harder to buy from. The pair moves; its width
`δ` does not.

In words: **quote around a centre that your [inventory](background/glossary.md#inventory)
has pulled you away from, and straddle it by a width that grows with volatility.**
The two knobs are γ, *your* risk aversion — a choice, nothing in the market tells
you its value — and k, how fast fills thin out as you quote further from the mid,
which is a measurable property of the market.

→ γ and k in detail, what the model assumes, and what it actually produces here:
**[The Avellaneda–Stoikov model](background/avellaneda-stoikov.md)**

The repo also has a **naive** baseline: always quote at the best bid and ask, and
stop quoting the side you are already full of. That is the honest benchmark.

### The other answer — let the machine learn it

Instead of writing the rule, the author lets a robot **play the game millions of
times and remember what worked**. Two tabular algorithms do that, differing by one
expression: **Q-learning** and **SARSA**.

The mechanism, in three sentences. Keep a table with one cell per
*(situation, action)* pair. Play: look at the situation, pick an action, see what
it earned, and nudge that cell toward "it was worth this much". After a few
million rounds the table *is* the strategy — to act, look up the row for your
situation and take the best column.

What the three ingredients are here:

| | |
| --- | --- |
| **Situation** (state) | four numbers, each binned into 10: inventory ratio, book imbalance, volatility, RSI → **10,000 possible cells** |
| **Action** | which of the **25** depth pairs to quote: "sell at the 2nd-best ask, buy at the 4th-best bid", etc. |
| **Reward** | a fill pays about the half-spread (`0.001 × 0.41 ≈ 0.0004` USD); an order that times out costs **−10**; being near your inventory limits costs more; breaching them costs **−1000** |

### In plain words: what it sees, what it does, how it is told

There is **no "buy, sell or hold"** here. This robot is a market maker: an action
is always *a pair of resting quotes*, and it never sends a market order.

- **What it sees.** Four numbers at the moment it decides — its own position as a
  fraction of its limits, the book's imbalance, volatility over the last 300
  snapshots, RSI — each snapped into a bucket, 10,000 situations in all. Two of
  the four never vary, so in practice it is *position bucket × RSI bucket*.
- **What it does.** It posts **two orders at once**: a **sell at the i-th best
  ask** and a **buy at the j-th best bid**, *i, j* = 0…4 → **25 quote pairs**, and
  the pair is "the action". Level 0 is the touch (the best bid/offer sitting there
  now); level 4 is four levels deeper. The size is always 0.001 BTC and the price
  is always a book price, so it cannot cross the spread and cannot choose a size.
  It cannot "do nothing" either: every 50 ms it re-posts, and a pair that has not
  filled is cancelled — for a **−10** reward.
- **How it acts.** `sim.place_order(ts, 0.001, "sell", price)`: the order goes
  into the simulator's action queue, and the simulator matches it against the book
  and the trade prints — a fill is labelled `"BOOK"` or `"TRADE"`
  ([the fill rules](mechanics/simulator.md#the-fill-rules)).
- **How it is told.** The fill comes back as a message the strategy reads on its
  next tick, beside the market data: which order, which price, and the label.
  That is what it learns from — [one decision, walked
  through](mechanics/one-decision.md) follows a single one, end to end.

So the 25 are **5 symmetric quotes** (both legs at the same depth) plus **20
tilts** (one leg nearer the touch, so one side is likelier to fill). "Further out"
is safer but slower; a tilt is the only thing that moves the position. The code
for all of it is on
[Observation, action, reward](mechanics/observation-action-reward.md).

### So what did it learn?

The saved table has **250,000 cells** (10,000 situations × 25 actions). Loading
it and counting: **only 71 situations were ever visited**, only 1,710 cells are
non-zero, and **not one learned value is positive** — the reward scale is
dominated by penalties, so the table records accumulated punishment rather than
profit. Two of the four situation inputs can never change anyway: "book
imbalance" is computed from *prices* instead of *sizes* (a `level[0]`/`level[1]`
typo) so it is a constant, and volatility's bin range is ~22,000× wider than real
volatility.

![Which of the 10,000 situations the agent ever found itself in](img/qtable-coverage.png)

## 4. What actually happened {#4-what-actually-happened}

Short version: the machinery is real and the **measuring instrument is not**. In
order of how much each changes the story:

1. **The number printed as "Mean PnL" is not PnL.** It is the average half-spread
   captured per fill — which is `size × spread / 2` ≈ 0.0002 USD whichever
   strategy you run. On the real day it reproduces the author's own 0.000239 from
   a different feed. The four strategies were therefore never really compared.
2. **Only 71 of 10,000 situations were ever learned**, and no value is positive —
   because two of the four inputs are frozen constants and the reward is 1,000×
   lopsided toward penalties.
3. **The Stoikov baseline quotes 15–60 USD from a mid in a book whose five levels
   span about 8 cents**, and fills zero times in my tests. Its γ and k came from a grid
   search that never updates `best_score`, so they are simply the last pair tried.
4. **The `"BOOK"` blind spot.** The agent only updates its inventory on trade-print
   fills. Against a moving book, up to **87.5 %** of the window was spent outside
   its own ±0.1 BTC limit while its books said it was inside (worst gap 0.495 BTC).
5. **The author's test run keeps training.** At their own settings the greedy
   action of every visited state changes mid-run; with the table frozen, none do.
6. **The naive baseline's inventory mean-reverts; the RL agents' does not** — the
   opposite of what the reward was designed to achieve, and of what the author
   reports.

The one thing the project gets genuinely right is the **simulator**: a real
discrete-event replay with separate exchange and receive timestamps, an event
queue and per-order latency — much of which the 10 Hz data makes moot anyway.

Where to read more, in order:

1. [Repository map](project/repository-map.md) — every file and what it does.
2. [The dataset](project/the-dataset.md) — what the data is, with charts.
3. [How it works](mechanics/simulator.md) — the simulator, then
   [observation/action/reward](mechanics/observation-action-reward.md),
   [training and results](mechanics/training-and-results.md), and
   [Q-table forensics](mechanics/qtable-forensics.md).
4. [Findings](assessment/findings.md) — eleven defects with `file:line` evidence,
   and [a fair comparison, actually run](assessment/a-fair-comparison.md) — the
   four strategies measured properly.
5. [Questions for the author](assessment/questions-for-the-author.md).

## How these notes were produced

Everything claimed here is quoted from the repository with a `file:line`
reference, measured on the real downloaded data, or checked by running something:

- the simulator's fill rules and the `levels=True` volume bug were reproduced by
  driving `environment/env.py` with a synthetic book
  ([The simulator](mechanics/simulator.md#what-i-verified-by-running-it));
- the "71 of 10,000 states" figure comes from loading the shipped `.npy` tables
  and counting ([Q-table forensics](mechanics/qtable-forensics.md));
- the real sample day was downloaded and measured
  ([Getting the data](project/getting-the-data.md)) — which corrected the spread
  and vendor-lag numbers these notes first took from a single printed event;
- the author's four strategies were run unmodified over a **synthetic** feed at
  BTC/USDT scale to measure what their own evaluation does not
  ([A fair comparison](assessment/a-fair-comparison.md)).

What was **not** done: the author's notebooks were not re-executed — that needs
the dependency set (`lakeapi`, `statsmodels`, `seaborn`) plus ~4.5 h of CPU.
Every number attributed to *their* training or testing is quoted from the
notebook's saved outputs and labelled *author-reported*; the numbers on the
dataset and comparison pages are my own measurements.

!!! note "Provenance"
    The cloned repository was treated as read-only: no local modifications
    (`git status` clean at `55ee16d`), and no file inside it was written to.
    Scratch work, experiments, the data and these notes live outside it.

## Current state

- **These notes:** 22 pages in 5 navigation groups, 14 charts and the cited paper —
  built from `docs/` with `mkdocs build`.
- The upstream repository is a public GitHub project; the notes quote short
  excerpts and line references for review purposes, and reproduce no figure from it.
