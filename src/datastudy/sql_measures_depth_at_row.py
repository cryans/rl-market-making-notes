#!/usr/bin/env python3
"""`depth_at_row` in SQL — the query is in `sql_measures_depth_at_row.sql`.

Placeholders: `{row}` is the row to walk and `{t0}`, `{t1}`, `{t2}` the three size
targets. The query returns one row per side, so this reads both and hands back the same
`DepthAtRow` the numpy version returns.
"""
from __future__ import annotations

import duckdb

from datastudy.schema import DepthAtRow
from datastudy.sql_measures_connect import load_sql

SQL = load_sql("depth_at_row")

TARGETS_BTC: tuple[float, ...] = (0.5, 1.0, 2.0)


def depth_at_row(con: duckdb.DuckDBPyConnection, row: int,
                 targets: tuple[float, ...] = TARGETS_BTC) -> DepthAtRow:
    rows = con.execute(
        SQL.format(row=row, t0=targets[0], t1=targets[1], t2=targets[2])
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
