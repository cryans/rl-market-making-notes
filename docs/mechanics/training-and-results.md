# Training and published results

What `market_making.ipynb` does, in order, and the numbers it saved.

## The pipeline

```mermaid
flowchart TD
    A[load_data max_depth=5<br/>Crypto Lake 2022-10-01<br/>book + trades -> MarketEvent] --> B[chronological 80/20 split<br/>2,442,938 train / 610,735 test]
    B --> C[Q-learning ensemble<br/>4 rounds x 6 inventories x 6M ticks]
    B --> D[SARSA ensemble<br/>same shape]
    B --> E[Stoikov grid search<br/>25 pairs x 3 windows x 500k ticks]
    C --> F[model/ensemble_Qlearning_table.npy]
    D --> G[model/ensemble_SARSA_table.npy]
    E --> H[model/Stoikov_params.txt]
    B --> I[test window: 350,000 ticks each]
    F --> I
    G --> I
    H --> I
    I --> J[evaluate_strategy x4<br/>evaluate.py 6-panel figure + ADF]
```

## Constants

Declared in `market_making.ipynb` cells 9 and 12, in full:

| Constant | Value | Where it lands |
| --- | --- | --- |
| `EXECUTION_DELAY` | `1e-8` | order `exchange_ts = placement + this` |
| `MARKET_EVENT_DELAY` | `1e-6` | added to each fill's `receive_ts` |
| `MIN_POSITION` / `MAX_POSITION` | `−0.1` / `+0.1` BTC | inventory band; `initial_position` defaults to the midpoint, 0 |
| `INTERVAL_BTW_ORDERS` | `5e-2` s | `delay`; also caps `hold_time` at `min(delay*5, 5e-2)` = 50 ms |
| `TRADE_SIZE` | `0.001` BTC | every order's size, both sides |
| `ALPHA` / `ALPHA_DECAY` / `MIN_ALPHA` | `0.9` / `0.9999` / `0.01` | learning rate schedule |
| `GAMMA` | `0.99` | discount |
| `ORDER_BOOK_DEPTH` | `5` | 25 actions, and the 25 in the `.npy` shape |
| `NB_TRAINING` | `4` | ensemble rounds |
| `INITIAL_INVENTORIES` | `[0, −0.1, 0.1, −0.05, 0.05, 0]` | *intended* per-run starting inventory — has no effect, see [Findings §4](../assessment/findings.md#initial-inventories) |
| seed | `np.random.seed(134251)`, `random.seed(134251)` | set once at the top |

## Training

Q-learning (cell 14) and SARSA (cell 16) are the same loop with a different model
class: `NB_TRAINING = 4` rounds, each round running six `strategy.run(env, "train",
6_000_000)` calls against a fresh `Real_Data_Env` over the *training* split, then
accumulating the round's table and resetting. The averaged table is divided by 4
and written with `strategy.save_q_table(...)`.

Four things are worth being precise about, because the markdown cell oversells
them ("an ensemble method is used to reduce the variance of the Q values"):

- The four rounds are **sequential, not independent** in any useful statistical
  sense: they share the same data in the same order and differ only by the random
  seed's position in the stream. Averaging them low-pass-filters the Q-values.
- Each round's six runs start from the **same** inventory, because
  `initial_position` is only read inside `reset()` — see
  [Findings §4](../assessment/findings.md#initial-inventories).
- The averaging arithmetic is correct but load-bearing on a side effect
  (`reset()` repointing `model.q_table`) — see
  [Findings §10](../assessment/findings.md#ensemble-alias).
- `strategy.run(env, "train", 6_000_000)` counts **strategy updates**, not market
  events; the training split holds 2.44 M events, so the loop usually ends when the
  queue drains rather than at the 6 M cap.

## The Stoikov grid search

Cell 19 tries `risk_aversion ∈ {1, 5, 10, 50, 100}` × `k ∈ {1, 5, 10, 50, 100}`,
and for each pair simulates three windows of the training split (starting at
20 %, 50 % and 80 % of it) for 500 k ticks. A candidate is scored as the sum of
`PnL` over its windows **if** inventory stayed inside `[min_position,
max_position]` throughout; otherwise it scores `−inf` and the inner loop breaks.

Two facts about that search:

- **It cannot select a winner.** `best_score` is compared and never assigned
  (`if current_score > best_score: best_params_stoikov = (r, kk)`), so the last
  evaluated pair always wins.
- **The committed grid did not produce the committed file.** The saved outputs of
  the cell print `Risk Aversion: 5, k: 2`, and `k = 2` is not in the committed
  `k` list. The grid was finer when the cell ran.

`model/Stoikov_params.txt` contains `5.0` and `5.0`, and that is what the test
cell loads. See [Findings §8](../assessment/findings.md#stoikov-grid).

## Published results

Quoted from the saved outputs of `market_making.ipynb` cells 22, 24, 26 and 28.
Each strategy ran 350,000 ticks of the **test** split (610,735 events); Q-learning
and SARSA ran with `epsilon = 0.01`.

| Strategy | Executed trades | "Mean PnL" | ADF test on the inventory series | Wall time |
| --- | --- | --- | --- | --- |
| Naive (`BestPosStrategy`) | 29,639 | 0.000239 | non-stationary, p = 0.5689 | 7.9 s |
| Stoikov (γ = 5, k = 5) | 360 | **0.001247** | non-stationary, p = 0.3233 | 18.3 s |
| Q-learning | 16,994 | 0.000330 | non-stationary, p = 0.8167 | 51.9 s |
| SARSA | 16,746 | 0.000332 | non-stationary, p = 0.7718 | 49.9 s |

"Executed trades" is `len([x for x in trades if x.execute == 'TRADE'])` — trade
prints only, excluding `"BOOK"` fills. "Mean PnL" is the mean of the per-fill
spread-capture column; it is **not** a profit, and it is not cumulative. Both
caveats are spelled out in [Reading the numbers](../assessment/reading-the-numbers.md).

What the table actually shows, read carefully:

- **The inventory series of all four strategies is non-stationary.** The ADF
  p-values are 0.32–0.82 against a 5 % threshold. A market maker's inventory
  should be mean-reverting; none of these four is. Neither RL agent learned
  mean reversion, which is the one behavioural property the reward was designed
  to instil.
- **The two RL agents are indistinguishable** (16,994 vs 16,746 fills;
  0.000330 vs 0.000332). On-policy and off-policy differ so little here that the
  difference is inside the noise of a single seed — see
  [Q-table forensics](qtable-forensics.md#what-the-tables-say-about-the-policy).
- **Stoikov trades 82× less than the naive baseline and 46× less than the RL
  agents** (360 fills). Ranking strategies by a *mean per fill* therefore rewards
  the strategy that trades least, which is exactly what the README's headline
  number does.

### Author-reported, not reproduced

Every number in this page is from the notebook outputs committed in the
repository. The notebooks were not re-run (they need network access to Crypto
Lake and ~4.5 hours of CPU — see [How to run it](../project/how-to-run-it.md)).
The ADF test in `evaluate_strategy` is run on a slice of the *trade-update*
series (`utils/evaluate.py:207–211`, indices `3N/8 : N/2`), so its p-value is a
statement about a middle third of the test window, not the whole day.
