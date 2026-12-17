#!/usr/bin/env python3
"""The shape of the data.

Types that mirror the two parquet tables, so that a calculation cannot pass around
a bare array and quietly lose track of what it holds. Every field names the
parquet column it carries **and** the unit it is in (`_ns`, `_ms`, `_usd`, `_btc`):
nanoseconds and milliseconds, BTC and USD, are the two mistakes this dataset invites
most, and a unit in the name is the cheapest way to make them impossible to mix.

Three layers, matching the three ways the data is used:

* **row types** — `Level`, `BookSnapshot`, `Trade`: one row, the way you would read a
  line of the file, or an Excel sheet.
* **column types** — `BookSeries`, `TradeSeries`, `MinuteBins`: the same rows as
  parallel arrays, because 863,465 `BookSnapshot` objects is not a thing to hold in
  memory.
* **result types** — `SpreadAndMid`, `MidMoves`, `DepthAtRow`, `MinuteVolume`,
  `BookCadence`, `TradeCadence`: what a page quotes. Both the numpy implementation
  (`measures.py`) and the SQL one (`sql_measures_*.py`) return these, which is what
  makes them comparable.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

F64 = NDArray[np.float64]
I64 = NDArray[np.int64]
B1 = NDArray[np.bool_]


# ============================================================== the row types

@dataclass(frozen=True, slots=True)
class Level:
    """One price level of the ladder: `bid_k_price` / `bid_k_size`."""

    price_usd: float
    size_btc: float


@dataclass(frozen=True, slots=True)
class BookSnapshot:
    """One row of the `book` table: the whole visible book at one instant.

    `bids` and `asks` are ordered outwards from the touch, so index 0 is the best
    price on that side. Nothing in the file states that; it is the one structural
    assumption the depth measures rest on.
    """

    ts_ns: int                       # timestamp            (exchange clock)
    receipt_ts_ns: int               # receipt_timestamp    (vendor clock)
    sequence_number: int             # the exchange's own book-event counter
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    @property
    def best_bid(self) -> Level:
        return self.bids[0]

    @property
    def best_ask(self) -> Level:
        return self.asks[0]

    @property
    def mid_usd(self) -> float:
        return (self.best_bid.price_usd + self.best_ask.price_usd) / 2.0

    @property
    def spread_usd(self) -> float:
        return self.best_ask.price_usd - self.best_bid.price_usd

    @property
    def levels(self) -> int:
        return len(self.bids)


@dataclass(frozen=True, slots=True)
class Trade:
    """One row of the `trades` table: one executed print.

    `side` is the **aggressor**: `"buy"` means someone lifted the offer. It is not
    the maker's side, and the file has no maker/taker flag beyond it.
    """

    ts_ns: int
    receipt_ts_ns: int
    trade_id: int
    side: str
    amount_btc: float
    price_usd: float


# =========================================================== the column types

@dataclass(frozen=True, slots=True)
class BookSeries:
    """The `book` table as columns — one `BookSnapshot` per index.

    Holds the five columns the measures need, plus the summed depth of the top
    levels that one chart plots. Sorted by `ts_ns`.
    """

    ts_ns: I64
    receipt_ts_ns: I64
    sequence_number: I64
    bid_usd: F64                     # bid_0_price
    ask_usd: F64                     # ask_0_price
    depth_btc: F64                   # sum of the top-N sizes, both sides

    def __len__(self) -> int:
        return int(self.ts_ns.size)

    @property
    def mid_usd(self) -> F64:
        return (self.ask_usd + self.bid_usd) / 2.0

    @property
    def spread_usd(self) -> F64:
        return self.ask_usd - self.bid_usd

    @property
    def lag_ms(self) -> F64:
        """Vendor lag per row: `receipt_timestamp - timestamp`."""
        return (self.receipt_ts_ns - self.ts_ns) / 1e6

    @property
    def gaps_ms(self) -> F64:
        """Gap to the previous snapshot, in milliseconds."""
        return np.diff(self.ts_ns) / 1e6


@dataclass(frozen=True, slots=True)
class TradeSeries:
    """The `trades` table as columns — one `Trade` per index, in file order."""

    ts_ns: I64
    receipt_ts_ns: I64
    amount_btc: F64
    price_usd: F64
    side: NDArray[np.str_] | None = None

    def __len__(self) -> int:
        return int(self.ts_ns.size)

    @property
    def lag_ms(self) -> F64:
        return (self.receipt_ts_ns - self.ts_ns) / 1e6

    @property
    def gaps_ms(self) -> F64:
        return np.diff(self.ts_ns) / 1e6


@dataclass(frozen=True, slots=True)
class LadderSeries:
    """The whole visible ladder per snapshot — **every** level the file carries.

    `BookSeries.depth_btc` sums the top few levels for one chart. This sums all of
    them and keeps the two sides apart, which is what says whether the top of the
    book can fill a given size at all — the question `depth_at_row` assumes the
    answer to.

    `bid_window_usd` and `ask_window_usd` are how far the furthest visible level sits
    from the mid: the width of the window the file shows.
    """

    ts_ns: I64
    mid_usd: F64
    bid_total_btc: F64               # sum of every visible bid level
    ask_total_btc: F64
    bid_window_usd: F64              # mid -> furthest visible bid
    ask_window_usd: F64
    levels: int                      # levels per side the file carries

    def __len__(self) -> int:
        return int(self.ts_ns.size)

    @property
    def thin_total_btc(self) -> F64:
        """The side that runs out first, per snapshot."""
        return np.minimum(self.bid_total_btc, self.ask_total_btc)

    @property
    def window_usd(self) -> F64:
        """The narrower of the two windows, per snapshot."""
        return np.minimum(self.bid_window_usd, self.ask_window_usd)


@dataclass(frozen=True, slots=True)
class MinuteBins:
    """The tape in one-minute bins of a single UTC day.

    `vol_btc`, `prints` and `vwap_usd` are indexed by minute of the day and hold one
    entry per minute; `in_day` marks which rows of the `TradeSeries` contributed
    (the file carries nine rows stamped just before midnight, which are **excluded**
    rather than clipped into minute 0).
    """

    vol_btc: F64
    prints: I64
    vwap_usd: F64
    in_day: B1

    @property
    def minutes(self) -> int:
        return int(self.vol_btc.size)

    @property
    def present(self) -> B1:
        """Which minutes have any prints at all."""
        return self.prints > 0


@dataclass(frozen=True, slots=True)
class MidMoveSeries:
    """The mid's move over one horizon — the series `mid_moves` reduces.

    One entry per snapshot that has a later snapshot to compare against: `ts_ns` is
    where the window opens and `move_usd` the absolute distance to the mid at the first
    snapshot at or after `t + horizon_s` (the **asof** join). A window with nothing late
    enough inside the file is dropped, which is what the SQL's `ASOF JOIN` does too —
    so the 1 s series has 863,455 entries, the 60 s one 862,865.
    """

    horizon_s: int
    ts_ns: I64
    move_usd: F64

    def __len__(self) -> int:
        return int(self.move_usd.size)


# =========================================================== the result types

@dataclass(frozen=True, slots=True)
class SpreadAndMid:
    """The spread and the mid over the day's snapshots (`spread_and_mid`)."""

    snapshots: int
    spread_median_usd: float
    spread_mean_usd: float
    spread_p90_usd: float
    spread_p99_usd: float
    spread_max_usd: float
    pct_le_half_usd: float           # share of snapshots with a spread of 0.5 USD or less
    mid_mean_usd: float


@dataclass(frozen=True, slots=True)
class MidMoves:
    """How far the mid moves over `seconds` (`mid_moves`)."""

    seconds: int
    threshold_usd: float
    windows: int
    median_usd: float
    p90_usd: float
    p99_usd: float
    worst_usd: float
    pct_ge_threshold: float          # share of windows moving at least the threshold


@dataclass(frozen=True, slots=True)
class Histogram:
    """Counts per bin — the shape of one column over the day.

    Bin *i* is `[edges_usd[i], edges_usd[i+1])`, so `edges_usd` has one entry more than
    `counts`. `over` counts the values at or beyond the last edge: the spread's tail
    past the cap. The mid histogram has no tail — its last edge is the top of the last
    occupied bin.
    """

    width_usd: float
    edges_usd: F64
    counts: I64
    over: int

    def __len__(self) -> int:
        return int(self.counts.size)

    @property
    def binned(self) -> int:
        """How many values fell inside the bins (the rest are `over`)."""
        return int(self.counts.sum())


@dataclass(frozen=True, slots=True)
class DepthCurveSide:
    """One side of one snapshot, walked outwards from the touch."""

    price_usd: F64
    size_btc: F64
    dist_usd: F64                    # distance from the mid, always positive
    cum_btc: F64                     # cumulative size, touch outwards


@dataclass(frozen=True, slots=True)
class DepthCurve:
    """One row's ladder as the two depth curves (`depth_curve`)."""

    row: int
    ts_ns: int
    mid_usd: float
    spread_usd: float
    bid: DepthCurveSide
    ask: DepthCurveSide


@dataclass(frozen=True, slots=True)
class DepthAtRow:
    """How far from the mid you must go to fill each target (`depth_at_row`)."""

    row: int
    mid_usd: float
    targets_btc: tuple[float, ...]
    bid_usd: tuple[float, ...]
    ask_usd: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class LadderCoverage:
    """What the visible levels can fill, and what they cannot (`ladder_coverage`).

    A reduction of `LadderSeries`: on how many snapshots the thinner side of the
    book holds less than a target at all. `rows_short` and `pct_short` are aligned
    positionally with `targets_btc`, as are `thin_side_median_btc` — what that side
    does hold, over the rows that come up short.
    """

    snapshots: int
    levels_visible: int              # levels per side the file carries
    targets_btc: tuple[float, ...]
    rows_short: tuple[int, ...]      # the walk runs off the end of the ladder
    pct_short: tuple[float, ...]
    thin_side_median_btc: tuple[float, ...]
    thin_side_median_all_btc: float  # the thinner side over every snapshot
    window_median_usd: float         # mid to the furthest visible level


@dataclass(frozen=True, slots=True)
class MinuteVolume:
    """BTC traded per minute over the day (`minute_volume`)."""

    n_minutes: int
    vol_median_btc: float
    vol_mean_btc: float
    vol_max_btc: float
    busiest_minute: str              # "HH:MM" UTC
    fewest_prints: int


@dataclass(frozen=True, slots=True)
class BookCadence:
    """What the book file keeps of the raw exchange stream (`book_cadence`)."""

    n: int
    gap_median_ms: float
    gap_p99_ms: float
    gap_max_ms: float
    share_within_1ms: float          # share of gaps within ±1 ms of 100 ms
    share_at_100ms: float
    share_at_101ms: float
    step_median: float               # sequence_number advance per snapshot
    step_mean: float
    step_max: float
    lag_median_ms: float
    lag_p99_ms: float
    retained_pct: float              # share of the exchange's events the file keeps


@dataclass(frozen=True, slots=True)
class TradeCadence:
    """Print timing and the vendor lag on the tape (`trade_cadence`)."""

    n: int
    gap_median_ms: float
    gap_p99_ms: float
    share_gap_le_1ms: float
    lag_median_ms: float
    lag_p99_ms: float
    distinct_ts: int


@dataclass(frozen=True, slots=True)
class GridStep:
    """The coarsest decimal grid the day's prices and sizes sit on (`grid_step`).

    `tick_usd` and `step_btc` are gcds, taken on int64 units of 1e-8 — the exchange's
    `tickSize` and `stepSize` hold on the day only if every value is a multiple of
    them, and `prices_off_tick` / `sizes_off_step` are the count that says so.
    """

    tick_usd: float
    step_btc: float
    prices: int
    sizes: int
    prices_off_tick: int
    sizes_off_step: int
    min_price_usd: float
    max_price_usd: float
    min_size_btc: float
    max_size_btc: float
