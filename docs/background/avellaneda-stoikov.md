# The Avellaneda–Stoikov model

Marco Avellaneda and Sasha Stoikov, *"High-frequency trading in a limit order
book"*, **Quantitative Finance 8(3)**, 217–224 (2008).

| | |
| --- | --- |
| **Read it here** | [**offline copy (PDF, 14 pages, 188 KB)**](../refs/avellaneda-stoikov-2008.pdf) — served from this site |
| Online | [author-hosted PDF (Cornell)](https://people.orie.cornell.edu/sfs33/LimitOrderBook.pdf) · [journal DOI 10.1080/14697680701381228](https://doi.org/10.1080/14697680701381228) |

The offline copy is the **author-hosted working-paper version dated 2006-10-05**
(the journal version is the 2008 typeset). It is kept here on purpose: a citation
that is only a URL is a citation that can rot. SHA-256
`7a53a062ce5786167b592c457975edf212656615f36d6eae148bf410e63858de`, re-fetchable
and re-verified with `python3 tools/fetch_refs.py`.

This is the textbook answer to the question the whole repository is about — *how
far from the mid price should I quote, given my inventory?* — and the baseline the
analysed repo implements in `strategies/baselines.py` (`StoikovStrategy`). It is
two formulas and four symbols. This page is what the symbols mean, what the model
assumes, and what the repo's implementation of it actually produces.

## The formulas

```text
reservation price   r_t = m_t − q · γ · σ² · (T − t)
optimal total spread  δ = γ · σ² · (T − t) + (2/γ) · ln(1 + γ/k)
your two quotes     bid = r_t − δ/2        ask = r_t + δ/2
```

| Symbol | Meaning | Where it comes from |
| --- | --- | --- |
| `m` | the mid price | the market |
| `q` | your [inventory](glossary.md#inventory) — BTC held, positive = long | you |
| `σ` | volatility of the mid, in USD per √time | measurable from the data |
| `T − t` | time left in your horizon | a modelling choice |
| `γ` | **your** [risk aversion](glossary.md#inventory) | a choice, not a measurement |
| `k` | how fast fills thin out with distance | measurable from the data |

Two lines, two ideas. The first formula says **quote around a price that your
inventory has pulled you away from**; the second says **how wide to straddle it**.

## In one picture

![The two quotes, flat and long: both move with inventory, the width stays put](../img/stoikov-quotes.png)

Read it top to bottom. With nothing in inventory (`q = 0`) your bid sits `δ/2`
below the mid and your ask `δ/2` above it — symmetric, earning the spread when
both fill. Hold some BTC (`q > 0`) and the centre moves **down**, so the ask comes
closer to the mid — you are easier to sell to — while the bid drops further away —
you are harder to buy from. The pair slides; it does not widen.

![Inventory slides both quotes; the width is constant](../img/stoikov-inventory.png)

That second chart is the whole idea in one line: **both quotes move by the same
amount as inventory changes** (the slope is `−γσ²(T−t)` per BTC), while the gap
between them — the `δ` you are earning — does not change at all.

## γ: what you are willing to lose to avoid losing

`γ` is a **preference**, not a fact about the market: how much you dislike holding
risk. In the paper the agent's utility is `−exp(−γ·wealth)`, so a bigger γ means
more afraid, which means wider quotes and a harder shove against inventory.

Nothing in the data tells you its value. You pick it, or you calibrate it against a
target risk appetite. **What the repo did:** grid-searched it over
{1, 5, 10, 50, 100} — with a loop that never stores the winning score, so the
value it kept, γ = 5, is simply the last pair tried
([Findings §8](../assessment/findings.md#stoikov-grid)). Treat it as a guess.

## k: a fact about the market, and measurable

`k` is the other kind of parameter. The model assumes the rate of market orders —
and so your chance of being filled — decays exponentially with distance from the
mid:

```text
fill intensity at distance δ:   λ(δ) = A · e^(−k · δ)
```

`k` big ⇒ fills vanish as soon as you step away from the touch; `k` small ⇒ you
can quote wide and still get hit. It is a property of the market, and it is
**estimable from the data**: count how often a quote at distance `d` would have
filled, and fit the decay. (The constant `A` is the arrival rate at the mid; it is
unidentifiable on its own and drops out of the optimal spread formula.)

The repo never estimates it — it grid-searches `k` over the same
{1, 5, 10, 50, 100}. The left panel below is what the parameter means; the right
panel is what the optimal spread does with it.

![k is the fill-decay rate; δ grows with risk aversion, shrinks as fills become plentiful](../img/stoikov-gamma-k.png)

Read the right panel's three marks:

- the **dashed amber line** is the spread the market actually quotes today:
  **0.41 USD** (median, measured);
- the **green dot** — γ = 5, k = 5 with a *correct* σ and a one-tick horizon
  (`T − t = 0.1 s`) — lands at **δ = 0.88 USD**. Same order as the market: a
  sensible quote;
- the **red dot** is the same model with the σ the repo actually computes:
  **δ ≈ 30 USD**, i.e. a 15 USD half-spread. That is exactly what its baseline
  quotes — measured median distance 15.2 USD — and why it filled **zero** times
  ([A fair comparison §5](../assessment/a-fair-comparison.md#stoikov-measured)).

The whole error is in `σ`: the repo computes `std(last 500 mid levels) *
sqrt(1/0.032)` = **7.7 USD**, where the day's true volatility is **1.09 USD/√s** —
seven times too big, and therefore fifty times too big inside `σ²`.

## The assumptions behind it

All of these are needed for the two formulas to be optimal, and each one is a place
where reality (and this repository) differs:

| Assumption | In the paper | Here |
| --- | --- | --- |
| mid price process | arithmetic Brownian motion, constant `σ`, no drift | fine — `σ` measured per tick |
| market-order arrivals | Poisson, intensity `λ(δ) = A·e^{−k·δ}` | assumed, never estimated |
| your utility | exponential (CARA): `−exp(−γ·wealth)` | not modelled |
| horizon | finite `T`, so `(T − t)` shrinks with time | replaced by a constant `0.1 s` |
| what you may do | quote one bid and one ask, continuously | one pair at a time, re-quoted every 50 ms |
| latency and queue | none: your quote is simply there | latency modelled; **no queue position** |
| fees | none | none |
| adverse selection | captured only by the arrival process | not modelled separately |

So the model is not wrong here — it is **uncalibrated**. Every symbol it needs can
be measured from the data on this site, nobody measured any of them, and the one
that was mis-measured (σ) is the one that decides the answer.

## Using it as a baseline — the checklist

1. **`σ` from returns**, not from the standard deviation of price levels: the
   per-tick relative volatility of this day is 1.79e-5, i.e. ≈ 1.09 USD/√s.
2. **`T − t` is a choice.** The paper's horizon is a session; the repo uses
   `delta_t = 0.1 s`, one tick. It scales `δ` *and* the inventory shift linearly —
   pick it deliberately and re-scale `γ`, because `γ` and `(T − t)` are not
   separately identifiable from each other in the formulas.
3. **`k` from the fill curve** — the one number that says whether quoting wide is
   cheap or fatal.
4. **`γ` as a risk choice**, then sanity-check that the resulting `δ` is
   *comparable to the market's spread*. If `δ` comes out 30 USD when the market
   quotes 0.41, the model is not quoting — it is sitting out.

Related: [Market making, Stoikov, and why RL](market-making.md) ·
[Glossary](glossary.md) · [A fair comparison §5, where the baseline was
measured](../assessment/a-fair-comparison.md#stoikov-measured).
