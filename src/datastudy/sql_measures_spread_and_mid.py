#!/usr/bin/env python3
"""`spread_and_mid` in SQL — the query is in `sql_measures_spread_and_mid.sql`.

The Python is the runner and nothing else: read the `.sql` sibling, format its
placeholders (this query takes none), run it, and hand the row to the same `schema.py`
type the numpy version returns, so the two are compared object to object.
"""
from __future__ import annotations

import duckdb

from datastudy.schema import SpreadAndMid
from datastudy.sql_measures_connect import fetch_row, load_sql

SQL = load_sql("spread_and_mid")


def spread_and_mid(con: duckdb.DuckDBPyConnection) -> SpreadAndMid:
    r = fetch_row(con, SQL)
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
