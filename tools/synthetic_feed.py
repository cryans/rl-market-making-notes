"""A synthetic L2 feed at BTC/USDT scale, for exercising the analysed repo's code.

WHY THIS EXISTS
---------------
The analysed project (`CossonArthur/RL-Market-Making`) cannot be re-run here: its
notebooks need `lakeapi` to download a Crypto Lake sample day over the network,
and ~4.5 hours of CPU for its training. Its *strategies*, though, run against
nothing but `environment/env.py` and a list of `MarketEvent`s — so they can be
driven from a synthetic feed, which is what this module builds.

WHAT IT IS NOT
--------------
This is NOT the author's data and no number measured on it is comparable to a
number in the author's notebooks. It is a feed with the right *shape*.

The parameters below were revised on 2026-12-15 after the real sample day was
downloaded (`tools/fetch_data.py`) and measured. The first version of this file
took its numbers from a single event the author's notebook prints, which turned
out to be unrepresentative:

    quantity                     first version      measured on the real day
    --------------------------   ----------------   ---------------------------
    best bid/ask spread (USD)    1.31 (one print)   median 0.41, mean 0.426,
                                                    p90 0.88, p99 1.36, max 15.6
    vendor receive lag           250 ms (one print) median 4.65 ms, p99 7.3 ms
    per-tick mid vol             2.5e-5 .. 5e-5     std 1.79e-5 (~32 % annualised)
    trades per book snapshot     1.2                2.54
    top-level size (BTC)         exp(mean 0.4)      median 0.014, mean 0.127, p99 1.51
    update rate                  10/s               9.99/s

The 1.31 USD spread the notebook prints is roughly the 99th percentile of the
day, and the ~250 ms lag it prints is a ~p100 outlier; both are single snapshots
rather than the distribution. The feed below is drawn from the measured
distribution instead. It still simplifies trade placement (see the note on
`sweep_prob`).

Deterministic: one seed, one feed.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo import repo_dir  # noqa: E402

# The analysed repository is read-only; its modules are imported, never modified.
# It is a dependency, not part of this repository: `python3 tools/fetch_repo.py`
# clones it at the pinned commit into deps/RL-Market-Making/, and tools/repo.py
# finds it there (or beside this checkout).
REPO = repo_dir()
SHIM = Path(__file__).resolve().parent / "shim"  # minimal SortedDict for env.py

for p in (str(SHIM), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

from environment.env import MarketEvent, OrderBook, Trade  # noqa: E402

# ---------------------------------------------------------------------------
# Feed parameters, taken from the author's own notebook output where possible
# ---------------------------------------------------------------------------
START_TS = 1664582400.0   # 2022-10-01 00:00:00 UTC, the sample day
MID0 = 19325.8            # mean mid over the real day (range 19,160 - 19,484)
SPREAD_MEDIAN = 0.41      # measured median spread, USD
SPREAD_LOG_SIGMA = 0.55   # matches p90 ~0.88 and p99 ~1.36
SPREAD_MAX = 15.62        # measured max
TICK = 0.1                # measured 9.99 updates/s
RECV_LAG = 0.0047         # measured median vendor lag, 4.7 ms (p99 7.3 ms)
RECV_LAG_SIGMA = 0.0011
LEVELS = 5                # load_data(max_depth=5) in the notebook
SIZE_MEDIAN = 0.014       # measured median top-level size, BTC
SIZE_LOG_SIGMA = 2.0      # gives mean ~0.10, p99 ~1.5, as measured


def _size(rng) -> float:
    """Top-level size, BTC: lognormal with the measured median and tail."""
    s = SIZE_MEDIAN * float(np.exp(rng.normal(0.0, SIZE_LOG_SIGMA)))
    return round(max(0.00001, s), 5)


def make_feed(
    n_books: int = 120_000,
    seed: int = 20261215,
    mid_vol: float = 1.79e-5,
    trade_rate: float = 2.54,
    sweep_prob: float = 0.45,
) -> list[MarketEvent]:
    """Build (book, trade) events: a 5-level book every TICK, trades in between."""
    rng = np.random.default_rng(seed)

    mid = MID0
    t = START_TS
    events: list[MarketEvent] = []

    for _ in range(n_books):
        t += TICK
        mid *= 1.0 + rng.normal(0.0, mid_vol)
        spread = SPREAD_MEDIAN * float(np.exp(rng.normal(0.0, SPREAD_LOG_SIGMA)))
        spread = round(float(np.clip(spread, 0.01, SPREAD_MAX)), 2)

        best_bid = round(mid - spread / 2.0, 2)
        best_ask = round(best_bid + spread, 2)

        bids, asks = [], []
        bid_px, ask_px = best_bid, best_ask
        for _lvl in range(LEVELS):
            bids.append((bid_px, _size(rng)))
            asks.append((ask_px, _size(rng)))
            step_down = 0.01 * float(rng.choice([1, 1, 1, 2, 5]))
            step_up = 0.01 * float(rng.choice([1, 1, 1, 2, 5]))
            bid_px = round(bid_px - step_down, 2)
            ask_px = round(ask_px + step_up, 2)

        lag = max(0.0005, abs(float(rng.normal(RECV_LAG, RECV_LAG_SIGMA))))
        events.append(
            MarketEvent(t, t + lag, OrderBook(t, t + lag, asks, bids), None)
        )

        # Trades between this book and the next.
        n_trades = int(rng.poisson(trade_rate))
        for _k in range(n_trades):
            t_trade = t + float(rng.uniform(0.001, TICK - 0.001))
            lag_t = max(0.0005, abs(float(rng.normal(RECV_LAG, RECV_LAG_SIGMA))))
            if rng.random() < 0.5:  # a market buy, hitting the ask side
                lvl = 0 if rng.random() < sweep_prob else int(rng.integers(1, LEVELS))
                price = asks[min(lvl, LEVELS - 1)][0]
                side = "buy"
            else:                   # a market sell, hitting the bid side
                lvl = 0 if rng.random() < sweep_prob else int(rng.integers(1, LEVELS))
                price = bids[min(lvl, LEVELS - 1)][0]
                side = "sell"
            qty = round(max(0.001, rng.exponential(0.05)), 5)
            events.append(
                MarketEvent(t_trade, t_trade + lag_t, None,
                            Trade(t_trade, t_trade + lag_t, side, price, qty))
            )

    events.sort(key=lambda e: (e.exchange_ts, e.receive_ts))
    return events


if __name__ == "__main__":
    feed = make_feed(n_books=1000)
    books = [e for e in feed if e.orderbook is not None]
    trades = [e for e in feed if e.trade is not None]
    mids = [(b.orderbook.bids[0][0] + b.orderbook.asks[0][0]) / 2 for b in books]
    spreads = [b.orderbook.asks[0][0] - b.orderbook.bids[0][0] for b in books]
    print(f"{len(books)} books, {len(trades)} trades")
    print(f"mid: {mids[0]:.2f} -> {mids[-1]:.2f}")
    print(f"spread: mean {np.mean(spreads):.2f}, min {np.min(spreads):.2f}, "
          f"max {np.max(spreads):.2f}")
    print(f"levels per side: {len(books[0].orderbook.bids)}")
