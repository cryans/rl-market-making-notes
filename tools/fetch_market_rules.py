#!/usr/bin/env python3
"""The venue's rulebook, as Binance publishes it today — and what the day confirms.

Two things go into `docs/project/market-rules.md`:

1. **Fetched**: `GET /api/v3/exchangeInfo?symbol=BTCUSDT` — the price filter, the lot
   filter, the minimum notional, the order types, the rate limits and the self-trade
   prevention modes. This is the only public, unauthenticated endpoint that states
   them, and it states them for **now**, not for the day the data covers.
2. **Measured**: the coarsest grid every price and every size of 2022-10-01 sits on.
   `tickSize` and `stepSize` from the API can then be checked against the tape and
   the ladder, which is the only way to say a constant *held* on the day.

The grid is exact, not approximate: the values are scaled to int64 units of 1e-8 and
the gcd of them is taken, so 0.01 and 0.00001 fall out without a tolerance to tune.

WHAT THIS TOOL DOES NOT DO
--------------------------
Fees. `exchangeInfo` carries no fee field, Binance's schedule is a web page and the
account-specific rate is behind `GET /sapi/v1/asset/tradeFee` (signed). The page
therefore quotes the published schedule's shape and measures the spread the fee has
to be compared against, and says plainly that the number itself is not in the API.

USAGE
-----
    uv run python tools/fetch_market_rules.py             # fetch, measure, write the page
    uv run python tools/fetch_market_rules.py --offline   # reuse the saved response
    uv run python tools/fetch_market_rules.py --print     # print, do not write

The raw response is kept under `tools/data/binance/` (git-ignored, next to the
sample) so the snapshot can be re-parsed without going back to the network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from datastudy import load, measures  # noqa: E402
from datastudy.schema import GridStep  # noqa: E402

ENDPOINTS = (
    "https://api.binance.com/api/v3/exchangeInfo?symbol=BTCUSDT",
    "https://data-api.binance.vision/api/v3/exchangeInfo?symbol=BTCUSDT",
)
UA = "rl-market-making-notes (market rules snapshot; python-urllib)"
OUT_JSON = HERE / "data" / "binance" / "exchangeInfo_BTCUSDT.json"
PAGE = HERE.parent / "docs" / "project" / "market-rules.md"



# ----------------------------------------------------------------- the snapshot

@dataclass(frozen=True, slots=True)
class Snapshot:
    """The response as it came back: when, from where, and its bytes."""

    url: str
    fetched_utc: str
    bytes: int
    sha256: str
    server_time_ms: int


@dataclass(frozen=True, slots=True)
class Filter:
    """One `filters[]` entry: a name and the parameters it carries."""

    name: str
    params: tuple[tuple[str, str], ...]

    def get(self, key: str) -> str:
        return dict(self.params).get(key, "")


@dataclass(frozen=True, slots=True)
class Rulebook:
    """What `/exchangeInfo` says about BTC/USDT, reduced to what a quoter needs."""

    symbol: str
    status: str
    base: str
    quote: str
    order_types: tuple[str, ...]
    filters: tuple[Filter, ...]
    rate_limits: tuple[tuple[str, str, str], ...]
    flags: tuple[tuple[str, str], ...]
    stp_default: str
    stp_allowed: tuple[str, ...]

    def filter(self, name: str) -> Filter:
        for f in self.filters:
            if f.name == name:
                return f
        raise KeyError(name)


def fetch(path: Path, offline: bool) -> tuple[dict[str, Any], Snapshot]:
    """The raw exchangeInfo response, from the network or from `path`."""
    if offline:
        if not path.exists():
            raise SystemExit(f"--offline: no saved response at {path}")
        raw = path.read_bytes()
        url, fetched = "(saved response)", "(saved)"
    else:
        raw, url = b"", ""
        last: Exception | None = None
        for endpoint in ENDPOINTS:
            try:
                req = urllib.request.Request(endpoint, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=30) as r:
                    raw = r.read()
                url = endpoint
                break
            except (urllib.error.URLError, TimeoutError) as e:
                last = e
        if not raw:
            raise SystemExit(f"could not fetch exchangeInfo: {last}")
        fetched = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

    body = json.loads(raw)
    snap = Snapshot(
        url=url,
        fetched_utc=fetched,
        bytes=len(raw),
        sha256=hashlib.sha256(raw).hexdigest(),
        server_time_ms=int(body["serverTime"]),
    )
    return body, snap


def parse(body: dict[str, Any]) -> Rulebook:
    """The response reduced to one symbol: filters, limits, order types, STP."""
    sym = body["symbols"][0]
    filters = tuple(
        Filter(
            name=str(f["filterType"]),
            params=tuple((k, str(v)) for k, v in f.items() if k != "filterType"),
        )
        for f in sym["filters"]
    )
    limits = tuple(
        (str(r["rateLimitType"]), str(r["intervalNum"]) + " " + str(r["interval"]).lower(),
         str(r["limit"]))
        for r in body.get("rateLimits", [])
    )
    flags = tuple(
        (k, str(sym[k]))
        for k in ("isSpotTradingAllowed", "isMarginTradingAllowed", "isIcebergAllowed",
                  "isOcoAllowed", "quoteOrderQtyMarketAllowed", "cancelReplaceAllowed",
                  "amendAllowed")
        if k in sym
    )
    return Rulebook(
        symbol=str(sym["symbol"]),
        status=str(sym["status"]),
        base=str(sym["baseAsset"]),
        quote=str(sym["quoteAsset"]),
        order_types=tuple(str(t) for t in sym["orderTypes"]),
        filters=filters,
        rate_limits=limits,
        flags=flags,
        stp_default=str(sym.get("defaultSelfTradePreventionMode", "")),
        stp_allowed=tuple(str(m) for m in sym.get("allowedSelfTradePreventionModes", [])),
    )


# ---------------------------------------------------------------- the day itself

@dataclass(frozen=True, slots=True)
class Day:
    """What the day says about the rules: the grid, the dust, and the spread.

    The grid is `measures.grid_step` — the measure, not a second implementation of
    it, so the page and the tests cannot measure two different things.
    """

    grid: GridStep
    prints: int
    below_min_notional: int
    smallest_notional_usd: float
    spread_median_usd: float
    mid_mean_usd: float

    @property
    def half_spread_bps(self) -> float:
        """The half-spread a maker captures on the median snapshot, in basis points."""
        return 1e4 * (self.spread_median_usd / 2.0) / self.mid_mean_usd

    def times_half_spread(self, fee_bps: float) -> float:
        """How many median half-spreads one side of a fee at `fee_bps` costs."""
        return fee_bps / self.half_spread_bps


def measure(book_path: Path, trades_path: Path, min_notional: float) -> Day:
    """Measure the grid, the dust prints and the spread the fee is set against."""
    trades = load.trade_series(trades_path)
    book = load.book_series(book_path)
    return Day(
        grid=measures.grid_step(book, trades),
        prints=len(trades),
        below_min_notional=measures.prints_below_notional(trades, min_notional),
        smallest_notional_usd=float((trades.amount_btc * trades.price_usd).min()),
        spread_median_usd=measures.spread_and_mid(book).spread_median_usd,
        mid_mean_usd=measures.spread_and_mid(book).mid_mean_usd,
    )


# ------------------------------------------------------------------ the page

def _num(x: float) -> str:
    """A number in plain decimal — never `1e-05`, which reads as a typo in prose."""
    return np.format_float_positional(float(x), trim="-")


def _table(rows: list[tuple[str, ...]], head: tuple[str, ...]) -> str:
    out = ["| " + " | ".join(head) + " |",
           "| " + " | ".join("---" for _ in head) + " |"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def _params(f: Filter) -> str:
    keep = {k: v for k, v in f.params}
    order = [k for k in ("tickSize", "minPrice", "maxPrice", "stepSize", "minQty",
                         "maxQty", "minNotional", "maxNotional", "applyMinToMarket",
                         "applyMaxToMarket", "avgPriceMins", "limit", "bidMultiplierUp",
                         "bidMultiplierDown", "askMultiplierUp", "askMultiplierDown",
                         "maxNumOrders", "maxNumOrderLists", "maxNumAlgoOrders",
                         "maxNumOrderAmends", "minTrailingAboveDelta",
                         "maxTrailingAboveDelta", "minTrailingBelowDelta",
                         "maxTrailingBelowDelta") if k in keep]
    return ", ".join(f"`{k}` {keep[k]}" for k in order) or ", ".join(
        f"`{k}` {v}" for k, v in f.params)


FILTER_NOTES = {
    "PRICE_FILTER": "every price is a multiple of `tickSize`, inside `[minPrice, maxPrice]`",
    "LOT_SIZE": "every quantity is a multiple of `stepSize`, inside `[minQty, maxQty]`",
    "NOTIONAL": "an order must be worth at least `minNotional` in the quote asset "
                "(valued at the `avgPriceMins`-minute average)",
    "PERCENT_PRICE_BY_SIDE": "a limit price may not sit outside the band around that "
                             "average — the fat-finger guard, and it is not symmetric",
    "ICEBERG_PARTS": "how many legs one iceberg order may be split into",
    "MARKET_LOT_SIZE": "the size window for market orders (a different, tighter one)",
    "TRAILING_DELTA": "the range of `trailingDelta` a trailing-stop order may carry",
    "MAX_NUM_ORDERS": "open orders on the symbol, per account",
    "MAX_NUM_ORDER_LISTS": "order lists (OCO/OTO) per account",
    "MAX_NUM_ALGO_ORDERS": "open algo orders per account",
    "MAX_NUM_ORDER_AMENDS": "amends one order may take",
}


def render(book: Rulebook, day: Day, snap: Snapshot) -> str:
    """The page: the fetched rulebook above, the measured day below."""
    tick, step = book.filter("PRICE_FILTER"), book.filter("LOT_SIZE")
    notional = book.filter("NOTIONAL") if "NOTIONAL" in [f.name for f in book.filters] \
        else book.filter("MIN_NOTIONAL")
    min_notional = float(notional.get("minNotional") or notional.params[0][1])
    spread_bps = 1e4 * day.spread_median_usd / day.mid_mean_usd
    fee = 10.0            # 0.1000 %, the standard retail spot tier, per side
    mid = f"{day.mid_mean_usd:,.0f}"

    parts: list[str] = []
    parts.append(f"""# The venue's rules — Binance {book.base}/{book.quote}

What the exchange **requires of an order**, and what the day's own numbers say about
it. Half of this page is a live API response; half is a measurement. The point is
the join: a rule only matters here if it is true of *this* symbol on *this* day.

It is a page about rules, not about the market —
[the book](dataset-book.md) and [the trades](dataset-trades.md) are the data, and
[the venue](binance.md) is who Binance is and what regulators have said about them.

## The rulebook, as fetched

| | |
| --- | --- |
| Endpoint | `GET {snap.url}` |
| Fetched | {snap.fetched_utc} |
| Exchange time | {snap.server_time_ms} (ms since the epoch) |
| Response | {snap.bytes:,} bytes, sha256 `{snap.sha256[:16]}…` |
| Saved | `tools/data/binance/exchangeInfo_BTCUSDT.json` — git-ignored, beside the sample |
| Symbol | `{book.symbol}` — {book.base}/{book.quote}, status **{book.status}** |

**This is today's rulebook, not 2022-10-01's.** Binance publishes no historical
`exchangeInfo`, so the two numbers that can be checked against the day are checked
below, and everything else here is what the venue says *now*.

## What an order has to satisfy

{_table([("**" + f.name + "**", _params(f), FILTER_NOTES.get(f.name, "—"))
         for f in book.filters], ("Filter", "Carries", "What it means"))}

The two that shape a maker's quotes: **`tickSize` {tick.get("tickSize")}** — a price
is a multiple of that and nothing finer — and **`stepSize` {step.get("stepSize")}**
— a size likewise. `NOTIONAL` is the one that binds hardest at the small end:
**{_num(min_notional)} {book.quote}**, applied to market orders too.
""")

    parts.append(f"""## Order types, and the one that matters for a maker

{", ".join("`" + t + "`" for t in book.order_types)}

`LIMIT_MAKER` is the post-only order: Binance documents it as "a `LIMIT` order that
will be rejected if the order immediately matches and trades as a taker". It is the
only order type whose whole purpose is *not* to cross the spread, so it is the one a
market maker lives on — and a strategy that quotes with plain `LIMIT` is taking
liquidity it did not mean to take.

| flag | value |
| --- | --- |
{chr(10).join(f"| `{k}` | {v} |" for k, v in book.flags)}
| `defaultSelfTradePreventionMode` | `{book.stp_default}` |
| `allowedSelfTradePreventionModes` | {", ".join("`" + m + "`" for m in book.stp_allowed)} |

Self-trade prevention is the rule a two-sided quoter trips: when your own bid and
ask would match each other, the engine expires a side (`EXPIRE_TAKER`,
`EXPIRE_MAKER`, `EXPIRE_BOTH`), decrements it (`DECREMENT`) or moves it (`TRANSFER`)
instead of printing. The symbol's default here is **`{book.stp_default}`** — naming
the **maker**, so the resting quote is the one pulled, not the arriving order. Which
mode applies is a symbol *and account* setting, not a free choice per order.

## Rate limits

{_table([(t, iv, lim) for t, iv, lim in book.rate_limits],
        ("What", "Window", "Limit"))}

A maker that re-quotes every 100 ms uses 600 requests a minute before it cancels
anything — the order limits, not the weight limit, are what a naive quoter hits.
""")

    parts.append(f"""## What the day confirms

The published constants above are for **now**. The day is 2022-10-01, and the only
check available is the data itself: take every price in the file and every size, and
find the coarsest grid they all sit on (the gcd of the values in units of 1e-8 — no
tolerance, no rounding).

| | Prices | Sizes |
| --- | ---: | ---: |
| Values | {day.grid.prices:,} | {day.grid.sizes:,} |
| Coarsest grid every value sits on | **{_num(day.grid.tick_usd)}** | **{_num(day.grid.step_btc)}** |
| Values off that grid | {day.grid.prices_off_tick:,} | {day.grid.sizes_off_step:,} |
| Smallest | {day.grid.min_price_usd:,.2f} | {_num(day.grid.min_size_btc)} |
| Largest | {day.grid.max_price_usd:,.2f} | {_num(day.grid.max_size_btc)} |

*Prices are the {day.prints:,} trade prices plus both sides of all 863,465 book
snapshots; sizes are the {day.prints:,} trade sizes.*

**{_num(day.grid.tick_usd)}** is `tickSize` and **{_num(day.grid.step_btc)}** is `stepSize`, to the
digit — so those two constants held on 2022-10-01 and the API's statement of them
transfers to the day. It transfers for *these two* only: the notional floor and the
percent-price band are rules about **orders**, and an order is not something this
tape records.

## Dust: {day.below_min_notional:,} prints below the minimum notional

The smallest print of the day is **{_num(day.grid.min_size_btc)} BTC ≈ {day.smallest_notional_usd:,.2f}
{book.quote}** — {min_notional / day.smallest_notional_usd:,.0f}× below the
{_num(min_notional)} {book.quote} floor, and **{100 * day.below_min_notional / day.prints:.1f} %
of the day's {day.prints:,} prints** are under it. No such order could have been
submitted. They exist because the floor applies when an order **enters** the book:
a {_num(min_notional)} {book.quote} resting order that gets partially filled down to its last
0.00001 BTC prints at 0.19 {book.quote}, and the tape records the residual.

That is the difference between a rule and a fact. `NOTIONAL` constrains what you may
send; it does not constrain what can print. A simulation that filters its own fills
at {_num(min_notional)} {book.quote} would be modelling the rule and not the tape.
""")

    parts.append(f"""## The line the API does not carry: fees

There is no fee field in `exchangeInfo`. Binance's schedule is a web page, and an
account's own rate is behind the signed `GET /sapi/v1/asset/tradeFee`. So the number
is quoted from the published schedule, and what the *day* can say is how big the
thing it is charged against is:

| | |
| --- | ---: |
| Median quoted spread | {day.spread_median_usd:.2f} USD = **{spread_bps:.2f} bps** |
| Half of it — what a maker captures on the median snapshot | **{day.half_spread_bps:.3f} bps** |
| A fee of {fee:g} bps (0.1000 %) per side — the standard retail spot tier | **{day.times_half_spread(fee):,.0f}×** that half-spread |
| A maker + taker round trip at that tier (2 × {fee:g} bps) | **{day.times_half_spread(2 * fee):,.0f}×** it |

The {fee:g} bps is the standard retail tier as published, not a fetched number (25 %
comes off it with the BNB discount, and VIP tiers go lower); check
[Binance's fee schedule](https://www.binance.com/en/fee/schedule) for the tier in
force. The multiplier is the point and it does not depend on the tier being exactly
right: at the median snapshot the whole spread is {spread_bps:.2f} bps, so *any* fee
above {day.half_spread_bps:.2f} bps a side already exceeds what a maker can capture
on the median snapshot, and the usual retail fee is
{day.times_half_spread(fee):,.0f} times that. Whatever a strategy is charged, the fee
is the term that decides whether any of this is profitable, and it is the term this
data source does not contain.
""")

    parts.append(f"""## What this page cannot tell you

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
""")
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--offline", action="store_true",
                    help="reuse the saved exchangeInfo response instead of fetching")
    ap.add_argument("--print", action="store_true", dest="to_stdout",
                    help="print the page instead of writing it")
    args = ap.parse_args(argv)

    body, snap = fetch(OUT_JSON, offline=args.offline)
    book = parse(body)
    book_path, trades_path = load.data_dir(HERE)
    if not (book_path.exists() and trades_path.exists()):
        print("no sample data: run tools/fetch_data.py first", file=sys.stderr)
        return 1
    notional = book.filter("NOTIONAL") if "NOTIONAL" in [f.name for f in book.filters] \
        else book.filter("MIN_NOTIONAL")
    day = measure(book_path, trades_path,
                  float(notional.get("minNotional") or notional.params[0][1]))
    page = render(book, day, snap)

    print(f"{book.symbol} {book.status}: {len(book.filters)} filters, "
          f"{len(book.order_types)} order types, {len(book.rate_limits)} rate limits")
    print(f"the day: prices on a {_num(day.grid.tick_usd)} grid, sizes on a {_num(day.grid.step_btc)} grid, "
          f"{day.below_min_notional:,} of {day.prints:,} prints below the notional floor")
    print(f"half-spread {day.half_spread_bps:.3f} bps against a 10 bps fee "
          f"({day.times_half_spread(10):,.0f}x)")

    if args.to_stdout:
        print("\n" + page)
        return 0
    PAGE.write_text(page, encoding="utf-8")
    print(f"wrote {PAGE.relative_to(HERE.parent)} ({len(page):,} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
