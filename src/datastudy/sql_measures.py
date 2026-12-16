#!/usr/bin/env python3
"""The same four measures, in SQL (DuckDB).

Each function mirrors one in `measures.py`, takes the same arguments, and returns
the **same result type** from `schema.py` — so the two implementations are compared
object to object, not dict to dict.

The SQL is kept as text so the pages can quote exactly what runs.
"""
from __future__ import annotations

from pathlib import Path

import duckdb

from datastudy.schema import DepthAtRow, MidMoves, MinuteVolume, SpreadAndMid

SPREAD_REF_USD: float = 0.41
TARGETS_BTC: tuple[float, ...] = (0.5, 1.0, 2.0)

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
MID_MOVES_SQL = """
WITH m AS (SELECT timestamp AS ts, (bid_0_price + ask_0_price) / 2 AS mid
           FROM book ORDER BY ts)
SELECT count(*)                                                          AS windows,
       median(abs(b.mid - a.mid))                                        AS median,
       quantile_cont(abs(b.mid - a.mid), 0.90)                           AS p90,
       quantile_cont(abs(b.mid - a.mid), 0.99)                           AS p99,
       max(abs(b.mid - a.mid))                                           AS worst,
       100.0 * count(*) FILTER (abs(b.mid - a.mid) >= {ref}) / count(*)  AS pct_ge_ref
FROM m a
ASOF JOIN m b ON b.ts >= a.ts + CAST({seconds} AS BIGINT) * 1000000000
"""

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
              threshold_usd: float = SPREAD_REF_USD) -> MidMoves:
    r = _row(con, MID_MOVES_SQL.format(seconds=int(seconds), ref=threshold_usd))
    return MidMoves(
        seconds=int(seconds),
        threshold_usd=float(threshold_usd),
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
