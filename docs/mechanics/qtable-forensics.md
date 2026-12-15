# Q-table forensics

The repository ships its trained artefacts, so the agent's behaviour can be
inspected directly instead of inferred from the result plots. This page is what
`model/ensemble_Qlearning_table.npy` and `model/ensemble_SARSA_table.npy`
actually contain.

Everything below was produced by loading the two `.npy` files with numpy. It
needs no network, no `lakeapi`, no training.

## The tables themselves {#the-tables-themselves}

| | Q-learning | SARSA |
| --- | --- | --- |
| shape | `(10, 10, 10, 10, 25)` | `(10, 10, 10, 10, 25)` |
| dtype | `float64` | `float64` |
| entries | 250,000 | 250,000 |
| **non-zero entries** | 1,710 (0.68 %) | 1,743 (0.70 %) |
| **states with any non-zero entry** | **71 of 10,000** | **71 of 10,000** |
| largest value in the whole table | **0.0** | **0.0** |
| mean of the non-zero entries | −838.3 | −1002.6 |
| most negative entry | −6757.8 | −8290.5 |

Two things follow immediately.

**The tables are almost entirely empty.** 99.3 % of the entries were never
touched by a single update across four ensemble rounds of 6 M ticks each. The
agent's Q-function is a lookup for 71 situations out of the 10,000 its state
space declares.

**No value in either table is positive.** `max(q) == 0.0` is the all-zero row of
a state that was never visited. The best value in any *visited* state is at most
zero — in both models. A Q-table built from rewards that are dominated by
penalties is a table of accumulated punishment: the greedy policy is "the least
bad action", not "the profitable action". See
[Findings §3](../assessment/findings.md#no-positive-q).

## Feature coverage {#feature-coverage}

Which bins the 71 visited states occupy, per feature dimension:

![Feature bin coverage of the trained Q-table](../img/qtable-coverage.png)

| Feature | Bins used | Reading |
| --- | --- | --- |
| inventory ratio | 0–7 (all eight in-range bins) | the one feature that genuinely varies |
| book imbalance | **4 only** | a constant — the price-vs-size bug, [Findings §1](../assessment/findings.md#imbalance-from-prices) |
| volatility | **0 only** | a constant — the bin range is ~22,000× too wide, [Findings §2](../assessment/findings.md#volatility-bins) |
| RSI | 0–8 | the other feature that varies |

So the reachable state space is not 10,000 cells but
`8 inventory bins × 1 imbalance bin × 1 volatility bin × 9 RSI bins = 72`, and 71
of those 72 were visited. The agent's world is two-dimensional: *how much
inventory am I carrying* and *what does the RSI say*.

That also means the 250,000-entry table is not the model — an
`8 × 9 × 25 = 1,800`-entry table (or just the 71 rows it uses) is the model. The
discretisation budget was spent on two features that never changed.

## What the tables say about the policy {#what-the-tables-say-about-the-policy}

For each visited state, the greedy action (`argmax` over the 25 columns):

| | Q-learning | SARSA |
| --- | --- | --- |
| greedy action `(4, 4)` — deepest on both sides | 10 of 71 states | 11 of 71 |
| greedy action `(0, 0)` — quote the touch, i.e. the naive baseline | 4 of 71 | 1 of 71 |
| median gap between best and second-best action value | **0.002** | **0.001** |
| largest such gap | 93.0 | 94.7 |

Read together:

- **The policy is nearly indifferent in most states.** A median best-vs-second
  gap of 0.002, on rows whose values are in the hundreds, is numerically
  meaningless — `np.argmax` is breaking ties by index, not by preference. A state
  where the gap *is* large (93) is one where a hard penalty has been learned.
- **The learned behaviour leans passive**: the deepest quote pair is the greedy
  choice in about one state in seven, more than any other single action.
- **Unvisited states default to the naive policy.** `choose_action`
  (`strategies/rl.py:36–40`) uses `np.argmax`, which returns index 0 for an
  all-zero row, and action 0 is `(0, 0)` — quote the touch on both sides. Across a
  test run, any state outside the 71 is played as the naive baseline.
- **This is why Q-learning and SARSA are indistinguishable in the results**
  (16,994 vs 16,746 fills, 0.000330 vs 0.000332 mean spread capture). The two
  updates differ only in what they bootstrap, and a table where both land on
  "least-negative, mostly indifferent, default to the touch" has no room to
  express the difference. A single seed per model, no confidence interval, and a
  gap that small makes the README's two RL figures effectively one figure.

## Reproducing any of this

```bash
python3 tools/fetch_repo.py        # the analysed repo: a dependency, not committed
python3 - <<'PY'
import numpy as np
q = np.load("deps/RL-Market-Making/model/ensemble_Qlearning_table.npy")
print(q.shape)                                     # (10, 10, 10, 10, 25)
print(int((q != 0).sum()), "non-zero entries")     # 1710
visited = np.argwhere(np.abs(q).sum(axis=-1) != 0)
print(len(visited), "visited states")              # 71
print(q.max(), "largest value")                    # 0.0
PY
```

Any interpreter with numpy will do; this is the one command in these notes that
neither needs the network nor `lakeapi`. The plots above were generated from the
same load, with matplotlib.
