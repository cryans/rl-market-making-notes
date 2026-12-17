#!/usr/bin/env python3
"""`mid_moves` in SQL — the query is in `sql_measures_mid_moves.sql`.

Two placeholders: `{seconds}` is the horizon and `{ref}` the threshold. No threshold is
passed, so `{ref}` becomes the median spread of the same book, read off the query's own
`spread_ref` — the percentage is "did the mid move further than the spread" on whatever
day the file holds. The query returns the threshold it used, and this hands that back.
"""
from __future__ import annotations

import duckdb

from datastudy.schema import MidMoves
from datastudy.sql_measures_connect import fetch_row, load_sql

SQL = load_sql("mid_moves")

# What `{ref}` formats to when no threshold is passed: the median spread of the book.
SPREAD_REF_SQL = "(SELECT r FROM spread_ref)"


def mid_moves(con: duckdb.DuckDBPyConnection, seconds: int,
              threshold_usd: float | None = None) -> MidMoves:
    ref = SPREAD_REF_SQL if threshold_usd is None else repr(float(threshold_usd))
    r = fetch_row(con, SQL.format(seconds=int(seconds), ref=ref))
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
