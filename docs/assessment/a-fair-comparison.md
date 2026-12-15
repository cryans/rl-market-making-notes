# A fair comparison, actually run {#run}

[Reading the numbers](reading-the-numbers.md#what-a-fair-comparison-would-need)
ended with a list of measurements the repository never makes. This page makes
them: the author's four strategies — unmodified, on the notebook's own constants,
with the shipped Q-tables — driven over a **synthetic** feed at BTC/USDT scale,
with cumulative mark-to-market PnL, mark-out, a Dickey-Fuller statistic and an
inventory blind-spot measure attached.

!!! warning "These numbers are not the author's numbers"
    The author's notebooks cannot be re-run here (`lakeapi`, `statsmodels` and
    `seaborn` are not installed, and training is ~4.5 h of CPU), so the feed is
    synthetic. Its parameters are now taken from the **measured** real sample day
    — see [Getting the data](../project/the-dataset.md#the-day-at-a-glance)
    — but no number below is comparable to a number in the author's notebooks.
    What transfers are the **diagnostics that are properties of the code**, not of
    the feed.

!!! note "Revision: this page was re-measured after the real data arrived"
    The first version used a feed calibrated from a *single* `MarketEvent` the
    author's notebook prints — spread 1.31 USD, vendor lag ~250 ms. Both turned
    out to be outliers (measured medians: 0.41 USD and 4.65 ms), so the feed was
    recalibrated and every run repeated. The diagnostics below are unchanged in
    kind; the mark-to-market ranking changed sign — which is itself part of the
    finding.

## What was run

| | |
| --- | --- |
| Feed | 120,000 book snapshots (5 levels/side) + **304,815** trade prints, 0.1 s apart, 3.33 h, mid 19,326 → 19,180 |
| Calibration | spread lognormal with **median 0.41 USD** (p90 0.88, p99 1.36), vendor lag **median 4.7 ms**, top-level size median 0.014 BTC, 2.54 trades per snapshot — all measured on the real day |
| Variants | **measured** (1.79e-5 per tick ⇒ ≈ 32 % annualised, the real day's value) and **stressed** (3.58e-5 ⇒ ≈ 64 %) |
| Strategies | `BestPosStrategy`, `StoikovStrategy` (γ = 5, k = 5 from `model/Stoikov_params.txt`), `RLStrategy` + both shipped `.npy` tables |
| Constants | the notebook's own: ±0.1 BTC band, `TRADE_SIZE` 0.001, `delay` 50 ms, depth 5, latencies 1e-8 / 1e-6 |
| Harness | `tools/synthetic_feed.py`, `tools/run_comparison.py`, `tools/make_comparison_figures.py`, raw output in `tools/out/` |
| Clone | untouched — its modules are imported, `PYTHONDONTWRITEBYTECODE=1` keeps `__pycache__` out, and the `seaborn`/`statsmodels` stubs **raise** if called so they cannot fabricate a result |

Two RL variants per table model are reported, because the author's test settings
keep training:

- **"author's test settings"** — `alpha = MIN_ALPHA = 0.01`, exactly as
  `market_making.ipynb` cells 26 and 28 construct it;
- **"table frozen"** — `alpha = 0`, so the shipped policy is evaluated as a fixed
  function of state.

## Results

### Measured volatility (≈ 32 % annualised — the real day's)

| Strategy | fills | TRADE | BOOK | per-fill | MTM PnL | max DD | inv std | DF t | actual − believed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Naive `BestPos` | 132,892 | 115,991 | 16,901 | 0.000227 | **+14.27** | −5.07 | 0.0429 | **−4.16** | 0.000 |
| Stoikov γ=5, k=5 | **0** | 0 | 0 | — | 0.00 | 0.00 | 0.0000 | — | 0.000 |
| Q-learning, author's settings | 99,452 | 83,173 | 16,279 | 0.000236 | −5.42 | −36.58 | 0.0805 | −2.87 | +0.223 |
| Q-learning, table frozen | 134,266 | 117,051 | 17,215 | 0.000226 | **−24.94** | −81.97 | 0.2321 | −1.85 | +0.105 |
| SARSA, table frozen | 105,746 | 89,477 | 16,269 | 0.000233 | +0.60 | −17.72 | 0.0665 | −2.75 | +0.131 |

### Stressed volatility (≈ 64 % annualised)

| Strategy | fills | TRADE | BOOK | per-fill | MTM PnL | max DD | inv std | DF t | actual − believed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Naive `BestPos` | 145,450 | 106,944 | 38,506 | 0.000252 | **+2.44** | −19.65 | 0.0453 | **−4.11** | 0.000 |
| Stoikov γ=5, k=5 | **0** | 0 | 0 | — | 0.00 | 0.00 | 0.0000 | — | 0.000 |
| Q-learning, author's settings | 111,375 | 73,061 | 38,314 | 0.000269 | −43.53 | −85.67 | 0.1066 | −1.98 | +0.192 |
| Q-learning, table frozen | 127,427 | 89,372 | 38,055 | 0.000258 | **−42.14** | −121.50 | 0.1646 | −1.48 | +0.307 |
| SARSA, table frozen | 118,878 | 80,636 | 38,242 | 0.000264 | −9.25 | −54.42 | 0.0897 | −2.06 | +0.248 |

`per-fill` is the author's "Mean PnL": `|mid − price| × size`, averaged over fills.
`MTM PnL` is cash + inventory × mid at the end of the window. `DF t` is a
Dickey-Fuller t-statistic on the inventory path (5 % critical value ≈ −2.86; more
negative = evidence of mean reversion).

![Cumulative mark-to-market PnL per strategy](../img/synthetic-mtm-pnl.png)

## What this settles

### 1. The author's metric measures the market, not the strategy {#metric-blind}

Across four strategies the "Mean PnL" spans **0.000226 – 0.000236** at measured
volatility — a 4 % band — and 0.000252 – 0.000269 stressed. Now compare it with
the author's own reported figure for their naive baseline on **their** data:
**0.000239**.

That is the same number, on a different day, from a synthetic feed, with a
different spread. It is the same number because it is *arithmetically* the same
number: a market maker quoting near the touch earns about half the spread per
fill, so

```text
per-fill  ≈  size × spread / 2  ≈  0.001 × 0.41 / 2  =  0.000205
```

and it moves with the feed's spread and volatility, not with the strategy. The
author's table shows a 5× gap only because Stoikov quoted far away and filled
46× less often — not because anyone was better.

Mark-to-market PnL, in the same runs, differs by tens of USD and changes sign
with volatility:

![What each metric can and cannot tell apart](../img/synthetic-metrics.png)

### 2. The `"BOOK"`-fill blind spot puts strategies outside their own limits {#blind-spot-measured}

| | measured | stressed |
| --- | ---: | ---: |
| `"BOOK"` fills, share of all fills | 13–16 % | 27–34 % |
| Q-learning (author's settings): outside the ±0.1 BTC band while believing inside | **87.5 %** | 51.3 % |
| Q-learning (frozen) | 10.7 % | **75.2 %** |
| SARSA (frozen) | **65.2 %** | 58.7 % |
| worst gap between actual and believed inventory | 0.371 BTC | 0.495 BTC |
| Naive baseline | 0.5 % | 0.2 % |

![Believed vs actual inventory](../img/synthetic-inventory-blindspot.png)

`strategies/rl.py:297` only moves `self.inventory` when `execute == "TRADE"`, and
`environment/env.py:313` classifies any fill caused by the book crossing an order
as `"BOOK"`. So the RL agents spend **most of the window outside the position
band they are supposed to be enforcing, while their own books say they are
inside** — up to 0.495 BTC of divergence, five times the limit.

The naive baseline is the control: `BestPosStrategy` counts *every* fill
(`strategies/baselines.py:136–139`), and its divergence is ~0.2–0.5 %. (For the
naive rows the "believed" series plotted here is TRADE-only by construction and
is not that strategy's own counter.)

### 3. The state-space collapse reproduces on data the tables never saw {#collapse-reproduced}

| | Q-learning frozen | SARSA frozen |
| --- | --- | --- |
| distinct states visited (of 10,000) | 36 / 37 | 19 / 19 |
| decisions landing in an all-zero Q row | 72.9 % / 6.8 % | 0.0 % / 0.0 % |
| distinct greedy actions used | 17 / 17 | 15 / 15 |
| greedy action changed during the run | **0 of 36** / 0 of 37 | 0 of 19 / 0 of 19 |
| quotes at the touch on both sides | 77.1 % / 32.8 % | 2.7 % / 2.7 % |
| mean ask / bid level quoted (measured) | 0.62 / 0.59 | 1.69 / 1.72 |

The shipped tables were trained on one day of real data. Driven over a feed they
have never seen, they collapse onto **19–37 states** — the same order as the 71
ever trained ([Q-table forensics](../mechanics/qtable-forensics.md#the-tables-themselves)).
Up to 73 % of decisions land in rows that are entirely zero, where `np.argmax`
returns index 0 — action `(0, 0)`, quoting the touch, i.e. the naive baseline.

The policy itself is well-behaved once frozen: the greedy action per state never
changes mid-run (0 of 36), and the ~1 % of decisions that differ are exactly the
ε = 0.01 exploration branch.

### 4. The author's test run is not an evaluation — measured {#test-trains-measured}

Same table, run twice: once as `market_making.ipynb` constructs it
(`alpha = MIN_ALPHA = 0.01`), once with `alpha = 0`.

| | alpha = 0.01 (author's test) | alpha = 0 (frozen) |
| --- | --- | --- |
| visited states whose greedy action **changed** mid-run | **53 of 53** (measured), 45 of 47 (stressed) | 0 of 36 / 0 of 37 |
| largest change to any Q value during the run | **364** / 1,832 | 0.00 |
| distinct greedy actions used | 25 of 25 | 17 |

At the author's settings the greedy action of **every visited state changes
during the test window**, and Q values move by up to ~1,800 — because
`RLStrategy.update_model` (`strategies/rl.py:410`) calls `model.update`
unconditionally and only ε depends on `mode`. With the table frozen, not one
state changes its greedy action.

This is the sharpest confirmation of
[Reading the numbers §"The test run is not a frozen evaluation"](reading-the-numbers.md#test-not-frozen):
the numbers in the README's results table come from runs in which the policy was
still being rewritten.

### 5. The Stoikov baseline quotes 15–60 USD away from the mid {#stoikov-measured}

It filled **zero** times in both settings. Measured from its own quote log:

| | measured | stressed |
| --- | ---: | ---: |
| mean distance of a Stoikov quote from mid | **21.9 USD** | **86.3 USD** |
| median | 15.2 USD | 59.6 USD |
| quotes placed | 91,455 | 91,455 |
| fills | 0 | 0 |
| the book's five levels span | ≈ 0.08 USD | ≈ 0.08 USD |

`strategies/baselines.py:373–387` sets `sigma = np.std(last 500 mids)` and
multiplies by `sqrt(1/0.032)`, then the spread term is `gamma * sigma² * delta_t`.
The standard deviation of a *level series* is not a per-tick volatility, so σ
comes out roughly an order of magnitude too large, σ² two orders too large, and
the optimal spread lands hundreds of spreads wide — two orders of magnitude wider
than the book it quotes in. The quote distance scales with volatility exactly as
σ² predicts, which is the same phenomenon the author's own run shows: 360
Stoikov fills over 350,000 ticks, i.e. a strategy that fills only when the price
wanders out to it.

Combined with [Findings §8](findings.md#stoikov-grid) — the grid search never
updates `best_score`, so γ = 5, k = 5 is the last pair tried rather than the best —
the classical baseline this project measures itself against is quoting at
parameters that were never selected, at distances that make it nearly inactive.

### 6. Inventory: the naive baseline mean-reverts, the RL agents do not {#df-measured}

| Strategy | DF t (measured) | DF t (stressed) |
| --- | ---: | ---: |
| Naive | **−4.16** | **−4.11** |
| Q-learning (author's settings) | −2.87 | −1.98 |
| Q-learning (frozen) | −1.85 | −1.48 |
| SARSA (frozen) | −2.75 | −2.06 |

Against the 5 % critical value of ≈ −2.86: the **naive** baseline decisively
rejects a unit root — its inventory mean-reverts, because its own logic stops it
quoting the increasing side once it is at a limit
(`strategies/baselines.py:147–176`). None of the RL agents gets there: their
statistic sits at or above the threshold in both settings, and their inventory
standard deviation is 1.5–5× the naive baseline's.

That is a different result from the one the author reports (ADF p-values
0.32–0.82 on all four, i.e. nothing mean-reverts), and a plausible one: their
evaluation counts only `"TRADE"` fills when rebuilding inventory — the same blind
spot as §2 — so their inventory series is *not* the inventory the strategy
actually held.

Caveat on the statistic: `statsmodels` is not installed here, so this is the ADF
regression with **zero lags** and no trend, on a per-update series that is heavily
autocorrelated — a comparable signal, not the author's test.

## What this does *not* settle

- **No strategy "wins", and the ranking is not robust.** Mark-to-market PnL
  differs by tens of USD over a single 3.33 h window with one seed per setting,
  and it is *unstable*: the naive baseline is best at measured volatility
  (+14.27) and SARSA-frozen is essentially flat (+0.60), while the frozen
  Q-table — which topped both settings in the pre-recalibration run — is the
  **worst** now (−24.94). A 3× change in the feed's spread was enough to invert
  the ranking. Treat the MTM column as noise with a mean, not as an ordering.
- **Nothing about the author's own numbers.** Different data, different window.
  The training was not repeated; the tables are used as shipped.
- **Whether a repaired implementation would be profitable.** The fixes the
  findings point at — imbalance from sizes, a volatility bin range that isn't
  ~22,000× too wide, an accounting gate that counts `"BOOK"` fills, a reward
  whose scales are commensurate — each change the problem, and none was applied
  here. This page measures the repository as committed.
- **Costs that decide whether any of this is viable.** The simulator has no fee
  model. At the measured median spread of 0.41 USD on a 19,326 mid the whole
  spread is **0.21 bps**; a maker fee of even 1 bp is five times the entire edge,
  before adverse selection. Nothing in this repository — including anything on
  this page — is evidence that the strategy can be profitable at retail fees.

## Why the fill rate is not the author's

This feed fills far more often per snapshot than the author's day (132,892 fills
over 120,000 snapshots, against their 29,639 over 350,000 ticks). Two reasons,
both properties of the simulator rather than the strategies: trade prints are
generated *at* the book's levels, so a quote placed one tick ago is still at a
printable price, and there is no size and no queue position
([The simulator](../mechanics/simulator.md#the-fill-rules)). The fill *rate* is
therefore the least trustworthy output of this exercise, and the two volatility
settings exist to show how much the `"BOOK"` share — and hence the accounting
error — depends on price movement rather than on the strategy.

## Reproducing it

```bash
# from the repository root
python3 tools/fetch_repo.py      # the analysed repo (a dependency) -> deps/RL-Market-Making/

PY=python3                      # needs numpy, pandas, matplotlib
PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc $PY tools/run_comparison.py
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc $PY tools/make_comparison_figures.py
```

About nine minutes for both volatility settings on this machine; the raw numbers
land in `tools/out/comparison.json` and the equity/inventory paths in
`tools/out/paths.npz`. `PYTHONDONTWRITEBYTECODE=1` is not optional — the analysed
repository is read-only, and importing it otherwise drops `__pycache__` into it.
