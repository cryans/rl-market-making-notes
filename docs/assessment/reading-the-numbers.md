# Reading the numbers

The results in the README and in `market_making.ipynb` are real outputs of real
code. The question is what they measure. This page takes the four published
numbers apart.

## What "Mean PnL" computes

`utils/evaluate.py:12–68` builds a DataFrame over the update stream:

```python
if isinstance(update, OwnTrade):
    if update.execute == "TRADE":
        if update.side == "buy":
            inv += update.size
            pnl_arr[i] = abs(mid_price_arr[i] - update.price) * update.size
        elif update.side == "sell":
            inv -= update.size
            pnl_arr[i] = abs(update.price - mid_price_arr[i]) * update.size
```

and `evaluate_strategy` (`:139–147`) prints:

```python
result = pnl.loc[:, ["receive_ts", "PnL"]]
result.dropna(inplace=True)
print(f"Executed Trades: {len([x for x in trades if x.execute == 'TRADE']):.0f}")
print(f"Mean PnL: {result['PnL'].mean():.6f}")
```

The number printed as **Mean PnL is the average distance between the fill price
and the mid price, times the trade size** — the spread captured on one fill, in
USD. It is not profit: no inventory is marked to market, nothing is summed, and
the time value of holding a position never appears. Four consequences.

### 1. It is a mean over fills, so it rewards not trading

The four strategies traded a wildly different number of times on the same
350,000-tick window:

| Strategy | Fills | "Mean PnL" | Fills × mean (arithmetic on the reported numbers) |
| --- | --- | --- | --- |
| Naive | 29,639 | 0.000239 | 7.08 |
| Stoikov | 360 | **0.001247** | 0.45 |
| Q-learning | 16,994 | 0.000330 | 5.61 |
| SARSA | 16,746 | 0.000332 | 5.56 |

The last column is **my arithmetic on the author-reported means**, not a figure
from the repository, and it is still not PnL — it ignores inventory
mark-to-market entirely. But it shows the shape of the problem: on a per-fill
basis Stoikov looks 5× better than the RL agents; on anything that sums over the
day, Stoikov collects a fifth of what the naive quoter collects, because it fills
82× less often. **The ranking depends on the metric, and the metric chosen is the
one that flatters the least active strategy.**

A market maker's real objective is the sum of spread captured *plus* the
mark-to-market change of the inventory carried — and neither term is computed
anywhere in this repository.

### 2. The reference mid price is one event stale

`spread_arr[i]` and `mid_price_arr[i]` are written at the top of the loop
(`:32–33`), **before** `update_best_positions` is called on the current event
(`:36–38`). So on a fill, the mid price used is the one from the previous update.
At 10 book updates per second and a 0.41 USD median spread on a ~19,326 mid, one stale
tick is a meaningful slice of the quantity being measured.

### 3. Book-crossing fills are not counted

Both the evaluation and the agent gate on `execute == "TRADE"`. A fill that
happens because the book moved through the order is classified `"BOOK"` by
`environment/env.py:313–335`, and is therefore excluded from both the fill count
and the PnL column. See
[Findings §5](findings.md#book-fills).

### 4. The plotted "PnL" is not a curve

`pnl_arr` holds one number per fill and `NaN` everywhere else. After `dropna`,
the `PnL` series in the middle-left panel of the 3×2 evaluation figure — the
panel all four README images are built around — is a scatter of per-fill values
against time, not a running profit. A reader who skims the figures will read it
as cumulative PnL, which is the single most misleading thing in the repository.

## The test run is not a frozen evaluation {#test-not-frozen}

`update_model` (`strategies/rl.py:388–423`) calls `self.model.update(...)`
**unconditionally** — only ε depends on `mode`. In the test cells the models are
constructed with `alpha = MIN_ALPHA = 0.01`, so during the 350,000-tick test the
Q-table keeps moving at a constant learning rate of 0.01. With rewards reaching
−1000, that is up to ±10 per update against Q-values in the hundreds.

The saved `.npy` files are not affected (they are loaded, not re-saved), so the
artefacts are fine. But a test run that also trains is not a held-out
measurement: strictly it is 350,000 ticks of online learning with ε = 0.01.

## The ADF test, which is the most interesting number in the table

`evaluate_strategy` runs an augmented Dickey–Fuller test on the inventory series
— asking, correctly, whether inventory mean-reverts. The results:

| Strategy | ADF verdict | p-value |
| --- | --- | --- |
| Naive | non-stationary | 0.5689 |
| Stoikov | non-stationary | 0.3233 |
| Q-learning | non-stationary | 0.8167 |
| SARSA | non-stationary | 0.7718 |

All four fail at any conventional threshold. For a market maker this is the
headline result and it is not discussed in the README: the inventory random-walks
rather than reverting. The RL agents are *worse* than the naive baseline on this
measure (0.82 and 0.77 against 0.57), which is consistent with
[Findings §3](findings.md#no-positive-q): the agent learned to avoid the hard
limits, not to hold a target position.

Two caveats on the test itself: it runs on a middle slice of the trade-update
series (`utils/evaluate.py:207–211`, indices `3N/8 : N/2`), and inventory is
counted only for `"TRADE"` fills, so it inherits both biases above.

## What a fair comparison would need

Not a rewrite of the project — a different summary. In order of value:

1. **Cumulative mark-to-market PnL** over the test window:
   `Σ fills (spread captured) + inventory × (mid_final − mid_fill)`, plotted as a
   curve, with its total, standard deviation and worst drawdown. This is the
   number the README's figures look like and do not contain.
2. **Inventory statistics**: mean, standard deviation, ADF p-value, and the
   fraction of time inside the position limits.
3. **Fill counts and fill *rates***, plus **mark-out**: mid price 1 s and 10 s
   after each fill, minus the fill price. Mark-out is the standard way to measure
   adverse selection, and it is the one thing a toy simulator can still measure
   honestly even though it cannot measure queue position.
4. **Multiple seeds per model.** One seed, one 350 k-tick window and a 0.000002
   difference between Q-learning and SARSA is not a comparison.
5. **Baselines at their best parameters.** Stoikov's γ and k came from a loop that
   selects the last pair tried, not the best one
   ([Findings §8](findings.md#stoikov-grid)).

None of this invalidates the repository as an engineering exercise. It changes
what the four images in the README are evidence *for*: they show that the
simulator runs, that an agent trains on it, and that four strategies can be
evaluated — not that any of them makes money.
