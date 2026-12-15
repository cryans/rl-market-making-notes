# Market making, Stoikov, and why RL

The domain background needed to read the code, and the two classical strategies
the RL agent is judged against.

## What a market maker does

A market maker quotes two resting limit orders at once — a **bid** below the
mid price and an **ask** above it — and earns the difference (the **spread**)
when both sides get hit. Two forces push against that income:

- **Inventory risk.** Every fill leaves you holding BTC (bought) or short it
  (sold). If the price drifts before you can unwind, the loss can dwarf the
  spread you earned. Quoting symmetrically when you are already long makes this
  worse, because your bid keeps getting hit on the way down.
- **Adverse selection.** Passive orders are filled disproportionately by
  informed counterparties: your bid fills fastest exactly when the price is about
  to fall. A quoting rule that ignores the state of the book is picking up
  pennies in front of a steamroller.

So the whole game is one trade-off, usually written as *spread captured* versus
*inventory variance*, and every market-making strategy is a different answer to
**how far from the mid price should I quote, given my current inventory?**

The two answers this repository implements as baselines:

| | Naive (`BestPosStrategy`) | Avellaneda–Stoikov (`StoikovStrategy`) |
| --- | --- | --- |
| Where to quote | exactly at the best bid / best ask | at a reservation price shifted from mid, ± half an optimal spread |
| Reacts to inventory | only at the limits: quote one side | continuously: the reservation price moves away from mid as inventory grows |
| Parameters | none | risk aversion γ, order-arrival decay k, volatility σ |
| Fills on the test window | 29,639 | 360 |

## The Avellaneda–Stoikov model as implemented

The model itself — the two formulas, what γ and k mean, what it assumes — has its
own page: **[The Avellaneda–Stoikov model](avellaneda-stoikov.md)**. Below is only
what the *implementation* here does with it.

The classic model assumes the mid price is arithmetic Brownian motion, that
market orders arrive as a Poisson process whose intensity decays exponentially
with distance from the mid, and that the agent maximises exponential utility.
Under those assumptions the optimal quotes are:

- a **reservation price** — the price at which you are indifferent between
  holding and unwinding:

```text
r_t = p_mid − q · γ · σ² · (T − t)
```

  where `q` is inventory. Long inventory (`q > 0`) pushes `r_t` *down*, i.e. you
  want to sell sooner and buy later.

- an **optimal total spread** around that price:

```text
δ_a + δ_b = γ · σ² · (T − t) + (2 / γ) · ln(1 + γ / k)
```

`strategies/baselines.py:356–387` implements exactly these two lines, with the
parameters documented in a comment at :356–:371. Three things in the
implementation are worth knowing:

1. **`(T − t)` is replaced by a constant.** The code uses `delta_t = 0.1` — one
   tick, not time-to-horizon. So inventory risk is penalised per tick rather than
   decaying toward the end of a session, which is a reasonable simplification for
   a 24/7 crypto market with no closing bell, but it is not the model in the
   paper.
2. **σ is estimated from the last 500 mids** (`np.std`, :373) and then scaled by
   `np.sqrt(1 / 0.032)` — an in-code constant at :378 whose justification is only
   the comment *"per update → need to scale it to the 'per second'
   terminology"*. The analysis notebook is where 0.1 s per update actually comes
   from (`tick_val = 0.10006`); the 0.032 figure is not derived anywhere.
   `delta_t = 0.1` at :379 is hard-coded for the same reason.
3. **Prices are rounded to one decimal** (`np.round(..., 1)`, :386–:387) while the
   book quotes come in at 0.01 USD steps (the notebook prints 19423.92 /
   19422.61). So the strategy quotes on a 10-tick grid. It also means a quote
   computed inside the current spread is snapped to the nearest 0.1, which can
   land it *on* the touch or across it.

Because the two parameters interact through σ² and ln(1 + γ/k), the
author grid-searches them — see
[Training and published results](../mechanics/training-and-results.md#the-stoikov-grid-search),
including what the search actually selects.

## Why RL at all

The Avellaneda–Stoikov solution is only optimal under its own assumptions:
Poisson arrival, exponential utility, constant σ, no feedback from book shape,
and symmetric quoting around a single reservation price. A reinforcement-learning
agent drops all of them: it can condition on anything measurable — the shape of
the book, recent volatility, momentum proxies, its own inventory — and learn a
mapping from that state to a quoting decision, without the closed-form
solution's structure.

The trade-off the author accepts is a **discrete, level-relative action space**:
instead of computing a price, the agent picks *how many levels deep* to quote on
each side of the book (5 × 5 = 25 pairs). That is a neat parameterisation — it
keeps the action space small enough for a table, and it adapts automatically to
a moving mid price, since "level 2" is always the second-best price whatever it
is. It also means the agent can never quote *inside* the spread: the finest quote
available is the touch.

The reward is where the difficulty lands — "capture spread without accumulating
inventory" has no obviously correct numeric encoding, and the author iterated on
it repeatedly (see [Findings](../assessment/findings.md#reward-revisions)).
