#!/usr/bin/env python3
"""The connection, and the two helpers every `sql_measures_*.py` shares.

Each measure is a pair of files with the same stem:

    sql_measures_spread_and_mid.sql   the query, as SQL, read and quoted by the pages
    sql_measures_spread_and_mid.py    the runner: load it, format the placeholders, run
                                      it, hand the row to the `schema.py` result type

That is the whole of the SQL implementation — there is no larger module holding the
queries as strings, so a reader opens one small file and sees the query the page quotes.
"""
from __future__ import annotations

from pathlib import Path

import duckdb


def connect(book_path: Path, trades_path: Path | None = None) -> duckdb.DuckDBPyConnection:
    """A connection with `book` — and `trades`, if given — as views over the parquet."""
    con = duckdb.connect()
    con.execute(f"CREATE VIEW book AS SELECT * FROM read_parquet('{book_path}')")
    if trades_path:
        con.execute(f"CREATE VIEW trades AS SELECT * FROM read_parquet('{trades_path}')")
    return con


def fetch_row(con: duckdb.DuckDBPyConnection, sql: str) -> dict:
    """The one row a measure's query returns, as `{column: value}`.

    Every query here is an aggregate and returns exactly one row; `depth_at_row` is the
    exception — it returns a row per side — and reads its own rows instead.
    """
    cur = con.execute(sql)
    names = [d[0] for d in cur.description]
    values = cur.fetchone()
    assert values is not None
    return dict(zip(names, values))


def load_sql(name: str) -> str:
    """The text of `sql_measures_<name>.sql`, beside this module — placeholders and all."""
    return (Path(__file__).parent / f"sql_measures_{name}.sql").read_text(encoding="utf-8")
