"""A study of one day of Binance BTC/USDT market data (2022-10-01).

The calculation, as a package:

    schema        the types — row, column and result — with units in the field names
    load          the only module that reads the parquet files
    measures      pure functions over the types: the four published measures and the
                  series they are reductions of
    sql_measures_*  one pair per measure: the query in `.sql`, the runner in `.py`,
                    both returning the same result types as `measures`
    fixture       five snapshots and six trades whose answers are worked out by hand

The published numbers are in the site under `docs/`; the charts and the data fetch
are scripts in `tools/`.
"""
__all__ = [
    "schema", "load", "measures", "fixture",
    "sql_measures_connect", "sql_measures_spread_and_mid", "sql_measures_mid_moves",
    "sql_measures_depth_at_row", "sql_measures_minute_volume",
    "sql_measures_ladder_coverage", "sql_measures_ladder_totals",
    "sql_measures_spread_histogram", "sql_measures_mid_histogram",
]
