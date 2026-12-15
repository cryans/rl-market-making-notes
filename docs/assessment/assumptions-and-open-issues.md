# What this assumes, and what is still open

Everything on this site rests on assumptions. Some are the analysed repository's,
some are the data's, and some are ours. They are collected here in one place, with
the numbers that bound them — then what is still unanswered.

## The data {#the-data}

- **The book is a 10 Hz sample, not the exchange's stream.** 863,465 snapshots for
  the day; 98 % of consecutive gaps are within ±1 ms of 100 ms (94.5 % at 100.0 ms,
  5.5 % at 101.0 ms, mean 100.06, max 300). `sequence_number` advances a median of
  **22 per snapshot** — the raw Binance book carried ≈ 29.6 million updates that
  day and this file keeps **2.9 %** of them. Anything that happened between two
  snapshots is invisible: a price that crossed and came back inside 100 ms did not
  happen, as far as the robot is concerned. Trades are the exception — they are
  genuine event-driven prints (median gap 1 ms, 2.19 m a day).
- **One symbol, one exchange, one day**: BTC-USDT, Binance, 2022-10-01. Nothing
  here is a claim about another day, another pair, or another venue.
- **Two clocks in every row.** `timestamp` is the exchange's, `receipt_timestamp`
  the vendor's — median **4.65 ms** apart (p99 7.3 ms, max hundreds of ms in the
  opening seconds). The simulator replays on the *receive* clock, so the robot is
  always trading on slightly stale information, as it would be in reality.
- **No fees, no funding, no borrow.** The whole spread is 0.21 bps; a 1 bp maker
  fee is **5× the edge**. The author's simulator charges nothing.

## The simulator

The fill rule, and what it quietly assumes ([the fill rules](../mechanics/simulator.md#the-fill-rules)):

| assumption | what it means | bound |
| --- | --- | --- |
| **no size, no queue** | any print, of any size, fills our whole 0.001 BTC order | optimistic: at the touch the median resting size is 0.0142 BTC — 14× our order |
| **no partial fills** | an order is either untouched or completely done | — |
| **no market impact** | our quotes never move the book | plausible at 0.001 BTC (see liquidity below) |
| **fills at our own price** | a resting order fills at `order.price`, not at the book's | flattering by up to the spread |
| **crossing fills at the book's price** | a just-placed crossing order fills at `best_ask`/`best_bid` | the learned policies cannot place one |
| **the label rule** | `"BOOK"` when the book crosses the quote (checked first), `"TRADE"` when a print reaches it | one line of code decides it, and the strategy counts only `"TRADE"` |
| **latency** | 10 ns to the exchange, 1 µs to learn of a fill | 4–5 orders of magnitude below the 100 ms sampling interval, so immaterial here |

## Liquidity — how small the robot is

| | |
| --- | --- |
| top-of-book size (median) | **0.0142** BTC bid / **0.0146** ask ≈ 275 USD |
| top-5 depth, both sides (median) | **≈ 1.9 BTC** ≈ 18,200 USD (p10 0.08, p90 2.7) |
| the robot's order | **0.001 BTC** ≈ 19 USD — **7 %** of a median top-of-book level, **0.11 %** of the median top-5 depth |
| median print | **0.0100 BTC** (193 USD) — ten times the robot's order |
| largest print of the day | **39.85 BTC** (770,000 USD) |
| the five levels a quote can use | a median span of **0.42 USD** — about one spread |

So the robot is small: a 0.001 BTC order is a fraction of one book level and a
tenth of a median print, and the "no impact" assumption is credible at that size.
Two caveats follow. The fill rule still ignores size entirely, so **queue
position is not modelled at all** — at the touch the resting size is 14× the
robot's order, which means a real order there would be behind a lot of other
people's. And the whole five-level ladder that the action space can quote in is
about one spread wide: the model's "quote further from the mid" has nowhere to go
([the actions](../mechanics/observation-action-reward.md#action-how-deep-to-quote-on-each-side)).

## The accounting

- **The position is believed, not observed** — the strategy counts only `"TRADE"`
  fills (`strategies/rl.py:297`). Measured on the day, that is 6.9 % of fills
  invisible; the believed and real positions part by up to **1.06 BTC**, and the
  real one sits outside the ±0.1 BTC band while the believed one reports inside
  for **75.5 %** of the day ([one decision,
  walked through](../mechanics/one-decision.md#6-how-the-position-is-built-in-the-codes-own-terms)).
- **"Mean PnL" is per-fill spread capture**, not profit — it is `size × spread / 2`
  whatever the strategy does ([reading the numbers](reading-the-numbers.md)).
- **Every result here is one window, one seed** — no strategy is claimed to win.

## What is still open

| open | why it matters | state |
| --- | --- | --- |
| the RL agent's own full-day believed-vs-actual run | the day-wide numbers are the BestPos/Stoïkov rules; the RL was traced on a prefix | to do |
| walk-forward on 2022-10-02 / 10-03 | the only genuine out-of-sample test; the sample holds both days | needs a `--days` fetch |
| re-running the author's notebooks | everything attributed to the author is *author-reported* | `lakeapi`, `statsmodels`, `seaborn` are not installed; ~4.5 h of CPU |
| the design question | should the position be *added* to the state (finer bins, a limits term) or is the fix simply to count every fill? | open, both defensible |
| the action space cannot cross the spread | so the crossing-fill rule — and the model's δ — is unreachable from the learned policy | a finding, not a bug to fix |
| the state collapses to two features | book imbalance is a constant, volatility is always bin 0 → 71 of 10,000 cells ever visited | a finding |

## Read next

- [One decision, walked through](../mechanics/one-decision.md) — the position, in the code's own terms
- [A fair comparison, actually run](a-fair-comparison.md) — what was measured and how
- [Findings](findings.md) — the eleven defects, with `file:line`
