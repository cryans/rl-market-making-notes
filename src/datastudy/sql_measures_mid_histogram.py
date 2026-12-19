#!/usr/bin/env python3
"""`mid_histogram` in SQL — the query is in `sql_measures_mid_histogram.sql`.

Placeholder: `{bin_usd}`, the band width. `GROUP BY` returns no row for an empty band,
so the range is rebuilt from the lowest and highest band the query did return.
"""
from __future__ import annotations

import duckdb
import numpy as np

from datastudy.schema import Histogram
from datastudy.sql_measures_connect import load_sql

SQL = load_sql("mid_histogram")

MID_BIN_USD: float = 1.0


def mid_histogram(con: duckdb.DuckDBPyConnection, bin_usd: float = MID_BIN_USD) -> Histogram:
    rows = con.execute(SQL.format(bin_usd=bin_usd)).fetchall()
    lo = min(int(b) for b, _ in rows)
    hi = max(int(b) for b, _ in rows)
    counts = np.zeros(hi - lo + 1, dtype=np.int64)
    for b, n in rows:
        counts[int(b) - lo] = int(n)
    return Histogram(width_usd=float(bin_usd), edges_usd=np.arange(lo, hi + 2) * bin_usd,
                     counts=counts, over=0)
