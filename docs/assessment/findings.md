# Findings

What I found reading the code, ranked by how much it changes the interpretation
of the results. Every item names its evidence, and each is either verified by a
`file:line` reading or by an experiment.

## The short version {#the-short-version}

Three things, in order:

1. **One of the four state features cannot vary.** Book imbalance is computed
   from the sum of *prices* on each side instead of the sum of sizes, so it is a
   constant, and volatility's bin range is off by four orders of magnitude.
2. **Consequently the agent learned 71 states out of 10,000**, and no entry in
   either saved Q-table is positive: the reward is dominated by penalties, so
   the table records accumulated punishment rather than profit.
3. **The number printed as "Mean PnL" is not PnL.** It is the average spread
   captured per fill, and the four strategies are compared on it despite trading
   360 vs 29,639 times.

Nothing here is a reason to think the author cannot build a simulator — the
event loop in `environment/env.py` is the best code in the repository. It is a
reason to treat the four result figures in the README as uninformative.

## 1. Book imbalance is computed from prices {#imbalance-from-prices}

**Evidence.** `environment/env.py:88–96`

```python
asks_price  = [level[0] for level in market_event.orderbook.asks]
bids_price  = [level[0] for level in market_event.orderbook.bids]
asks_volume = [level[0] for level in market_event.orderbook.asks]   # should be level[1]
bids_volume = [level[0] for level in market_event.orderbook.bids]   # should be level[1]
```

**Verified by running it.** Driving `update_best_positions(..., levels=True)` with
asks `100.5/101.0/101.5` (sizes `1.5/2.5/3.5`) returns
`asks_volume = [100.5, 101.0, 101.5]` — the prices.

**Impact.** `RLStrategy.get_state` passes those lists to `book_imbalance()`, so
the feature is `(Σ bid prices − Σ ask prices)/(Σ bid prices + Σ ask prices)`,
which for any real book is a small negative constant (−3.78e-5 on the book the
notebook prints). Bins of `[-1, 1]` put it in bin 4 forever. One of the four
advertised state features carries no information, and the fix is `level[1]` in
two places.

Note the asymmetry that makes this easy to miss: `asks_price`/`bids_price` are
correct, so the *quoting* still works. Only the feature is wrong.

## 2. The volatility bin range is off by ~22,000× {#volatility-bins}

**Evidence.** `strategies/rl.py:155` declares `(10, 0, 0.3, False)` for
volatility; `utils/features.py:26` computes it as
`np.std(np.diff(price[-n:]) / price[-n:-1])` over 300 mid prices.

**Verified by arithmetic on the notebook's own data.** The analysis notebook
measures 9.99 book updates per second, and the real day — downloaded and
measured since these notes were first written — gives a **median 300-tick
volatility of 1.34e-5** (p99 5.0e-5). Against a declared range of `[0, 0.3]`
that top value is ~22,000× the median, so the feature always lands in bin 0.
(The claim is confirmed from the other end too: all 71 visited states in the
trained table sit in volatility bin 0.)

**Impact.** Together with finding 1, the 10,000-cell state space collapses to
`8 inventory bins × 9 RSI bins = 72` reachable cells. See
[Q-table forensics](../mechanics/qtable-forensics.md).

## 3. No learned value is positive, and the reward is 1,000× lopsided {#no-positive-q}

**Evidence.** Loading `model/ensemble_Qlearning_table.npy` and
`model/ensemble_SARSA_table.npy`: `max(q) == 0.0` in both, i.e. the largest entry
in either table is a row that was never visited. The best value in any visited
state is ≤ 0. The mean of non-zero entries is −838 (Q-learning) and −1003 (SARSA).

**Why.** The reward terms are not on the same scale: a fill earns
`0.001 × 0.41 ≈ 0.0004` USD at the measured median spread (`≈0.0014` at p99),
an aged-out order costs `−10`, a flat
position costs `−6.25` in the inventory term, and breaching a position limit costs
`−1000` and *replaces* the fill's reward. See
[Observation, action, reward](../mechanics/observation-action-reward.md#reward-branches)
and the bar chart there.

**Impact.** The learned policy is the least-punished behaviour rather than the
most profitable one. The agent mostly learns "stay in bounds", which the naive
baseline achieves by construction.

## 4. `INITIAL_INVENTORIES` does nothing {#initial-inventories}

**Evidence.** `market_making.ipynb` cell 14 sets `strategy.initial_position = x`
for each of six values before calling `run()`. But `initial_position` is only ever
*read* in `RLStrategy.reset()` (`strategies/rl.py:427`, `self.inventory =
self.initial_position`), which the loop calls once per *round*, not per run.

**Impact.** The six runs per ensemble round all begin from whatever inventory the
previous run ended on. The declared diversity of starting inventories — the whole
point of `INITIAL_INVENTORIES = [0, −0.1, 0.1, −0.05, 0.05, 0]` — never happens.
Each round is one long chained trajectory of ~6 runs, not six independent
episodes.

## 5. "BOOK" fills vanish from the accounting {#book-fills}

**Evidence.** `strategies/rl.py:297` — `if order_type == "LIMIT" and
update.execute == "TRADE"` — and `utils/evaluate.py:42` — `if update.execute ==
"TRADE"`. Both gate inventory and PnL on the fill being a trade print.

**Verified by running it.** A resting bid at 100.0 fills with
`execute='BOOK'` both when the print arrives at 100.0 and when the book gaps down
to it (details in
[The simulator](../mechanics/simulator.md#what-i-verified-by-running-it)).

**Impact.** Any order that becomes marketable — including every order the agent
could be forced into by a fast market — changes nothing in the agent's books. The
inventory the agent believes it holds can drift from the inventory it really
holds. The evaluation inherits the same blindness, since it reads the same gate.

## 6. "Mean PnL" is per-fill spread capture {#mean-pnl}

**Evidence.** `utils/evaluate.py:41–50` writes `pnl_arr[i] = abs(mid_price_arr[i]
− update.price) * update.size` on trade fills and `NaN` everywhere else;
`evaluate_strategy` (`:144–147`) drops the NaNs and prints `result['PnL'].mean()`.

**Impact.** Three separate distortions in one number:

- it is a **mean over fills**, so a strategy that trades 360 times and one that
  trades 29,639 times are compared on equal footing — which is why the Stoikov
  baseline "wins" the README's table on 0.001247 vs 0.000239;
- it measures distance from mid **per fill** using `mid_price_arr[i]`, which is
  written *before* the current event is applied (`:32–38`), so the reference mid
  is one event stale;
- the `PnL` series plotted in all four README figures is this per-fill quantity,
  **not** a cumulative PnL curve.

Full treatment in [Reading the numbers](reading-the-numbers.md).

## 7. The reward went through eight revisions, and the README describes an earlier one {#reward-revisions}

**Evidence.** `git log` plus `git show` on the reward-touching commits between
2024-06-22 and 2024-07-01: `bbbe480 better reward`, `8bdb782 new reward`,
`852aed0 review penalisation`, `d841008 fix rl`, `d9786cf adjust reward`. The
inventory-penalty coefficient moves `1e7 → 1e5 → 1e3 → 1e2`, the exponent `2 → 4`,
and `reward = self.realized_pnl + self.unrealized_pnl` is removed entirely in
`d9786cf`.

**Impact.** The README's reward block matches no version in the history exactly;
the code in `strategies/rl.py` is the last state of a two-day tuning session. The
formula quoted in the notebook's markdown cell 11 has the same drift, and cites
Sadighian (2020) for a reward the code no longer implements. The full
README-vs-code table is in
[Observation, action, reward](../mechanics/observation-action-reward.md#readme-versus-code).

## 8. The Stoikov grid search does not select a winner {#stoikov-grid}

**Evidence.** `market_making.ipynb` cell 19: `best_score` is initialised to
`-inf` and compared against `current_score` inside the loop, but **never
assigned**. So `best_params_stoikov` ends up as the *last* parameter pair
evaluated, whatever its score.

Two further wrinkles, both visible in the committed notebook:

- The committed source iterates `risk_aversion = [1, 5, 10, 50, 100]` and
  `k = [1, 5, 10, 50, 100]`; with `best_score` never updated, that grid would
  have saved `(100, 100)`. The committed `model/Stoikov_params.txt` holds
  `(5.0, 5.0)`.
- The committed *outputs* of the same cell print `Risk Aversion: 5, k: 2`, and
  `k = 2` is not in the committed grid. So the source and the saved outputs come
  from different runs, and the grid was finer when it was executed.

**Impact.** The Stoikov baseline is compared at parameters that were never shown
to be optimal, and the notebook's own saved state is not reproducible from its
own source. It also means the README's strongest-looking result (mean 0.001247)
comes from a strategy whose hyperparameters were chosen by loop order.

## 9. A fill for a forgotten order can crash or silently mislabel {#order-type}

**Evidence.** `strategies/rl.py:293–297`:

```python
if update.order_id in self.ongoing_orders.keys():
    _, order_type = self.ongoing_orders.pop(update.order_id)

if order_type == "LIMIT" and update.execute == "TRADE":
```

`order_type` is assigned only when the order is still in `ongoing_orders`. If a
fill arrives for an order the strategy has already cancelled and forgotten — a
real race, because `CancelOrder` carries the same latency stamp as an order
(`environment/env.py:368`) while the fill's `receive_ts` is generated at the
moment of matching — then the first such event raises `UnboundLocalError`, and
any later one silently reuses the previous iteration's value (always `"LIMIT"`).

**Impact.** Usually masked, because the previous iteration's value happens to be
the right one. It is the kind of bug that surfaces once, on the first fill of a
fresh run, as a crash in the middle of a 6-hour training loop.

## 10. The ensemble average works by accident {#ensemble-alias}

**Evidence.** `market_making.ipynb` cell 14: `QLearningTable = model.q_table` is
a reference, not a copy, so `QLearningTable += model.q_table` adds a table to
itself unless `model.q_table` has been repointed in between. It is —
`strategy.reset()` calls `model.initialize()` (`strategies/rl.py:438`), which
assigns a fresh zero array — and that is the only reason the mean of four tables
comes out right.

**Impact.** No effect on the numbers. But an intended "average the ensemble"
that depends on a side effect of a reset call is one refactor away from silently
doubling the table.

## 11. Units, rounding and dead weight {#odds-and-ends}

Smaller items, all confirmed in the source:

- **"nanoseconds" is seconds.** `Real_Data_Env.__init__` docstrings say latency
  in nanoseconds (`:118–119`); `load_data.py` produces float seconds via
  `datetime.timestamp()`, and `RLStrategy.run`'s progress print divides by 3600 to
  get hours. The notebook's `1e-8` and `1e-6` are reading as 10 ns and 1 µs
  *only because* they are seconds.
- **Stoikov's two unexplained constants.** `sigma * np.sqrt(1/0.032)` and
  `delta_t = 0.1` (`strategies/baselines.py:378–379`) encode the 0.1 s update rate
  the analysis notebook measures; the 0.032 is derived nowhere in the repository.
- **Stoikov quotes on a 10× coarser grid.** `np.round(..., 1)` (`:386–387`) while
  the book quotes at 0.01 USD.
- **`strategies/ml.py` is dead** and drags in a `torch` + `torchvision` CPU
  dependency: 32 lines that build a `Linear(20, 5)` and print it, imported by
  nothing.
- **`Update` cycle.** `utils/evaluate.py:158` hard-truncates mid-price returns to
  ±5e-5 for one histogram ("remove teh outliers"), silently discarding the tail
  that a market maker's risk lives in.
- **No test, no CI, no LICENSE file.** The repository has no way to tell a
  working state from a broken one other than re-running a notebook for four hours.

## What holds up {#what-holds-up}

The same reading, the other direction — these are the parts I would defend in a
review:

- **The event loop and latency model** (`environment/env.py`) are a genuine
  discrete-event simulation with separate exchange and receive timestamps per
  event, a strategy-update queue, and per-order exchange latency. Most
  "RL for trading" repositories use a bar-based or gap-based loop; this one is
  not that.
- **The level-relative action space** is a good idea: quoting by depth rather than
  by price keeps the action space at 25 entries for a table, and it moves with the
  market automatically.
- **The train/test split is chronological** (first 80 % / last 20 % of the day),
  so there is no look-ahead leakage in the evaluation split itself.
- **`np.random.seed(134251)` and `random.seed(134251)`** are both set in the
  notebook, so the run is reproducible in principle.
- **The Stoikov implementation matches the paper's two formulas** exactly, and the
  code comments document the model's parameters properly
  (`strategies/baselines.py:356–371`) — clearer than most.
- **The saved artefacts are consistent with the configuration**: the `.npy`
  shape `(10,10,10,10,25)` matches `state_space` and `order_book_depth=5`
  exactly, and `Stoikov_params.txt` is the two floats the test cell loads.
