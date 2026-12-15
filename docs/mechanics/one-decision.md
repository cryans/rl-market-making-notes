# One decision, walked through

The shortest way in. One moment on the real day — 2022-10-01, **00:01:00 UTC** —
traced through the analysed repository's own code: the ladder the agent sees, the
four numbers it computes, the action it picks, the two orders it places, what
happens to them, and the reward it gets. Then the part that carries the most
weight: **how the position is built**, and what has to be true for that to be the
position.

Every number here is computed from the real parquet files by
[`tools/make_walkthrough.py`](#reproducing) — the repo's own `RLStrategy` with the
shipped Q-table (`model/ensemble_Qlearning_table.npy`), driven over a prefix of the
day at the author's own settings. Nothing is hand-built.

## 1. The ladder it is looking at

The top five levels of the last book the agent received (BTC):

| level | ask price | ask size | | bid price | bid size |
| ---: | ---: | ---: | --- | ---: | ---: |
| 0 | 19,413.84 | 0.0091 | | 19,412.31 | 0.0200 |
| 1 | 19,413.97 | 0.2903 | | 19,412.30 | 0.0576 |
| 2 | 19,414.01 | 0.7501 | | 19,412.29 | 3.1821 |
| 3 | 19,414.04 | 0.1112 | | 19,412.28 | 0.2527 |
| 4 | 19,414.09 | 1.7435 | | 19,412.17 | 0.0064 |

Mid **19,413.08**, spread **1.53 USD**. These are resting orders, not trades: the
book says where liquidity *is* ([the book table](../project/dataset-book.md)).

## 2. The four numbers, and the state they become

| feature | value it computed | bin | binning rule |
| --- | ---: | ---: | --- |
| inventory ratio | 0.505 | **4** | 8 bins + overflow, `[0, 1]` |
| book imbalance | −5.4e-05 | **4** | 10 bins over `[−1, 1]` |
| volatility | 1.32e-05 | **0** | 10 bins over `[0, 0.3]` |
| RSI | 51.55 | **4** | 10 bins over `[0, 100]` |

→ **state `(4, 4, 0, 4)`** — one of the 10,000 cells the Q-table has room for.

Two of the four cannot vary, so the state is in practice *(inventory bin × RSI
bin)*: book imbalance is computed from *prices* rather than sizes
([the volume bug](simulator.md#the-volume-bug-in-context)) and sits at −5e-05 all
day, and volatility is always bin 0 because the bin range is ~22,000× the real
value ([findings §2](../assessment/findings.md#volatility-bins)). With the shipped
tables, **71 of the 10,000 cells** were ever visited.

The inventory ratio is `(Q − Q_min)/(Q_max − Q_min)` — here
`(0.001 + 0.1) / 0.2 = 0.505` for a position of +0.001 BTC — and **Q is the
believed position**, which is what section 6 is about.

## 3. The action

The action space is 25 discrete pairs `(ask level, bid level)`, each level 0…4
into the ladder above. The Q-row the agent reads at that state is **all negative**
(max −5.8498, min −6.0154 — there is no profitable action in the table), and the
greedy action is **18 = (3, 3)**, which is what it took. (Exploration, ε = 0.01,
would have picked something else; this was the greedy branch.)

So it places, 0.001 BTC each:

- **SELL 0.001 at 19,414.04** — ask level 3, i.e. **behind** the touch (level 0 is
  the touch itself, at 19,413.84);
- **BUY 0.001 at 19,412.28** — bid level 3, likewise behind the touch.

It re-decides every 0.05 s; an order that has not filled after 0.05 s is cancelled.

## 4. What happened to them

About 0.09 s later a print reached the bid: **BUY 0.001 at 19,412.28**, labelled
**`"TRADE"`**. The reward the repo computes (`rl.py:297–324`) is

```
reward = size × (best_ask − price)      a buy filled below the ask
       = 0.001 × (19,413.84 − 19,412.28) = +0.001559
```

minus the centring penalty `100·|0.505 − 0.5|⁴ ≈ 6e-10` — and since the position
(0.002) is inside ±0.1, no breach penalty. **Reward +0.001559 USD**, i.e. about a
tenth of a cent, on 0.001 BTC.

And the position moved: the believed position went +0.001 → **+0.002 BTC**.

## 5. The same trace, five seconds later — when the book crosses you

At **00:01:05 UTC** the state was `(4, 4, 0, 3)` (RSI 41.3), the greedy action
**6 = (1, 1)**, so: SELL 0.001 at 19,413.08, BUY 0.001 at 19,411.70. The bid
filled — **BUY 0.001 at 19,411.70** — and this time the fill was labelled
**`"BOOK"`**, because the *book* moved down through it rather than a print
reaching it.

| | a `"TRADE"` fill (§4) | a `"BOOK"` fill (here) |
| --- | --- | --- |
| reward | **+0.001559** | **0** |
| counted into the position | **yes** | **no** |
| believed position before → after | +0.001 → +0.002 | +0.0020 → +0.0020 |
| real position | +0.002 | +0.0020 → +0.0030 |

That one label is the whole of the difference. `"BOOK"` fills are popped off
`ongoing_orders` and then dropped by the strategy's accounting
(`strategies/rl.py:297`: `if order_type == "LIMIT" and update.execute == "TRADE"`)
— no position change, no reward, no state update, no learning.

## 6. How the position is built — in the code's own terms

The position is **not in the data**. The book and the trades are the market; the
position is our agent's own accumulator. The code that maintains it is one branch
in the strategy's update loop, `strategies/rl.py:297–303`, quoted verbatim:

```python
if order_type == "LIMIT" and update.execute == "TRADE":
    if update.side == "buy":
        self.inventory += update.size
        reward = update.size * (best_ask - update.price)
    else:
        self.inventory -= update.size
        reward = update.size * (update.price - best_bid)
```

Three things follow from those six lines, and nothing else:

- **a fill counts only if its label is `"TRADE"`.** A `"BOOK"` fill (the book
  crossing our quote — `env.py:320–326`) fails the test and is dropped: no
  position change, no reward, no state update
  ([what makes a fill](simulator.md#the-fill-rules)).
- **the size added is `update.size`** — the order's full 0.001 BTC, whatever size
  the print that triggered it was.
- **it starts at `self.initial_position`** (`reset()`, `rl.py:427`) —
  `(max + min)/2 = 0`.

And that one number is read back in three places: the state feature
`inventory_ratio` (`rl.py:481`), the reward's centring penalty (`:306–317`) and
the ±0.1 breach check (`:319–323`). **Nothing else in the program keeps a
position.** The two baselines differ: `StoikovStrategy` applies the same
`execute == "TRADE"` test (`baselines.py:342`); `BestPosStrategy` counts every
fill (`baselines.py:136–139`), which is why its position is the real one.

**What the construction assumes**, in the order they matter:

1. **What a fill is** — the simulator's rule, not the data's: `"BOOK"` when the
   book crosses the quote (checked first), `"TRADE"` when a print reaches it,
   always at *our own* limit price, for the full size, with no queue and no
   partial fills ([the fill rules](simulator.md#the-fill-rules)).
2. **Which fills count** — only `"TRADE"`, per the branch above.
3. **Where it starts** — 0. (The notebook's `INITIAL_INVENTORIES` is a no-op:
   `initial_position` is assigned, `reset()` is never called again —
   [findings §4](../assessment/findings.md#initial-inventories))
4. **When** — at the fill's *receive* time (`MARKET_EVENT_DELAY`, 1 µs after the
   exchange's), in arrival order.
5. **Limits and the ratio** — ±0.1 BTC; `inventory_ratio = (Q − Q_min)/(Q_max − Q_min)`.
6. **What reads it** — state, penalty, breach check: one number, one reader.
7. **A quirk that can mislabel it** — a fill whose order is no longer in
   `ongoing_orders` leaves `order_type` at its previous value
   ([findings §9](../assessment/findings.md#order-type)).

By 00:02:44 the two positions have already parted: **believed +0.0010 BTC, real
−0.0090 BTC** — ten fills' worth, none of them counted.

## 7. What that costs over the day

The same construction, followed for the whole day, for the author's touch-quoting
rule with its limit logic reading the believed position (what the RL and Stoïkov
strategies do). **75.5 % of the day the real position is outside the ±0.1 BTC band
while the believed position reports it is inside**; the real one reaches
**+1.274 BTC** (12.7× the limit) while the believed one never leaves the band.

![Believed vs actual position over the day](../img/inventory-believed-vs-actual.png)

*Read the red line: it is the position the strategy actually holds; the dashed blue
line is what it believes. The green band is the ±0.1 BTC limit. The believed line
hugs the band all day; the real one leaves it after a few minutes and stays out.*

Measured over the whole day (`tools/measure_inventory.py`), for the two
touch-quoting policies and the Stoïkov one:

| | touch, real accounting | touch, believed accounting | Stoïkov (believed) |
| --- | ---: | ---: | ---: |
| fills | 318,405 | 317,655 | 2,661 |
| of which `"BOOK"` | 21,833 (6.9 %) | 21,786 (6.9 %) | 59 (2.2 %) |
| max \|believed − real\| | **1.061 BTC** | **1.186 BTC** | 0.011 BTC |
| real position range | −0.100 … +0.100 | **−0.176 … +1.274** | −0.037 … +0.031 |
| outside the band, believing inside | 0.8 % | **75.5 %** | 0.0 % |
| 8-bin state feature differs | 93.2 % | **96.4 %** | 7.3 % |

The invisible fills are also the adverse ones: mark-out at 1 s after the fill is
**−0.000171 USD for `"BOOK"`** against **−0.000034 for `"TRADE"`** (5× worse) —
6.9 % of the fills carrying **27 %** of the one-second mark-out cost.

**Scope.** The day-wide table is the author's BestPos and Stoïkov rules replayed
over the real day (validated fill-for-fill against the repo's own strategies); the
RL agent itself was traced on a prefix (the walkthrough above) rather than a full
day. The mechanism is identical — the rule is one line of code — but the RL's own
full-day numbers are still to be run.

## Reproducing

```bash
# from the repository root
python3 tools/fetch_repo.py      # the analysed repo (a dependency) -> deps/RL-Market-Making/
python3 tools/fetch_data.py      # the market data -> tools/data/
PY=python3

# the walkthrough (this page): 30,000-event prefix, ~3 s
PYTHONDONTWRITEBYTECODE=1 $PY tools/make_walkthrough.py --events 30000

# the whole day, three policies, ~3 min
PYTHONDONTWRITEBYTECODE=1 $PY tools/measure_inventory.py

# the figure, from tools/out/inventory_paths.npz
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc $PY tools/make_inventory_figures.py
```

`PYTHONDONTWRITEBYTECODE=1` is not optional: the analysed repository is read-only
and these scripts import its modules.

## Read next

- [The simulator](simulator.md) — the event loop and the fill rules the labels come from
- [Observation, action, reward](observation-action-reward.md) — the four features and the three reward branches
- [A fair comparison §2](../assessment/a-fair-comparison.md#blind-spot-measured) — the same blind spot, measured on a synthetic feed
