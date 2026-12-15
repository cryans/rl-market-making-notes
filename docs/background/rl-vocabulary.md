# The RL vocabulary used here

The two algorithms are 35 lines each and there is no neural network. This page
maps the textbook terms onto the exact code, so the later pages can be terse.

## Tabular Q-learning

One table, one row per discrete state, one column per action, holding the
estimated return of taking that action in that state. `strategies/rl.py:42–50`:

```python
self.q_table[state + (action,)] += self.alpha * (
    reward
    + self.gamma * self.q_table[next_state + (np.argmax(self.q_table[next_state]),)]
    - self.q_table[state + (action,)]
)
```

That is the standard update with a **greedy bootstrap**: it uses the best action
in the next state (`argmax`), whatever the agent actually did.

**SARSA** (`:82–89`) is identical except for one expression — it bootstraps on
`self.q_table[next_state + (next_action,)]`, the action the agent *actually
chose*. That distinction is the whole difference between the two classes:
on-policy (SARSA) versus off-policy (Q-learning). Everything else — the table,
the ε-greedy selection, the α decay — is duplicated code.

| Parameter | Notebook value | Code default | Effect |
| --- | --- | --- | --- |
| `alpha` | `0.9` | `0.5` | learning rate |
| `alpha_decay` | `0.9999` | `0.9999` | `alpha = max(alpha * decay, min_alpha)` after every update (`:52`) |
| `min_alpha` | `0.01` | `0.01` | floor. From 0.9 to 0.01 takes ≈ 45,000 updates, so for almost all of training the rate is 0.01 |
| `gamma` | `0.99` | `0.99` | discount. Effective horizon ≈ 1/(1-γ) = 100 updates |

The learning rate decays at a *fixed rate per update* rather than per episode,
and there are no episodes here — training is one long non-terminating stream
that stops when the data runs out. The value function is therefore never
converged against a fixed target; it chases a moving one.

## ε-greedy exploration

`choose_action` (`:36–40`, `:76–80`) is the standard coin flip: with probability
ε take a random action, otherwise the table's argmax.

The strategy overrides the class default by passing ε explicitly
(`strategies/rl.py:399–406`). In `train` mode ε comes from a logistic schedule
(`:497–520`):

```text
ε(k) = 1 / (1 + exp(5 · (1e-5 · k − Δ) − 1)) + 0.1
```

with `k` the update count and `Δ = 0` unless a `delta_reward` is passed (it
never is). Evaluated at the boundaries:

| updates `k` | ε |
| --- | --- |
| 0 | 0.831 |
| 10,000 | 0.722 |
| 50,000 | 0.282 |
| 100,000 | 0.118 |
| 1,000,000 | 0.100 (the floor) |

So exploration collapses to its 10 % floor within the first ~100 k updates, and
a 6 M-tick run spends nearly all of its life at ε = 0.1. In `test` mode ε is
pinned to `0.01` (`:402`) — near-greedy, with one random action in a hundred.

A detail that matters later: `choose_action` breaks ties with `np.argmax`, which
returns the **first** index. An all-zero row therefore resolves to action `0`,
which is `(ask_level=0, bid_level=0)` — quoting at the touch, i.e. the naive
baseline. Every state the agent never visited defaults to the naive policy.

## Discretisation: the state is a tuple of bin indices

`state_to_index` (`:443–476`) maps each continuous feature into one of ten bins
and returns the tuple of integers. `RLStrategy.state_space` (`:151–157`) declares
the four features as `(levels, min, max, has_overflow_bins)`:

```python
(8, 0, 1, True),      # inventory ratio   -> 8 bins + 2 overflow bins
(10, -1, 1, False),   # book imbalance
(10, 0, 0.3, False),  # volatility
(10, 0, 100, False),  # rsi
```

With `has_overflow_bins=True` a value below `min` maps to bin 0 and a value above
`max` to bin 9, leaving 8 bins for the in-range values — which is why the
inventory feature has 10 bins but only 8 in-range ones. The Q-table is therefore
`(10, 10, 10, 10, 25)`; `model/ensemble_Qlearning_table.npy` is exactly that
shape, so the tables on disk were produced by this configuration.

A consequence worth stating plainly: the discretisation is *fixed a priori* and
the `min`/`max` bounds are guesses. Volatility, whose bin range is `[0, 0.3]`, is
compared against a quantity whose real values are around 1e-4 — see
[Q-table forensics](../mechanics/qtable-forensics.md). Two of the four features end
up in a single bin, which silently shrinks the state space from 10,000 cells to
72.

## Ensembles

`market_making.ipynb` cell 14 (and the same shape for SARSA at cell 16):

```python
QLearningTable = None
model = QLearning(...)
strategy = RLStrategy(model=model, ...)
for i in range(1, NB_TRAINING + 1):          # 4 rounds
    for x in INITIAL_INVENTORIES:            # 6 "initial inventory" scenarios
        env = Real_Data_Env(market_event_train, EXECUTION_DELAY, MARKET_EVENT_DELAY)
        strategy.ongoing_orders = {}
        strategy.initial_position = x
        strategy.run(env, "train", 6000000)
    if QLearningTable is None:
        QLearningTable = model.q_table
    else:
        QLearningTable += model.q_table
    strategy.reset()
QLearningTable /= NB_TRAINING
```

The intent, as the markdown cell says, is variance reduction by averaging four
independently trained tables. It does produce an average of four tables — but by
an accident worth understanding, because `QLearningTable = model.q_table` is an
alias, not a copy. What saves it is that `strategy.reset()` → `model.initialize()`
(`:438`) *repoints* `model.q_table` at a fresh zero array, so the alias keeps the
finished table and `+=` accumulates the next one. The arithmetic is right; the
reasoning required a line of the loop that does something else entirely.

What the loop does *not* do is vary the starting inventory, which is what the name
`INITIAL_INVENTORIES` promises — see
[Findings §4](../assessment/findings.md#initial-inventories). Each of the six runs in a round starts
from whatever inventory the previous run ended on.
