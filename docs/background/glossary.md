# Glossary

Terms as they are used *in this repository*, which is sometimes narrower than
the textbook meaning. Each entry says where it lives in the code.

## Market microstructure

**Best bid / best ask (the "touch")**
The highest bid and lowest ask currently quoted. Level 0 of each side of the
book. `update_best_positions()` derives them from the snapshot
(`environment/env.py:85–86`) and, for trade prints, ratchets them adversely
(`:100–105`).

**Spread**
`best_ask − best_bid`. **Median 0.41 USD** on the measured sample day (mean
0.426, p99 1.36, max 15.6) against a ~19,326 mid. The thing a
market maker is paid.

**Mid price**
`(best_bid + best_ask) / 2`. Appended to `price_history` on every book event
(`:190`), and the input to the volatility and RSI features.

**Inventory (position, `q`)**
How much of the asset you are holding right now: positive = long (you own BTC
you bought), negative = short, zero = flat. **It is the market maker's central
number**, because every fill moves it and an unbalanced inventory is a naked bet
on the price. In this repository the band is ±0.1 BTC (± ≈ 1,940 USD) and the
strategy's goal is to stay near 0 — the reward punishes being away from it
(`environment/env.py` has no hard stop; `strategies/rl.py:319–323` applies a
`−1000` penalty when the band is breached). A market maker is *paid* to take the
other side of impatient traders, so inventory is not a mistake — it is the
inventory you have not yet passed on to somebody else.
{: #inventory}

**Reservation price (`r`)**
The price at which you would be indifferent between holding your inventory and
unwinding it. Avellaneda–Stoikov write `r = mid − q·γ·σ²·(T−t)` — the mid pushed
away from you in proportion to what you are holding. Your two quotes straddle
`r`, not the mid. See
[The Avellaneda–Stoikov model](avellaneda-stoikov.md).

**Risk aversion (`γ`)**
A parameter of *you*, not of the market: how much you dislike holding risk. In
the paper's model the agent's utility is `−exp(−γ·wealth)`, so larger γ = more
afraid = wider quotes and a harder push against your inventory. Nothing about the
market tells you its value — it is a choice, or a backtest calibration.

**Arrival-decay (`k`)**
A parameter of the *market*: how quickly the rate of market orders (and so your
chance of being filled) falls as your quote moves away from the mid. The model
writes intensity `λ(δ) = A·e^{−k·δ}`. It is measurable — count how often a quote
at distance `d` would have filled — and the analysed repo never estimates it.

**Order book / L2 snapshot**
A list of `(price, size)` levels per side. `OrderBook` (`:33–:39`) holds whatever
depth `load_data(max_depth=...)` requested — 5 levels in the notebook, 19 by
default in the loader. **Levels, not prices**: level *k* is the *k*-th best price
at that instant.

**Book imbalance**
`(Σ bid size − Σ ask size) / (Σ bid size + Σ ask size)`, in `[-1, 1]`. Computed
by `utils/features.py:61`. **In this repository it is computed from prices, not
sizes** — see [Findings §1](../assessment/findings.md#imbalance-from-prices).

**Adverse selection**
The tendency of passive quotes to be filled by counterparties who know more. Not
modelled explicitly here; it shows up as the fact that trade-print fills arrive
when the price is moving against the order.

**Queue position**
Where an order sits among the other orders at the same price. **Not modelled.**
Any print at or through the price fills the whole order.

**Mark-out**
The mid price some time after a fill, minus the fill price — the standard
measure of whether a fill was a good one. Not computed anywhere in this
repository; proposed in [Reading the numbers](../assessment/reading-the-numbers.md#what-a-fair-comparison-would-need).

## The simulator

**`MarketEvent`**
One item of the captured feed: either an `OrderBook` snapshot or a `Trade`
print, never both (`environment/env.py:54–59`). The stream is time-ordered by
`compute_market_event()`.

**`exchange_ts` / `receive_ts`**
When the exchange stamped the event, and when the data vendor received it. The
gap on the measured sample day is **median 4.65 ms** (p99 7.3 ms) and is
preserved everywhere; the *simulator*
adds its own `market_event_latency` on top when it delivers a fill.

**`OwnTrade`**
A fill of the agent's own order. Carries `placing_ts`, `exchange_ts`,
`receive_ts`, `order_id`, `side`, `size`, `price`, and `execute ∈ {"BOOK",
"TRADE"}` (`:41–:51`).

**`execute`**
How the fill happened: `"TRADE"` = a trade print at or through the order's
price; `"BOOK"` = the opposing best price crossed the order. The distinction is
load-bearing — the agent and the evaluator both act only on `"TRADE"`.

**`Real_Data_Env`**
The simulator class (`:108`), built from a list of `MarketEvent`s plus two
latencies. `tick()` returns the next batch of updates for the strategy.

**Latency**
`execution_latency` = order request → exchange (`place_order` stamps
`ts + latency`); `market_event_latency` = exchange → strategy, applied to every
fill. The notebook uses 10 ns and 1 µs, in **seconds** despite docstrings that
say nanoseconds.

## The agent

**State / observation**
Four discretised features: inventory ratio, book imbalance, volatility, RSI
(`strategies/rl.py:151–157` for the binning, `:478–495` for the values).

**Action**
One of 25 pairs `(ask_level, bid_level)`, encoded as `ask_level * 5 + bid_level`
(`:140–149`). Action 0 is quote-the-touch; action 24 is deepest on both sides.

**Q-table**
A numpy array indexed by the state tuple plus the action id. `(10, 10, 10, 10,
25)` = 250,000 floats. Only 1,710 of them were ever updated — see
[Q-table forensics](../mechanics/qtable-forensics.md).

**ε-greedy**
With probability ε pick a random action, else the table's argmax. ε follows a
logistic schedule from 0.83 to a floor of 0.1 during training, and is 0.01 during
the test (`:399–406`, `:497–520`).

**Q-learning / SARSA**
Off-policy and on-policy tabular updates, `:42–50` and `:82–89`. The only
difference is whether the next state's value is read at its argmax or at the
action actually taken.

**Ensemble**
Four sequential training rounds whose Q-tables are averaged element-wise
(`market_making.ipynb` cells 14 and 16).

**`hold_time` / `delay`**
The agent places at most one bid/ask pair, waits for both to resolve, and
cancels anything older than `hold_time` (default `min(delay*5, 0.05)`). Both are
50 ms here, so quoting happens at most every 50 ms.

**Ratio `IR`**
`inventory_ratio` = `(Q − Q_min)/(Q_max − Q_min)`, so 0.5 means "flat" inside a
symmetric band (`utils/features.py:7–11`). The README writes the denominator as
`Q_max + Q_min`, which is zero for this project's ±0.1 band.
