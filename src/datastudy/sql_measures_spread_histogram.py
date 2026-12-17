#!/usr/bin/env python3
"""`spread_histogram` in SQL — the query is in `sql_measures_spread_histogram.sql`.

Placeholders: `{bin_ticks}` is the bin width in ticks and `{bins}` how many bins there
are before the cap. Bin `-1` is the tail past the cap, and the query returns only the
bins that have rows — the empty ones are zeros, which is how this ends up comparable
bin for bin with the numpy version.
"""
from __future__ import annotations

import duckdb
import numpy as np

from datastudy.schema import Histogram
from datastudy.sql_measures_connect import load_sql

SQL = load_sql("spread_histogram")

TICK_USD: float = 0.01
SPREAD_BIN_TICKS: int = 5        # 0.05 USD bins, as in measures.py
SPREAD_CAP_TICKS: int = 200      # the tail past 2.00 USD is counted, not binned


def spread_histogram(con: duckdb.DuckDBPyConnection, bin_ticks: int = SPREAD_BIN_TICKS,
                     cap_ticks: int = SPREAD_CAP_TICKS) -> Histogram:
    bins = cap_ticks // bin_ticks
    rows = con.execute(SQL.format(bin_ticks=bin_ticks, bins=bins)).fetchall()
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
