#!/usr/bin/env python3
"""The calculations.

Pure functions over the types in `schema.py`: no paths, no file handling, no bare
arrays. `load.py` reads the parquet; this module only reduces what it produced.

The four published measures are `spread_and_mid`, `mid_moves`, `depth_at_row` and
`minute_volume`. `depth_curve`, `mid_move_series`, `minute_bins`, `book_cadence` and
`trade_cadence` produce the series the charts draw and the numbers the pages quote;
the measures are reductions of them, so a chart and a sentence cannot disagree.

Each measure has a `datastudy/sql_measures_<measure>.sql` query and a `.py` runner
beside it; both return the same result types. `tests/test_measures.py` asserts that the
two agree — and that both are right, against a fixture worked out by hand.

`spread_histogram` and `mid_histogram` are the distribution rather than a summary: the
shape of the spread in 0.05 USD bins (binned in whole ticks) and of the mid in 1.00 USD
bands. Both are implemented twice as well, and compared bin for bin.

`grid_step` and `prints_below_notional` are what the venue's rules page measures off
the same series: the tick and the step the day obeys, and the prints that are smaller
than an order is allowed to be.

Every float is **unrounded**, so the comparison between implementations is not
hidden by rounding. The pages round.
"""
from __future__ import annotations

from statistics import median

import numpy as np

from datastudy.schema import (BookCadence, BookSeries, BookSnapshot, DepthAtRow, DepthCurve,
                    DepthCurveSide, GridStep, Histogram, LadderCoverage, LadderSeries,
                    MidMoveSeries, MidMoves, MinuteBins, MinuteVolume, SpreadAndMid,
                    TradeCadence, TradeSeries)

DAY_START_NS: int = 1664582400000000000      # 2022-10-01 00:00:00 UTC
DAY_END_NS: int = 1664668800000000000        # 2022-10-02 00:00:00 UTC
NOON_NS: int = DAY_START_NS + 12 * 3600 * 10**9    # 12:00:00 UTC — the moment the pages quote
MINUTE_NS: int = 60 * 10**9
MINUTES_PER_DAY: int = 1440

TARGETS_BTC: tuple[float, ...] = (0.5, 1.0, 2.0)

# The distribution. The spread is binned in whole **ticks** — 5 of them, 0.05 USD —
# because the day's prices sit on the 0.01 grid (`grid_step` measures it) and binning
# `spread / 0.05` instead puts values on the wrong side of a boundary. The tail past
# 2.00 USD is counted rather than binned; the mid is binned in 1.00 USD bands, which
# need no grid because the mid is an average, not a price.
TICK_USD: float = 0.01
SPREAD_BIN_TICKS: int = 5
SPREAD_CAP_TICKS: int = 200
MID_BIN_USD: float = 1.0


# ================================================================== the series

def row_at(book: BookSeries, ts_ns: int) -> int:
    """The row of the first snapshot at or after `ts_ns` — an asof lookup, the same
    `searchsorted(side="left")` `mid_move_series` does.

    The pages name their row by its index (431,744 on this day) and the charts draw it,
    but the index is not what was chosen: the moment was — `NOON_NS`, 12:00:00 UTC — and
    on a 10 Hz grid the row follows from it. 431,744 is what this returns for noon.
    """
    return int(np.searchsorted(book.ts_ns, np.int64(ts_ns), side="left"))


def minute_bins(trades: TradeSeries) -> MinuteBins:
    """The tape in one-minute bins of the day.

    Rows stamped outside the day are **excluded**, not clipped: the file carries
    nine at 2022-09-30 23:59:59.989, and clipping them into minute 0 makes minute 0
    disagree with the SQL, which filters them out.
    """
    ts = trades.ts_ns
    in_day = (ts >= DAY_START_NS) & (ts < DAY_END_NS)
    idx = ((ts[in_day] - DAY_START_NS) // MINUTE_NS).astype(np.int64)

    amount = trades.amount_btc[in_day]
    price = trades.price_usd[in_day]
    vol = np.bincount(idx, weights=amount, minlength=MINUTES_PER_DAY)
    prints = np.bincount(idx, minlength=MINUTES_PER_DAY)
    notional = np.bincount(idx, weights=amount * price, minlength=MINUTES_PER_DAY)
    with np.errstate(invalid="ignore", divide="ignore"):
        vwap = np.where(vol > 0, notional / np.maximum(vol, 1e-12), np.nan)

    return MinuteBins(vol_btc=vol, prints=prints, vwap_usd=vwap, in_day=in_day)


def depth_curve(snapshot: BookSnapshot, row: int = 0) -> DepthCurve:
    """One row's ladder, walked outwards from the touch.

    `dist_usd` is always positive; the chart negates the bid side so the two curves
    straddle the mid and the gap at zero is the spread.
    """
    mid = snapshot.mid_usd

    def side(levels: tuple) -> DepthCurveSide:
        price = np.array([lv.price_usd for lv in levels], dtype=float)
        size = np.array([lv.size_btc for lv in levels], dtype=float)
        return DepthCurveSide(price_usd=price, size_btc=size,
                              dist_usd=np.abs(price - mid), cum_btc=np.cumsum(size))

    return DepthCurve(row=row, ts_ns=snapshot.ts_ns, mid_usd=mid,
                      spread_usd=snapshot.spread_usd,
                      bid=side(snapshot.bids), ask=side(snapshot.asks))


def mid_move_series(book: BookSeries, seconds: int) -> MidMoveSeries:
    """The mid's move over `seconds`, one entry per window — what `mid_moves` reduces.

    The horizon is an **asof** join: for each snapshot, the first snapshot at or after
    `t + seconds`. A snapshot with no later one inside the file is dropped, which is
    what the SQL's `ASOF JOIN` does too.
    """
    ts, mid = book.ts_ns, book.mid_usd
    j = np.searchsorted(ts, ts + np.int64(int(seconds) * 10**9), side="left")
    keep = j < ts.size
    return MidMoveSeries(horizon_s=int(seconds), ts_ns=ts[keep],
                         move_usd=np.abs(mid[j[keep]] - mid[keep]))


# ================================ the four published measures (reductions)

def spread_and_mid(book: BookSeries) -> SpreadAndMid:
    """Spread and mid over the day's snapshots."""
    spread, mid = book.spread_usd, book.mid_usd
    return SpreadAndMid(
        snapshots=len(book),
        spread_median_usd=float(np.median(spread)),
        spread_mean_usd=float(spread.mean()),
        spread_p90_usd=float(np.percentile(spread, 90)),
        spread_p99_usd=float(np.percentile(spread, 99)),
        spread_max_usd=float(spread.max()),
        pct_le_half_usd=float(100 * (spread <= 0.5).mean()),
        mid_mean_usd=float(mid.mean()),
    )


def spread_histogram(book: BookSeries, bin_ticks: int = SPREAD_BIN_TICKS,
                     cap_ticks: int = SPREAD_CAP_TICKS) -> Histogram:
    """The shape of the spread: how many snapshots sit in each bin of the tick grid.

    Bins are whole ticks — `round(spread / 0.01)` first, then integer division — so the
    bin edge cannot land either side of a value the way `spread / 0.05` can: 0.15 USD is
    2.9999999999999996 bins of 0.05 and would fall in the bin below its own. The tail
    past `cap_ticks` is counted in `over` rather than binned.
    """
    ticks = np.rint(book.spread_usd / TICK_USD).astype(np.int64)
    bin_of = ticks // bin_ticks
    bins = cap_ticks // bin_ticks
    inside = bin_of < bins
    width_usd = bin_ticks * TICK_USD
    return Histogram(
        width_usd=width_usd,
        edges_usd=np.arange(bins + 1) * width_usd,
        counts=np.bincount(bin_of[inside], minlength=bins).astype(np.int64),
        over=int((~inside).sum()),
    )


def mid_histogram(book: BookSeries, bin_usd: float = MID_BIN_USD) -> Histogram:
    """The shape of the mid: how long the price spent in each `bin_usd` band.

    The bands start at the bottom of the lowest occupied one and end one past the top,
    so every snapshot is inside a bin and `over` is zero. The mid is an average and not
    a quoted price, so there is no tick grid to bin on.
    """
    band_of = np.floor(book.mid_usd / bin_usd).astype(np.int64)
    lo, hi = int(band_of.min()), int(band_of.max())
    return Histogram(
        width_usd=float(bin_usd),
        edges_usd=np.arange(lo, hi + 2) * bin_usd,
        counts=np.bincount(band_of - lo, minlength=hi - lo + 1).astype(np.int64),
        over=0,
    )


def mid_moves(book: BookSeries, seconds: int,
              threshold_usd: float | None = None) -> MidMoves:
    """How far the mid moves over `seconds`, and how often that beats the spread.

    A reduction of `mid_move_series`: the windows the chart draws are the windows this
    counts, so a plotted curve and a printed percentage cannot disagree.

    The threshold is the **median spread of the same book** — the reference "did it move
    further than the spread" is measured against — unless the caller passes one. It is
    derived, not declared: on another day the percentage would follow that day's spread
    rather than a number typed into this file.
    """
    move = mid_move_series(book, seconds).move_usd
    threshold = float(np.median(book.spread_usd)) if threshold_usd is None \
        else float(threshold_usd)

    return MidMoves(
        seconds=int(seconds),
        threshold_usd=threshold,
        windows=int(move.size),
        median_usd=float(np.median(move)),
        p90_usd=float(np.percentile(move, 90)),
        p99_usd=float(np.percentile(move, 99)),
        worst_usd=float(move.max()),
        pct_ge_threshold=float(100 * (move >= threshold).mean()),
    )


def depth_at_row(snapshot: BookSnapshot, row: int = 0,
                 targets: tuple[float, ...] = TARGETS_BTC) -> DepthAtRow:
    """How far from the mid you must go to fill each target, walking the book.

    This is the **step** definition: the distance to the first price level at which
    the cumulative resting size reaches the target. Linear interpolation between
    levels gives a different — and wrong — answer for a book you walk, not average.

    The walk assumes the target is reachable: if the whole visible ladder holds less
    than the target, `searchsorted` returns one past the last level and the index
    below raises `IndexError`. `ladder_coverage` counts the rows where that happens.
    """
    curve = depth_curve(snapshot, row)

    def distances(side: DepthCurveSide) -> tuple[float, ...]:
        return tuple(float(side.dist_usd[int(np.searchsorted(side.cum_btc, target))])
                     for target in targets)

    return DepthAtRow(row=row, mid_usd=curve.mid_usd, targets_btc=tuple(targets),
                      bid_usd=distances(curve.bid), ask_usd=distances(curve.ask))


def ladder_coverage(ladder: LadderSeries,
                    targets: tuple[float, ...] = TARGETS_BTC) -> LadderCoverage:
    """How often the visible ladder cannot fill a target at all.

    `depth_at_row` walks the levels the file carries and assumes the walk reaches
    the target. It does not always: the top 20 levels hold less than 2 BTC on one
    side in 9 % of the snapshots. The thin side is the side that runs out first, so a
    snapshot is one number — `min(bid_total_btc, ask_total_btc)` — and a target is
    *short* when that number is below it.

    Three numbers per target and nothing clever: how many snapshots are short, what
    share of the day that is, and what the thin side holds on those rows.
    `sql_measures_ladder_coverage.py` groups by target to produce the same three.
    """
    thin = ladder.thin_total_btc.tolist()
    snapshots = len(thin)

    def median_of(values: list[float]) -> float:
        return median(values) if values else float("nan")

    rows = []
    for target in targets:
        short = [btc for btc in thin if btc < target]
        rows.append((len(short),
                     100.0 * len(short) / snapshots if snapshots else float("nan"),
                     median_of(short)))

    return LadderCoverage(
        snapshots=snapshots,
        levels_visible=int(ladder.levels),
        targets_btc=tuple(targets),
        rows_short=tuple(r[0] for r in rows),
        pct_short=tuple(r[1] for r in rows),
        thin_side_median_btc=tuple(r[2] for r in rows),
        thin_side_median_all_btc=median_of(thin),
        window_median_usd=median_of(ladder.window_usd.tolist()),
    )


def minute_volume(bins: MinuteBins) -> MinuteVolume:
    """BTC traded per minute over the day, and the busiest minute."""
    present = bins.present
    vol = bins.vol_btc
    busiest = int(np.argmax(vol))

    return MinuteVolume(
        n_minutes=int(present.sum()),
        vol_median_btc=float(np.median(vol[present])),
        vol_mean_btc=float(vol[present].mean()),
        vol_max_btc=float(vol.max()),
        busiest_minute=f"{busiest // 60:02d}:{busiest % 60:02d}",
        fewest_prints=int(bins.prints[present].min()),
    )


# ====================================================== the data-quality series

def book_cadence(book: BookSeries) -> BookCadence:
    """What the book file keeps of the raw exchange stream."""
    gaps = book.gaps_ms
    step = np.diff(book.sequence_number)
    lag = book.lag_ms
    return BookCadence(
        n=len(book),
        gap_median_ms=float(np.median(gaps)),
        gap_p99_ms=float(np.percentile(gaps, 99)),
        gap_max_ms=float(gaps.max()),
        share_within_1ms=float(100 * (np.abs(gaps - 100) <= 1).mean()),
        share_at_100ms=float(100 * (np.round(gaps, 3) == 100.0).mean()),
        share_at_101ms=float(100 * (np.round(gaps, 3) == 101.0).mean()),
        step_median=float(np.median(step)),
        step_mean=float(step.mean()),
        step_max=float(step.max()),
        lag_median_ms=float(np.median(lag)),
        lag_p99_ms=float(np.percentile(lag, 99)),
        retained_pct=float(100 * len(book)
                           / (book.sequence_number[-1] - book.sequence_number[0])),
    )


def trade_cadence(trades: TradeSeries) -> TradeCadence:
    """Print timing and the vendor lag on the tape."""
    gaps = trades.gaps_ms
    lag = trades.lag_ms
    return TradeCadence(
        n=len(trades),
        gap_median_ms=float(np.median(gaps)),
        gap_p99_ms=float(np.percentile(gaps, 99)),
        share_gap_le_1ms=float(100 * (gaps <= 1).mean()),
        lag_median_ms=float(np.median(lag)),
        lag_p99_ms=float(np.percentile(lag, 99)),
        distinct_ts=int(np.unique(trades.ts_ns).size),
    )


# ==================================================== the venue's rules, measured

GRID_UNITS: int = 10**8      # the scale the gcd is taken in: 1e-8, finer than any leg


def _gcd_step(values: np.ndarray) -> tuple[float, int]:
    """The coarsest decimal grid `values` sit on, and how many miss it.

    Scale to int64 units of 1e-8 and take the gcd: 19312.04 and 19312.95 have a gcd
    of 0.01 whatever their float representation looks like, with no epsilon to pick.
    """
    units = np.rint(values * GRID_UNITS).astype(np.int64)
    step = int(np.gcd.reduce(units))
    return step / GRID_UNITS, int(np.count_nonzero(units % step))


def grid_step(book: BookSeries, trades: TradeSeries) -> GridStep:
    """The price tick and the size step the day actually obeys.

    The ladder's touch prices and the tape's prints both go in on the price side, so
    the tick that comes out is the exchange's `tickSize` only if every row of the day
    is a multiple of it. Sizes come from the tape alone: a print is the only place the
    files show an order's size.
    """
    prices = np.concatenate([trades.price_usd, book.bid_usd, book.ask_usd])
    tick, off_tick = _gcd_step(prices)
    step, off_step = _gcd_step(trades.amount_btc)
    return GridStep(
        tick_usd=tick,
        step_btc=step,
        prices=int(prices.size),
        sizes=int(trades.amount_btc.size),
        prices_off_tick=off_tick,
        sizes_off_step=off_step,
        min_price_usd=float(prices.min()),
        max_price_usd=float(prices.max()),
        min_size_btc=float(trades.amount_btc.min()),
        max_size_btc=float(trades.amount_btc.max()),
    )


def prints_below_notional(trades: TradeSeries, min_notional_usd: float) -> int:
    """How many prints are worth less than an order is allowed to be (`NOTIONAL`).

    A floor constrains what can be *sent*, not what can print: a resting order
    filled down to its last 0.00001 BTC prints below it.
    """
    return int(np.count_nonzero(trades.amount_btc * trades.price_usd < min_notional_usd))
