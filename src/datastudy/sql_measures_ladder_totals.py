#!/usr/bin/env python3
"""The per-snapshot ladder totals in SQL — the query is in `sql_measures_ladder_totals.sql`.

This one returns a series rather than a result type: the two columns `ladder_coverage`
reduces, in row order, so the two implementations can be compared element by element
instead of by count.
"""
from __future__ import annotations

import duckdb

from datastudy.sql_measures_connect import load_sql

SQL = load_sql("ladder_totals")


def ladder_totals(con: duckdb.DuckDBPyConnection) -> tuple[list[float], list[float]]:
    rows = con.execute(SQL).fetchall()
    return ([float(r[0]) for r in rows], [float(r[1]) for r in rows])
