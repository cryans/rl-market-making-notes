#!/usr/bin/env python3
"""The same four measures, and the day's distribution, in SQL (DuckDB).

Each function mirrors one in `measures.py`, takes the same arguments, and returns
the **same result type** from `schema.py` — so the two implementations are compared
object to object, not dict to dict.

The SQL is kept as text so the pages can quote exactly what runs.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np

from datastudy.schema import (DepthAtRow, Histogram, LadderCoverage, MidMoves, MinuteVolume,
                              SpreadAndMid)

TARGETS_BTC: tuple[float, ...] = (0.5, 1.0, 2.0)
LEVELS = 20      # the published book table: 20 price levels per side

TICK_USD: float = 0.01
SPREAD_BIN_TICKS: int = 5        # 0.05 USD bins, as in measures.py
SPREAD_CAP_TICKS: int = 200      # the tail past 2.00 USD is counted, not binned
MID_BIN_USD: float = 1.0

SPREAD_SQL = """
SELECT count(*)                                                   AS snapshots,
       median(spread)                                             AS spread_median,
       avg(spread)                                                AS spread_mean,
       quantile_cont(spread, 0.90)                                AS spread_p90,
       quantile_cont(spread, 0.99)                                AS spread_p99,
       max(spread)                                                AS spread_max,
       100.0 * count(*) FILTER (spread <= 0.5) / count(*)         AS pct_le_half,
       avg(mid)                                                   AS mid_mean
FROM (SELECT (bid_0_price + ask_0_price) / 2 AS mid,
             ask_0_price - bid_0_price       AS spread
      FROM book)
"""

# ASOF, not equality: the book and the tape share no clock, and two snapshots can
# share a millisecond. The first snapshot at or after t + horizon is the match, and
# a snapshot with nothing that late is dropped.
#
# `{ref}` is the threshold: by default the median spread of the same book, read off
# `spread_ref` rather than typed in, so the percentage is "did the mid move further
# than the spread" on whatever day the query is pointed at.
MID_MOVES_SQL = """
WITH m AS (SELECT timestamp AS ts, (bid_0_price + ask_0_price) / 2 AS mid
           FROM book ORDER BY ts),
     spread_ref AS (SELECT median(ask_0_price - bid_0_price) AS r FROM book)
SELECT count(*)                                                          AS windows,
       median(abs(b.mid - a.mid))                                        AS median,
       quantile_cont(abs(b.mid - a.mid), 0.90)                           AS p90,
       quantile_cont(abs(b.mid - a.mid), 0.99)                           AS p99,
       max(abs(b.mid - a.mid))                                           AS worst,
       100.0 * count(*) FILTER (abs(b.mid - a.mid) >= {ref}) / count(*) AS pct_ge_ref,
       {ref} AS ref
FROM m a
ASOF JOIN m b ON b.ts >= a.ts + CAST({seconds} AS BIGINT) * 1000000000
"""

# What `{ref}` is when no threshold is passed: the median spread of the same book.
SPREAD_REF_SQL = "(SELECT r FROM spread_ref)"

# The 20 levels are 40 columns; unpivot them back into rows, cumulative-sum from
# the touch, and take the first level whose cumulative size reaches the target.
DEPTH_SQL = """
WITH r AS (SELECT * FROM book LIMIT 1 OFFSET {row}),
     mid AS (SELECT (bid_0_price + ask_0_price) / 2 AS m FROM r),
     sz AS (UNPIVOT r ON COLUMNS('(bid|ask)_[0-9]+_size$')  INTO NAME col VALUE size),
     px AS (UNPIVOT r ON COLUMNS('(bid|ask)_[0-9]+_price$') INTO NAME col VALUE price),
     lv AS (SELECT regexp_extract(col, '(bid|ask)_([0-9]+)_size', 1)  AS side,
                   CAST(regexp_extract(col, '(bid|ask)_([0-9]+)_size', 2)  AS INTEGER) AS lvl,
                   size FROM sz),
     lp AS (SELECT regexp_extract(col, '(bid|ask)_([0-9]+)_price', 1) AS side,
                   CAST(regexp_extract(col, '(bid|ask)_([0-9]+)_price', 2) AS INTEGER) AS lvl,
                   price FROM px),
     curve AS (SELECT lv.side, lv.lvl, lp.price,
                      sum(lv.size) OVER (PARTITION BY lv.side ORDER BY lv.lvl) AS cum
               FROM lv JOIN lp USING (side, lvl))
SELECT side,
       (SELECT m FROM mid) AS mid,
       min(CASE WHEN cum >= {t0} THEN abs(price - (SELECT m FROM mid)) END) AS "d0",
       min(CASE WHEN cum >= {t1} THEN abs(price - (SELECT m FROM mid)) END) AS "d1",
       min(CASE WHEN cum >= {t2} THEN abs(price - (SELECT m FROM mid)) END) AS "d2"
FROM curve GROUP BY side ORDER BY side
"""

# How much of the ladder is visible at all. Unpivot the 40 size columns back into
# rows, sum each side per snapshot, and reduce the two sides to the one that runs out
# first. `n` is the day, `s` is one number per snapshot, and the query answers **one
# row per target** — the shape `measures.ladder_coverage` returns as tuples. `DEPTH_SQL`
# assumes the answer is "enough" on the row it is given; this counts the rows where
# it is not.
LADDER_COVERAGE_SQL = """
WITH u AS (UNPIVOT (SELECT row_number() OVER ()            AS rn,
                           (bid_0_price + ask_0_price) / 2 AS mid,
                           bid_{last}_price                AS bid_last,
                           ask_{last}_price                AS ask_last,
                           COLUMNS('(bid|ask)_[0-9]+_size$')
                    FROM book)
           ON COLUMNS('(bid|ask)_[0-9]+_size$') INTO NAME col VALUE size),
     l AS (SELECT rn,
                  any_value(mid)                     AS mid,
                  any_value(bid_last)                AS bid_last,
                  any_value(ask_last)                AS ask_last,
                  sum(size) FILTER (col LIKE 'bid%') AS bid_total,
                  sum(size) FILTER (col LIKE 'ask%') AS ask_total
           FROM u GROUP BY rn),
     s AS (SELECT least(bid_total, ask_total)           AS thin_total,
                  least(mid - bid_last, ask_last - mid) AS window_usd
           FROM l),
     n AS (SELECT count(*)            AS snapshots,
                  median(thin_total)  AS med_all,
                  median(window_usd)  AS med_window
           FROM s)
SELECT CAST(g.target AS DOUBLE)                  AS target_btc,
       count(s.thin_total)                       AS rows_short,
       100.0 * count(s.thin_total) / n.snapshots AS pct_short,
       median(s.thin_total)                      AS thin_side_median_btc,
       n.snapshots                               AS snapshots,
       n.med_all                                 AS thin_side_median_all_btc,
       n.med_window                              AS window_median_usd
FROM (VALUES ({t0}), ({t1}), ({t2})) AS g(target)
CROSS JOIN n
LEFT JOIN s ON s.thin_total < g.target
GROUP BY g.target, n.snapshots, n.med_all, n.med_window
ORDER BY g.target
"""

# The per-snapshot totals, in row order — the series `ladder_coverage` reduces, so
# the two implementations can be compared element by element rather than by count.
LADDER_TOTALS_SQL = """
WITH u AS (UNPIVOT (SELECT row_number() OVER () AS rn,
                           COLUMNS('(bid|ask)_[0-9]+_size$')
                    FROM book)
           ON COLUMNS('(bid|ask)_[0-9]+_size$') INTO NAME col VALUE size)
SELECT sum(size) FILTER (col LIKE 'bid%') AS bid_total,
       sum(size) FILTER (col LIKE 'ask%') AS ask_total
FROM u GROUP BY rn ORDER BY rn
"""

# The WHERE is not optional: the file carries nine rows stamped 2022-09-30
# 23:59:59.989, and without it there are 1,441 minutes in a one-day file.
MINUTE_VOLUME_SQL = """
WITH t AS (
  SELECT date_trunc('minute', to_timestamp(timestamp / 1e9) AT TIME ZONE 'UTC') AS minute,
         amount
  FROM trades
  WHERE timestamp >= 1664582400000000000 AND timestamp < 1664668800000000000),
     m AS (SELECT minute, sum(amount) AS vol, count(*) AS n FROM t GROUP BY minute)
SELECT count(*)                                     AS n_minutes,
       median(vol)                                  AS vol_median,
       avg(vol)                                     AS vol_mean,
       max(vol)                                     AS vol_max,
       strftime(arg_max(minute, vol), '%H:%M')      AS busiest_minute,
       min(n)                                       AS fewest_prints
FROM m
"""

# The spread is binned in whole **ticks** — `round(spread / 0.01)` first, then integer
# division — because the day's prices sit on the 0.01 grid and binning `spread / 0.05`
# instead puts 0.15 on the wrong side of a boundary. Bin -1 is the tail past the cap.
SPREAD_HISTOGRAM_SQL = """
SELECT CASE WHEN b < {bins} THEN b ELSE -1 END AS bin,
       count(*)                                AS n
FROM (SELECT CAST(round((ask_0_price - bid_0_price) / 0.01) AS BIGINT) // {bin_ticks} AS b
      FROM book)
GROUP BY 1 ORDER BY 1
"""

# The mid is an average, not a quoted price, so it is binned in plain USD bands — no
# grid to land on. `floor` of the band index is the band, and the wrapper fills the
# empty bands the GROUP BY does not return.
MID_HISTOGRAM_SQL = """
SELECT CAST(floor((bid_0_price + ask_0_price) / 2 / {bin_usd}) AS BIGINT) AS band,
       count(*)                                                          AS n
FROM book
GROUP BY band ORDER BY band
"""


def connect(book_path: Path, trades_path: Path | None = None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"CREATE VIEW book AS SELECT * FROM read_parquet('{book_path}')")
    if trades_path:
        con.execute(f"CREATE VIEW trades AS SELECT * FROM read_parquet('{trades_path}')")
    return con


def _row(con: duckdb.DuckDBPyConnection, sql: str) -> dict:
    cur = con.execute(sql)
    names = [d[0] for d in cur.description]
    values = cur.fetchone()
    assert values is not None
    return dict(zip(names, values))


def spread_and_mid(con: duckdb.DuckDBPyConnection) -> SpreadAndMid:
    r = _row(con, SPREAD_SQL)
    return SpreadAndMid(
        snapshots=int(r["snapshots"]),
        spread_median_usd=float(r["spread_median"]),
        spread_mean_usd=float(r["spread_mean"]),
        spread_p90_usd=float(r["spread_p90"]),
        spread_p99_usd=float(r["spread_p99"]),
        spread_max_usd=float(r["spread_max"]),
        pct_le_half_usd=float(r["pct_le_half"]),
        mid_mean_usd=float(r["mid_mean"]),
    )


def mid_moves(con: duckdb.DuckDBPyConnection, seconds: int,
              threshold_usd: float | None = None) -> MidMoves:
    """The same measure from DuckDB; the threshold is the median spread of the same book
    unless one is passed, and the query returns whichever it used."""
    ref = SPREAD_REF_SQL if threshold_usd is None else repr(float(threshold_usd))
    r = _row(con, MID_MOVES_SQL.format(seconds=int(seconds), ref=ref))
    return MidMoves(
        seconds=int(seconds),
        threshold_usd=float(r["ref"]),
        windows=int(r["windows"]),
        median_usd=float(r["median"]),
        p90_usd=float(r["p90"]),
        p99_usd=float(r["p99"]),
        worst_usd=float(r["worst"]),
        pct_ge_threshold=float(r["pct_ge_ref"]),
    )


def depth_at_row(con: duckdb.DuckDBPyConnection, row: int,
                 targets: tuple[float, ...] = TARGETS_BTC) -> DepthAtRow:
    rows = con.execute(
        DEPTH_SQL.format(row=row, t0=targets[0], t1=targets[1], t2=targets[2])
    ).fetchall()
    by_side = {r[0]: r for r in rows}
    mid = float(by_side["bid"][1])
    return DepthAtRow(
        row=row,
        mid_usd=mid,
        targets_btc=tuple(targets),
        bid_usd=tuple(float(v) for v in by_side["bid"][2:]),
        ask_usd=tuple(float(v) for v in by_side["ask"][2:]),
    )


def minute_volume(con: duckdb.DuckDBPyConnection) -> MinuteVolume:
    r = _row(con, MINUTE_VOLUME_SQL)
    return MinuteVolume(
        n_minutes=int(r["n_minutes"]),
        vol_median_btc=float(r["vol_median"]),
        vol_mean_btc=float(r["vol_mean"]),
        vol_max_btc=float(r["vol_max"]),
        busiest_minute=str(r["busiest_minute"]),
        fewest_prints=int(r["fewest_prints"]),
    )


def spread_histogram(con: duckdb.DuckDBPyConnection, bin_ticks: int = SPREAD_BIN_TICKS,
                     cap_ticks: int = SPREAD_CAP_TICKS) -> Histogram:
    """The spread's distribution, from the SQL — the same `Histogram` as the Python.

    The query returns only the bins that have rows, and the tail as bin -1; the empty
    bins are zeros, which is how the two ends up comparable bin for bin.
    """
    bins = cap_ticks // bin_ticks
    rows = con.execute(
        SPREAD_HISTOGRAM_SQL.format(bin_ticks=bin_ticks, bins=bins)).fetchall()
    counts = np.zeros(bins, dtype=np.int64)
    over = 0
    for b, n in rows:
        if int(b) < 0:
            over = int(n)
        else:
            counts[int(b)] = int(n)
    width_usd = bin_ticks * TICK_USD
    return Histogram(width_usd=width_usd, edges_usd=np.arange(bins + 1) * width_usd,
                     counts=counts, over=over)


def mid_histogram(con: duckdb.DuckDBPyConnection, bin_usd: float = MID_BIN_USD) -> Histogram:
    """The mid's distribution, from the SQL — bands from the lowest occupied to the top.

    `GROUP BY` returns no row for an empty band, so the range is rebuilt from the
    lowest and highest band the query did return.
    """
    rows = con.execute(MID_HISTOGRAM_SQL.format(bin_usd=bin_usd)).fetchall()
    lo = min(int(b) for b, _ in rows)
    hi = max(int(b) for b, _ in rows)
    counts = np.zeros(hi - lo + 1, dtype=np.int64)
    for b, n in rows:
        counts[int(b) - lo] = int(n)
    return Histogram(width_usd=float(bin_usd), edges_usd=np.arange(lo, hi + 2) * bin_usd,
                     counts=counts, over=0)


def ladder_coverage(con: duckdb.DuckDBPyConnection,
                    targets: tuple[float, ...] = TARGETS_BTC) -> LadderCoverage:
    """The same result type as `measures.ladder_coverage`, from the SQL.

    The query returns one row per target, so the tuples are read straight off the
    rows. A target no snapshot comes up short of has a NULL median there and `nan`
    in the Python — both mean "no rows".
    """
    cur = con.execute(LADDER_COVERAGE_SQL.format(last=LEVELS - 1, t0=targets[0],
                                                 t1=targets[1], t2=targets[2]))
    names = [d[0] for d in cur.description]
    rows = [dict(zip(names, r)) for r in cur.fetchall()]
    assert rows, "no rows: the query selects one per target"

    def num(value: object) -> float:
        return float("nan") if value is None else float(value)  # type: ignore[arg-type]

    return LadderCoverage(
        snapshots=int(rows[0]["snapshots"]),
        levels_visible=LEVELS,
        targets_btc=tuple(targets),
        rows_short=tuple(int(r["rows_short"]) for r in rows),
        pct_short=tuple(num(r["pct_short"]) for r in rows),
        thin_side_median_btc=tuple(num(r["thin_side_median_btc"]) for r in rows),
        thin_side_median_all_btc=num(rows[0]["thin_side_median_all_btc"]),
        window_median_usd=num(rows[0]["window_median_usd"]),
    )


def ladder_totals(con: duckdb.DuckDBPyConnection) -> tuple[list[float], list[float]]:
    """Per-snapshot totals in row order — the series, for comparing to the numpy."""
    rows = con.execute(LADDER_TOTALS_SQL).fetchall()
    return ([float(r[0]) for r in rows], [float(r[1]) for r in rows])
