# Observation, action, reward

The RL formulation. This is the part the README describes, and the part where the
README and the code disagree most.

## Observation — four features, ten bins each

`RLStrategy.get_state()` (`strategies/rl.py:478–495`) reads four numbers off the
world and returns them raw; `state_to_index()` (`:443`) then discretises each
into a bin index.

| Feature | Code | Computed from | Bin range | Real-world values on the sample day |
| --- | --- | --- | --- | --- |
| inventory ratio | `utils/features.py:7` | `(Q − Q_min) / (Q_max − Q_min)` | 8 bins + 2 overflow, `[0, 1]` | 0…1 depending on position |
| book imbalance | `utils/features.py:61` | `(Σ bids − Σ asks) / (Σ bids + Σ asks)` | 10 bins over `[-1, 1]` | **constant −3.8e-5** — see below |
| volatility | `utils/features.py:14` | `std` of the last 300 relative mid-price changes | 10 bins over `[0, 0.3]` | ~1e-4, i.e. always bin 0 |
| RSI | `utils/features.py:29` | RSI over the last 300 mids, EMA-smoothed | 10 bins over `[0, 100]` | the full 0–100 range |

Three implementation notes:

- **The inventory ratio formula in the README is wrong**, and the code is right.
  The README writes the denominator as `Q_max + Q_min`, which for this
  project's symmetric limits (±0.1) is exactly zero. `features.py:7–11` divides by
  `Q_max − Q_min` and guards the zero case.
- **`volatility` and `RSI` return a neutral default until they have enough
  history**: `0` and `50` respectively when fewer than `n+1` prices are available
  (`:23`, `:38`). Since `price_history` only grows on book events, the first 300
  book snapshots of a run are spent with both features pinned at their defaults.
- **Book imbalance is dead, and the reason is upstream.** The agent computes it
  from `asks_volume` / `bids_volume`, which `update_best_positions(levels=True)`
  actually fills with *prices* — a bug confirmed by experiment in
  [The simulator](simulator.md#the-volume-bug-in-context). The result is a feature
  that cannot vary, which is visible in the trained tables.

The README also shows a `spread` feature. `get_state` computes it (`:485`) but the
`state_space` entry is commented out (`:154`) and it is not returned — a fifth
feature that was tried and removed.

## Action — how deep to quote on each side

`RLStrategy.__init__` builds the action table (`:140–149`):

```python
self.action_dict = {i: x for (i, x) in enumerate(
    [(i, j) for i in range(order_book_depth) for j in range(order_book_depth)])}
```

so action id = `ask_level * depth + bid_level`, and each action means: *place a
sell at ask level L and a buy at bid level B*, where level 0 is the touch.
`place_order` (`:164–191`) does exactly that:

```python
ask_order = sim.place_order(receive_ts, self.trade_size, "sell", asks_price[ask_level])
bid_order = sim.place_order(receive_ts, self.trade_size, "buy",  bids_price[bid_level])
```

With the notebook's `ORDER_BOOK_DEPTH = 5` that is 25 actions, 0…24. Action 0 is
`(0, 0)` — quote the touch on both sides, i.e. the naive baseline; action 24 is
`(4, 4)` — deepest on both sides. The saved Q-tables are `(10, 10, 10, 10, 25)`,
confirming depth 5 was the configuration actually trained. (The code default is
4, which would give 16 actions and would not match the tables on disk.)

**The 25 on a real ladder.** Priced on the book the agent actually saw at
00:01:01 UTC on 2022-10-01 (asks 19,413.84 → 19,414.09, bids 19,412.31 →
19,412.17) — every action is one sell, one buy, 0.001 BTC each, at the book's own
price on each rung:

| id | (ask, bid) | SELL 0.001 at | BUY 0.001 at | family |
| ---: | --- | ---: | ---: | --- |
| 0 | (0, 0) | 19,413.84 | 19,412.31 | **symmetric — at the touch** |
| 1 | (0, 1) | 19,413.84 | 19,412.30 | ask nearer |
| 2 | (0, 2) | 19,413.84 | 19,412.29 | ask nearer |
| 3 | (0, 3) | 19,413.84 | 19,412.28 | ask nearer |
| 4 | (0, 4) | 19,413.84 | 19,412.17 | ask nearer |
| 5 | (1, 0) | 19,413.97 | 19,412.31 | bid nearer |
| 6 | (1, 1) | 19,413.97 | 19,412.30 | **symmetric** |
| 7 | (1, 2) | 19,413.97 | 19,412.29 | ask nearer |
| 8 | (1, 3) | 19,413.97 | 19,412.28 | ask nearer |
| 9 | (1, 4) | 19,413.97 | 19,412.17 | ask nearer |
| 10 | (2, 0) | 19,414.01 | 19,412.31 | bid nearer |
| 11 | (2, 1) | 19,414.01 | 19,412.30 | bid nearer |
| 12 | (2, 2) | 19,414.01 | 19,412.29 | **symmetric** |
| 13 | (2, 3) | 19,414.01 | 19,412.28 | ask nearer |
| 14 | (2, 4) | 19,414.01 | 19,412.17 | ask nearer |
| 15 | (3, 0) | 19,414.04 | 19,412.31 | bid nearer |
| 16 | (3, 1) | 19,414.04 | 19,412.30 | bid nearer |
| 17 | (3, 2) | 19,414.04 | 19,412.29 | bid nearer |
| **18** | **(3, 3)** | **19,414.04** | **19,412.28** | **symmetric — what the agent chose** |
| 19 | (3, 4) | 19,414.04 | 19,412.17 | ask nearer |
| 20 | (4, 0) | 19,414.09 | 19,412.31 | bid nearer |
| 21 | (4, 1) | 19,414.09 | 19,412.30 | bid nearer |
| 22 | (4, 2) | 19,414.09 | 19,412.29 | bid nearer |
| 23 | (4, 3) | 19,414.09 | 19,412.28 | bid nearer |
| 24 | (4, 4) | 19,414.09 | 19,412.17 | symmetric, deepest |

**The rungs are not a regular grid.** They are the price levels that hold resting
orders: at this moment the ask rungs were 13, 4, 3 and 5 cents apart. Across the
day the gap between consecutive levels has a **median of 5 cents** — 24 % are
exactly one tick, 28 % are 2–5 cents, 36 % are 6–20 cents, 12 % are 21–100 cents,
and level 0 → level 19 spans a median **1.7 USD** (19 consecutive ticks would be
0.19 USD). The tick itself is 0.01 USD: every price in the file is on a whole
cent. So **"one rung deeper" is not a fixed USD distance** — the RL's price grid
is the book's own ladder, while the Stoïkov baseline quotes on a different grid
entirely (`np.round(mid ± δ/2, 1)` in USD), which need not be an occupied level at
all. Why the levels are the occupied prices rather than a fixed ladder, and what
the rare multi-dollar gaps are, are
[open questions](../assessment/open-questions.md#q1-levels).

**The action space can only be passive.** There is no "cross the spread" action
and no size choice: every quote is at a book level on its own side, always
`TRADE_SIZE = 0.001` BTC. The interesting asymmetry in this project — that a
crossing order fills at the book price while a resting order fills at its own
price — is therefore unreachable from the learned policy. The only way an
`RLStrategy` order ever becomes aggressive is if the book moves *through* it
between placement and execution.

**Quoting is throttled by an empty book.** `run()` re-quotes only when
`receive_ts - prev_time >= self.delay` **and** `len(self.ongoing_orders) == 0`
(`:350`). So the agent holds at most one bid and one ask, waits for both to
resolve, and never quotes again while either is open. With
`delay = hold_time = 0.05 s`, a pair that does not fill within 50 ms is cancelled
and only then is a new pair placed — a hard 50 ms cadence.

That cadence is also, quietly, the thing that makes the cancellation penalty fire
on schedule: see the reward below.

**The 25, collapsed.** Read as a decision rather than as an index, the pair
`(ask level, bid level)` has two axes: **depth** (how far out both legs sit) and
**skew** (which leg is nearer the touch). That splits the 25 into **5 symmetric
quotes** (`ask level == bid level`) and **20 tilts** — 10 leaning on the bid, 10 on
the ask — and a tilt is the only thing that moves the position, because both legs
are always the same size. There is **no "hold"**: placement is unconditional, and
an unfilled pair is cancelled for −10. There is also no "buy" or "sell" action —
the agent never chooses a direction, it chooses where to rest two quotes and the
market decides which one gets hit.

**A note on the clock.** The book updates every 100 ms and the agent decides every
50 ms, so it looks at the *same* book twice; the 300-mid lookback behind
volatility and RSI is therefore ~30 s of wall-clock. See
[what this assumes](../assessment/assumptions-and-open-issues.md#the-data).

## Reward — three branches {#reward-branches}

The whole reward lives inside the update loop of `run()`
(`strategies/rl.py:289–345` and `:356–382`). Every branch is quoted verbatim
below.

**A fill** — only when `order_type == "LIMIT"` *and* `update.execute == "TRADE"`:

```python
if update.side == "buy":
    self.inventory += update.size
    reward = update.size * (best_ask - update.price)
else:
    self.inventory -= update.size
    reward = update.size * (update.price - best_bid)

reward -= 1e2 * abs(inventory_ratio(self.inventory, self.min_position, self.max_position) - 0.5) ** 4

if self.inventory < self.min_position or self.inventory > self.max_position:
    reward = -1e3
```

**A cancellation** for age — the order is cancelled when
`order.place_ts < receive_ts - self.hold_time`:

```python
reward = -10 * self.hold_time / self.delay
```

which with `hold_time = min(delay*5, 5e-2)` and `delay = 5e-2` is exactly
**−10** every time.

**Everything else** — a `"BOOK"` fill, an order that fills after being cancelled,
an order that never fills — produces no reward and no learning step at all.

Read that again, because it is the crux of the project: the agent is trained on
two events only, *my passive order printed* and *my order timed out*. The first
earns roughly `0.001 × 0.41 ≈ 0.0004` at the measured median spread. The second costs 10. The
inventory term at a flat position costs `100 × 0.5⁴ = 6.25`. Breaching the limits
costs 1000.

![Reward magnitudes compared](../img/reward-scale.png)

The positive signal is three to six orders of magnitude smaller than the
penalties. A Q-table built from these numbers is, in practice, a table of
accumulated penalties — which is exactly what the trained tables contain (no
entry is positive; see [Q-table forensics](qtable-forensics.md#the-tables-themselves)).

## README versus code {#readme-versus-code}

The README's reward block is presented as *the* specification. It is not what
runs. (The notebook's own markdown cell 11 repeats the README version, and cites
Sadighian (2020) for it — the divergence appears to be drift as the code was
tuned.)

| | README / notebook markdown | `strategies/rl.py` as committed |
| --- | --- | --- |
| inventory-risk exponent | `|IR − 0.5|²` | `** 4` (`:316`) |
| inventory-risk coefficient | `10³` | `1e2` (`:306`) |
| out-of-bounds penalty | `−10²` | `-1e3` (`:323`), and it *overwrites* the fill reward instead of adding to it |
| hold penalty | `−Δt_hold / Δt_order` | `-10 * hold_time / delay` (`:362`) — a factor of 10 larger |
| spread term | `x_size · δ_t` | `size * (best_ask - price)` / `size * (price - best_bid)` — measured against the touch on the opposite side, not against mid |
| IR denominator | `Q_max + Q_min` | `Q_max − Q_min` (`features.py:11`) |

The git history explains the drift: the reward was edited in at least eight
commits between 2024-06-22 and 2024-07-01, with coefficients moving from `1e7` to
`1e5` to `1e3` to `1e2` and an earlier
`reward = self.realized_pnl + self.unrealized_pnl` replaced wholesale. The README
was updated in step with the first of those and not after. See
[Findings §7](../assessment/findings.md#reward-revisions).
