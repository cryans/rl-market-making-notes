#!/usr/bin/env python3
"""`minute_volume` in SQL — the query is in `sql_measures_minute_volume.sql`.

No placeholders. The `WHERE` inside the query is not optional — the file carries nine
rows stamped before the day, and without it a one-day file has 1,441 minutes.
"""
from __future__ import annotations

import duckdb

from datastudy.schema import MinuteVolume
from datastudy.sql_measures_connect import fetch_row, load_sql

SQL = load_sql("minute_volume")


def minute_volume(con: duckdb.DuckDBPyConnection) -> MinuteVolume:
    r = fetch_row(con, SQL)
    return MinuteVolume(
        n_minutes=int(r["n_minutes"]),
        vol_median_btc=float(r["vol_median"]),
        vol_mean_btc=float(r["vol_mean"]),
        vol_max_btc=float(r["vol_max"]),
        busiest_minute=str(r["busiest_minute"]),
        fewest_prints=int(r["fewest_prints"]),
    )
