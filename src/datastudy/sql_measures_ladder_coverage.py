#!/usr/bin/env python3
"""`ladder_coverage` in SQL — the query is in `sql_measures_ladder_coverage.sql`.

Placeholders: `{last}` is the last level the file carries and `{t0}`, `{t1}`, `{t2}` the
targets. The query returns one row per target; the wrapper reads every row and hands
back the same three aligned tuples the numpy version returns.

A target no snapshot comes up short of has a NULL median there and `nan` in the Python —
both mean "no rows".
"""
from __future__ import annotations

import duckdb

from datastudy.schema import LadderCoverage
from datastudy.sql_measures_connect import load_sql

SQL = load_sql("ladder_coverage")

TARGETS_BTC: tuple[float, ...] = (0.5, 1.0, 2.0)
LEVELS = 20      # the published book table: 20 price levels per side


def ladder_coverage(con: duckdb.DuckDBPyConnection,
                    targets: tuple[float, ...] = TARGETS_BTC) -> LadderCoverage:
    cur = con.execute(SQL.format(last=LEVELS - 1, t0=targets[0], t1=targets[1],
                                 t2=targets[2]))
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
