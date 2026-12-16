# The venue's rules — Binance BTC/USDT

What the exchange **requires of an order**, and what the day's own numbers say about
it. Half of this page is a live API response; half is a measurement. The point is
the join: a rule only matters here if it is true of *this* symbol on *this* day.

It is a page about rules, not about the market —
[the book](dataset-book.md) and [the trades](dataset-trades.md) are the data, and
[the venue](binance.md) is who Binance is and what regulators have said about them.

## The rulebook, as fetched

| | |
| --- | --- |
| Endpoint | `GET (saved response)` |
| Fetched | (saved) |
| Exchange time | 1797427735223 (ms since the epoch) |
| Response | 5,428 bytes, sha256 `2744b9327ddea9a5…` |
| Saved | `tools/data/binance/exchangeInfo_BTCUSDT.json` — git-ignored, beside the sample |
| Symbol | `BTCUSDT` — BTC/USDT, status **TRADING** |

**This is today's rulebook, not 2022-10-01's.** Binance publishes no historical
`exchangeInfo`, so the two numbers that can be checked against the day are checked
below, and everything else here is what the venue says *now*.

## What an order has to satisfy

| Filter | Carries | What it means |
| --- | --- | --- |
| **PRICE_FILTER** | `tickSize` 0.01000000, `minPrice` 0.01000000, `maxPrice` 1000000.00000000 | every price is a multiple of `tickSize`, inside `[minPrice, maxPrice]` |
| **LOT_SIZE** | `stepSize` 0.00001000, `minQty` 0.00001000, `maxQty` 9000.00000000 | every quantity is a multiple of `stepSize`, inside `[minQty, maxQty]` |
| **ICEBERG_PARTS** | `limit` 100 | how many legs one iceberg order may be split into |
| **MARKET_LOT_SIZE** | `stepSize` 0.00000000, `minQty` 0.00000000, `maxQty` 259.24849615 | the size window for market orders (a different, tighter one) |
| **TRAILING_DELTA** | `minTrailingAboveDelta` 10, `maxTrailingAboveDelta` 2000, `minTrailingBelowDelta` 10, `maxTrailingBelowDelta` 2000 | the range of `trailingDelta` a trailing-stop order may carry |
| **PERCENT_PRICE_BY_SIDE** | `avgPriceMins` 5, `bidMultiplierUp` 1.2, `bidMultiplierDown` 0.5, `askMultiplierUp` 2, `askMultiplierDown` 0.8 | a limit price may not sit outside the band around that average — the fat-finger guard, and it is not symmetric |
| **NOTIONAL** | `minNotional` 5.00000000, `maxNotional` 9000000.00000000, `applyMinToMarket` True, `applyMaxToMarket` False, `avgPriceMins` 5 | an order must be worth at least `minNotional` in the quote asset (valued at the `avgPriceMins`-minute average) |
| **MAX_NUM_ORDERS** | `maxNumOrders` 200 | open orders on the symbol, per account |
| **MAX_NUM_ORDER_LISTS** | `maxNumOrderLists` 20 | order lists (OCO/OTO) per account |
| **MAX_NUM_ALGO_ORDERS** | `maxNumAlgoOrders` 5 | open algo orders per account |
| **MAX_NUM_ORDER_AMENDS** | `maxNumOrderAmends` 10 | amends one order may take |

The two that shape a maker's quotes: **`tickSize` 0.01000000** — a price
is a multiple of that and nothing finer — and **`stepSize` 0.00001000**
— a size likewise. `NOTIONAL` is the one that binds hardest at the small end:
**5 USDT**, applied to market orders too.

## Order types, and the one that matters for a maker

`LIMIT`, `LIMIT_MAKER`, `MARKET`, `STOP_LOSS`, `STOP_LOSS_LIMIT`, `TAKE_PROFIT`, `TAKE_PROFIT_LIMIT`

`LIMIT_MAKER` is the post-only order: Binance documents it as "a `LIMIT` order that
will be rejected if the order immediately matches and trades as a taker". It is the
only order type whose whole purpose is *not* to cross the spread, so it is the one a
market maker lives on — and a strategy that quotes with plain `LIMIT` is taking
liquidity it did not mean to take.

| flag | value |
| --- | --- |
| `isSpotTradingAllowed` | True |
| `isMarginTradingAllowed` | True |
| `quoteOrderQtyMarketAllowed` | True |
| `cancelReplaceAllowed` | True |
| `amendAllowed` | True |
| `defaultSelfTradePreventionMode` | `EXPIRE_MAKER` |
| `allowedSelfTradePreventionModes` | `EXPIRE_TAKER`, `EXPIRE_MAKER`, `EXPIRE_BOTH`, `DECREMENT`, `TRANSFER` |

Self-trade prevention is the rule a two-sided quoter trips: when your own bid and
ask would match each other, the engine expires a side (`EXPIRE_TAKER`,
`EXPIRE_MAKER`, `EXPIRE_BOTH`), decrements it (`DECREMENT`) or moves it (`TRANSFER`)
instead of printing. The symbol's default here is **`EXPIRE_MAKER`** — naming
the **maker**, so the resting quote is the one pulled, not the arriving order. Which
mode applies is a symbol *and account* setting, not a free choice per order.

## Rate limits

| What | Window | Limit |
| --- | --- | --- |
| REQUEST_WEIGHT | 1 minute | 6000 |
| ORDERS | 10 second | 100 |
| ORDERS | 1 day | 200000 |
| RAW_REQUESTS | 5 minute | 300000 |

A maker that re-quotes every 100 ms uses 600 requests a minute before it cancels
anything — the order limits, not the weight limit, are what a naive quoter hits.

## What the day confirms

The published constants above are for **now**. The day is 2022-10-01, and the only
check available is the data itself: take every price in the file and every size, and
find the coarsest grid they all sit on (the gcd of the values in units of 1e-8 — no
tolerance, no rounding).

| | Prices | Sizes |
| --- | ---: | ---: |
| Values | 3,917,138 | 2,190,208 |
| Coarsest grid every value sits on | **0.01** | **0.00001** |
| Values off that grid | 0 | 0 |
| Smallest | 19,159.42 | 0.00001 |
| Largest | 19,484.00 | 39.84923 |

*Prices are the 2,190,208 trade prices plus both sides of all 863,465 book
snapshots; sizes are the 2,190,208 trade sizes.*

**0.01** is `tickSize` and **0.00001** is `stepSize`, to the
digit — so those two constants held on 2022-10-01 and the API's statement of them
transfers to the day. It transfers for *these two* only: the notional floor and the
percent-price band are rules about **orders**, and an order is not something this
tape records.

## Dust: 22,528 prints below the minimum notional

The smallest print of the day is **0.00001 BTC ≈ 0.19
USDT** — 26× below the
5 USDT floor, and **1.0 %
of the day's 2,190,208 prints** are under it. No such order could have been
submitted. They exist because the floor applies when an order **enters** the book:
a 5 USDT resting order that gets partially filled down to its last
0.00001 BTC prints at 0.19 USDT, and the tape records the residual.

That is the difference between a rule and a fact. `NOTIONAL` constrains what you may
send; it does not constrain what can print. A simulation that filters its own fills
at 5 USDT would be modelling the rule and not the tape.

## The line the API does not carry: fees

There is no fee field in `exchangeInfo`. Binance's schedule is a web page, and an
account's own rate is behind the signed `GET /sapi/v1/asset/tradeFee`. So the number
is quoted from the published schedule, and what the *day* can say is how big the
thing it is charged against is:

| | |
| --- | ---: |
| Median quoted spread | 0.41 USD = **0.21 bps** |
| Half of it — what a maker captures on the median snapshot | **0.106 bps** |
| A fee of 10 bps (0.1000 %) per side — the standard retail spot tier | **94×** that half-spread |
| A maker + taker round trip at that tier (2 × 10 bps) | **189×** it |

The 10 bps is the standard retail tier as published, not a fetched number (25 %
comes off it with the BNB discount, and VIP tiers go lower); check
[Binance's fee schedule](https://www.binance.com/en/fee/schedule) for the tier in
force. The multiplier is the point and it does not depend on the tier being exactly
right: at the median snapshot the whole spread is 0.21 bps, so *any* fee
above 0.11 bps a side already exceeds what a maker can capture
on the median snapshot, and the usual retail fee is
94 times that. Whatever a strategy is charged, the fee
is the term that decides whether any of this is profitable, and it is the term this
data source does not contain.

## What this page cannot tell you

- **The rulebook as it stood on 2022-10-01** — `exchangeInfo` speaks only for now.
  The tick and the step are checked against the day above; the notional floor, the
  percent band and the rate limits are not, and are quoted as current.
- **Fees** — not in the API, not in the data; see above.
- **Matching priority.** Price-time is what this file's 2.19 M prints are consistent
  with, but it is not a field in `exchangeInfo` and nothing here proves it.
- **Halts, auctions, and per-account limits** — those are venue and account state,
  not symbol rules, and none of them appears in the day.

## Reproduce it

```bash
uv run python tools/fetch_market_rules.py             # fetch + measure + rewrite this page
uv run python tools/fetch_market_rules.py --offline   # re-derive from the saved response
```
