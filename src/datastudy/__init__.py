"""A study of one day of Binance BTC/USDT market data (2022-10-01).

The calculation, as a package:

    schema        the types — row, column and result — with units in the field names
    load          the only module that reads the parquet files
    measures      pure functions over the types: the four published measures and the
                  series they are reductions of
    sql_measures  the same four measures in DuckDB, returning the same result types
    fixture       five snapshots and six trades whose answers are worked out by hand

The published numbers are in the site under `docs/`; the charts and the data fetch
are scripts in `tools/`.
"""
__all__ = ["schema", "load", "measures", "sql_measures", "fixture"]
