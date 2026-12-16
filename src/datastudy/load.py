#!/usr/bin/env python3
"""Read the parquet files into the types of `schema.py`.

The **only** module that touches pyarrow. Everything downstream — the measures, the
tests, the figure scripts — takes the typed objects and never sees a path or a bare
column array.

    book = load.book_series(BOOK)
    trade = load.trade_series(TRADES)
    snap = load.snapshot(BOOK, row=431744)      # one row, all 20 levels
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq

from datastudy.schema import (BookSeries, BookSnapshot, LadderSeries, Level, Trade,
                              TradeSeries)

DROP_LEVEL_RE = re.compile(r"^(bid|ask)_(\d+)_(price|size)$")


def _read(path: Path, cols: list[str]) -> list[Any]:
    t = pq.read_table(path, columns=cols)
    return [t.column(c).to_numpy() for c in cols]


def _level_count(columns: list[str]) -> int:
    found = [int(m.group(2)) for m in (DROP_LEVEL_RE.match(c) for c in columns) if m]
    return max(found) + 1 if found else 0


def book_series(path: Path, depth_levels: int = 5) -> BookSeries:
    """The `book` table as columns, sorted by `timestamp`.

    `depth_levels` is how many levels per side to sum into `depth_btc` (one chart
    plots it); it is clamped to the levels the file actually has.
    """
    schema = pq.ParquetFile(path).schema_arrow.names
    levels = min(depth_levels, _level_count(schema))

    cols = (["timestamp", "receipt_timestamp", "sequence_number",
             "bid_0_price", "ask_0_price"]
            + [f"bid_{i}_size" for i in range(levels)]
            + [f"ask_{i}_size" for i in range(levels)])
    got = _read(path, cols)
    ts, rts, seq, bid, ask = got[:5]
    sizes = got[5:]

    order = np.argsort(ts, kind="stable")
    ts, rts, seq, bid, ask = (a[order] for a in (ts, rts, seq, bid, ask))
    depth = sum(sizes[i][order] for i in range(levels)) + \
        sum(sizes[levels + i][order] for i in range(levels))

    return BookSeries(ts_ns=ts, receipt_ts_ns=rts, sequence_number=seq,
                      bid_usd=bid, ask_usd=ask, depth_btc=depth)


def ladder_series(path: Path) -> LadderSeries:
    """Every level of every snapshot: each side's total resting size, and how far
    from the mid the furthest visible level sits.

    `book_series` sums the top `depth_levels` for one chart. This sums **all** the
    levels the file carries, which is what says whether the top of the book can fill
    a size at all. Sorted by `timestamp`, like `book_series`.
    """
    schema = pq.ParquetFile(path).schema_arrow.names
    levels = _level_count(schema)
    last = levels - 1

    cols = (["timestamp", "bid_0_price", "ask_0_price",
             f"bid_{last}_price", f"ask_{last}_price"]
            + [f"bid_{i}_size" for i in range(levels)]
            + [f"ask_{i}_size" for i in range(levels)])
    got = _read(path, cols)
    ts, bid0, ask0, bid_last, ask_last = got[:5]
    bid_sizes, ask_sizes = got[5:5 + levels], got[5 + levels:]

    order = np.argsort(ts, kind="stable")
    ts, bid0, ask0, bid_last, ask_last = (a[order] for a in (ts, bid0, ask0, bid_last, ask_last))
    mid = (bid0 + ask0) / 2.0

    return LadderSeries(
        ts_ns=ts,
        mid_usd=mid,
        bid_total_btc=sum(s[order] for s in bid_sizes),
        ask_total_btc=sum(s[order] for s in ask_sizes),
        bid_window_usd=mid - bid_last,
        ask_window_usd=ask_last - mid,
        levels=levels,
    )


def trade_series(path: Path, with_side: bool = False) -> TradeSeries:
    """The `trades` table as columns, in file order."""
    cols = ["timestamp", "receipt_timestamp", "amount", "price"]
    if with_side:
        cols.append("side")
    got = _read(path, cols)
    ts, rts, amt, px = got[:4]
    side = None
    if with_side:
        side = pq.read_table(path, columns=["side"]).column("side").to_numpy()
    return TradeSeries(ts_ns=ts, receipt_ts_ns=rts, amount_btc=amt,
                       price_usd=px, side=side)


def snapshot(path: Path, row: int) -> BookSnapshot:
    """One row of the `book` table as a `BookSnapshot`, all levels included.

    Reads only the row group the row lives in, so asking for one row of a 255 MiB
    file is cheap.
    """
    columns = [c for c in pq.ParquetFile(path).schema_arrow.names
               if DROP_LEVEL_RE.match(c)]
    r = _read_row(path, row, ["timestamp", "receipt_timestamp", "sequence_number"]
                  + columns)

    def side(name: str) -> tuple[Level, ...]:
        levels = sorted(
            (int(m.group(2)), r[f"{name}_{m.group(2)}_price"], r[f"{name}_{m.group(2)}_size"])
            for m in (DROP_LEVEL_RE.match(c) for c in columns)
            if m and m.group(1) == name and m.group(3) == "price"
        )
        return tuple(Level(price_usd=float(p), size_btc=float(s)) for _, p, s in levels)

    return BookSnapshot(ts_ns=int(r["timestamp"]),
                        receipt_ts_ns=int(r["receipt_timestamp"]),
                        sequence_number=int(r["sequence_number"]),
                        bids=side("bid"), asks=side("ask"))


def row(path: Path, index: int) -> dict[str, Any]:
    """One row of a table as a plain dict — every column, in file order.

    For quoting a row as it is, rather than as a type: `snapshot()` drops the column
    names and the level pairing, which is right for the measures and wrong for
    [the rows page](../../docs/project/rows.md). Reads only the row group the row
    lives in.
    """
    return _read_row(path, index, pq.ParquetFile(path).schema_arrow.names)


def _read_row(path: Path, row: int, names: list[str]) -> dict[str, Any]:
    pf = pq.ParquetFile(path)
    start = 0
    for rg in range(pf.metadata.num_row_groups):
        n = pf.metadata.row_group(rg).num_rows
        if row < start + n:
            t = pf.read_row_group(rg, columns=names)
            i = row - start
            return {c: t.column(c)[i].as_py() for c in names}
        start += n
    raise IndexError(f"row {row} is past the end of {path}")


def trades(path: Path, limit: int | None = None) -> list[Trade]:
    """The first `limit` rows as `Trade` objects — for looking at, not for analysis."""
    cols = ["timestamp", "receipt_timestamp", "id", "side", "amount", "price"]
    t = pq.read_table(path, columns=cols)
    if limit is not None:
        t = t.slice(0, limit)
    return [Trade(ts_ns=int(ts), receipt_ts_ns=int(rts), trade_id=int(i),
                  side=str(s), amount_btc=float(a), price_usd=float(p))
            for ts, rts, i, s, a, p in zip(
                t.column("timestamp").to_pylist(),
                t.column("receipt_timestamp").to_pylist(),
                t.column("id").to_pylist(),
                t.column("side").to_pylist(),
                t.column("amount").to_pylist(),
                t.column("price").to_pylist())]


def snapshots(path: Path, limit: int | None = None) -> list[BookSnapshot]:
    """The first `limit` rows as `BookSnapshot` objects."""
    n = pq.ParquetFile(path).metadata.num_rows
    return [snapshot(path, i) for i in range(n if limit is None else min(limit, n))]


def data_dir(tools_dir: Path) -> tuple[Path, Path]:
    """The two parquet paths under `tools/data`, as `fetch_data.py` lays them out."""
    base = tools_dir / "data" / "sample.crypto.lake"
    tail = Path("exchange=BINANCE") / "symbol=BTC-USDT" / "dt=2022-10-01" / "1.snappy.parquet"
    return base / "book" / tail, base / "trades" / tail
