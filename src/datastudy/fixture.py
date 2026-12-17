#!/usr/bin/env python3
"""A handful of synthetic rows, small enough to check by eye or in a spreadsheet.

Five book snapshots (three price levels per side) and six trades. Every measure has
an answer you can work out on paper, which is the point: two implementations agreeing
proves nothing if they share a bug, so the tests assert both against these numbers.

The rows are published as CSV so a reader can open them in Excel and repeat the
arithmetic:

    python3 tools/fixture.py --csv docs/project/checks

writes `fixture-book.csv` and `fixture-trades.csv` (both committed). The timestamps
are the nanoseconds the parquet holds, plus a `utc` column for reading.

    # the book, one second apart, three levels per side
    row  bid0    ask0    spread  mid      bid sizes (cum)     ask sizes (cum)
    0    100.00  100.40  0.40    100.20   1,2,3  (1,3,6)      0.5,0.5,1 (0.5,1,2)
    1    100.60  100.80  0.20    100.70
    2    100.20  100.60  0.40    100.40
    3    101.30  101.70  0.40    101.50
    4    101.50  102.30  0.80    101.90
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from datastudy.schema import (BookSnapshot, DepthAtRow, Level, MidMoves, MinuteVolume,
                    SpreadAndMid, Trade)

DAY_START_NS = 1664582400000000000      # 2022-10-01 00:00:00 UTC
SEC = 10**9
LEVELS = 3

# bid0, bid0_size, ask0, ask0_size, bid1_size, bid2_size, ask1_size, ask2_size
BOOK_ROWS: list[tuple[float, ...]] = [
    (100.00, 1.0, 100.40, 0.5, 2.0, 3.0, 0.5, 1.0),
    (100.60, 2.0, 100.80, 0.5, 1.0, 1.0, 1.0, 1.0),
    (100.20, 1.0, 100.60, 0.5, 1.0, 1.0, 1.0, 1.0),
    (101.30, 1.0, 101.70, 1.0, 1.0, 1.0, 1.0, 1.0),
    (101.50, 1.0, 102.30, 1.0, 1.0, 1.0, 1.0, 1.0),
]

# timestamp offset from the day start, amount, price
TRADE_ROWS: list[tuple[int, float, float]] = [
    (-11_000_000, 9.0, 100.0),      # 2022-09-30 23:59:59.989 -> outside the day
    (0 * SEC, 0.1, 100.0),
    (1 * SEC, 0.2, 100.1),
    (2 * SEC, 0.3, 100.2),
    (60 * SEC, 0.5, 100.3),
    (61 * SEC, 0.5, 100.4),
]


def book_columns() -> dict[str, list]:
    """The book fixture as parquet-shaped columns."""
    d: dict[str, list] = {
        "timestamp": [DAY_START_NS + i * SEC for i in range(len(BOOK_ROWS))],
        "receipt_timestamp": [DAY_START_NS + i * SEC + 5_000_000
                              for i in range(len(BOOK_ROWS))],
        "sequence_number": [1000 + 22 * i for i in range(len(BOOK_ROWS))],
    }
    for side in ("bid", "ask"):
        for lvl in range(LEVELS):
            d[f"{side}_{lvl}_price"], d[f"{side}_{lvl}_size"] = [], []

    for i, (b0, bs0, a0, as0, bs1, bs2, as1, as2) in enumerate(BOOK_ROWS):
        # prices are quoted in cents; round so the CSV reads 100.60 and not
        # 100.60000000000001
        d["bid_0_price"].append(b0)
        d["bid_0_size"].append(bs0)
        d["bid_1_price"].append(round(b0 - 0.10, 2))
        d["bid_1_size"].append(bs1)
        d["bid_2_price"].append(round(b0 - 0.20, 2))
        d["bid_2_size"].append(bs2)
        d["ask_0_price"].append(a0)
        d["ask_0_size"].append(as0)
        d["ask_1_price"].append(round(a0 + 0.10, 2))
        d["ask_1_size"].append(as1)
        d["ask_2_price"].append(round(a0 + 0.20, 2))
        d["ask_2_size"].append(as2)
    return d


def trade_columns() -> dict[str, list]:
    """The trades fixture as parquet-shaped columns."""
    return {
        "side": ["sell" if amount < 0.25 else "buy" for _, amount, _ in TRADE_ROWS],
        "amount": [amount for _, amount, _ in TRADE_ROWS],
        "price": [price for _, _, price in TRADE_ROWS],
        "id": list(range(len(TRADE_ROWS))),
        "timestamp": [DAY_START_NS + offset for offset, _, _ in TRADE_ROWS],
        "receipt_timestamp": [DAY_START_NS + offset + 5_000_000
                              for offset, _, _ in TRADE_ROWS],
    }


def write_parquet(directory: Path) -> tuple[Path, Path]:
    """Write the fixture as two parquet files, shaped like the real ones."""
    directory.mkdir(parents=True, exist_ok=True)
    book = directory / "book.parquet"
    trades = directory / "trades.parquet"
    pq.write_table(pa.table(book_columns()), book)
    pq.write_table(pa.table(trade_columns()), trades)
    return book, trades


def utc(ns: int) -> str:
    """`2022-10-01 00:00:00.000000000` — the timestamp column, made readable."""
    seconds, frac = divmod(int(ns), SEC)
    stamp = datetime.fromtimestamp(seconds, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return f"{stamp}.{frac:09d}"


def write_csv(directory: Path) -> tuple[Path, Path]:
    """Write the fixture as CSV, for a reader with a spreadsheet."""
    directory.mkdir(parents=True, exist_ok=True)

    book = directory / "fixture-book.csv"
    cols = book_columns()
    order = (["timestamp", "utc", "receipt_timestamp", "sequence_number"]
             + [f"bid_{i}_{f}" for i in range(LEVELS) for f in ("price", "size")]
             + [f"ask_{i}_{f}" for i in range(LEVELS) for f in ("price", "size")])
    with book.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")  # LF, so a regeneration matches git
        w.writerow(order)
        for row in range(len(BOOK_ROWS)):
            w.writerow([utc(cols["timestamp"][row]) if c == "utc" else cols[c][row]
                        for c in order])

    trades = directory / "fixture-trades.csv"
    tcols = trade_columns()
    torder = ["side", "amount", "price", "id", "timestamp", "utc", "receipt_timestamp"]
    with trades.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")  # LF, so a regeneration matches git
        w.writerow(torder)
        for row in range(len(TRADE_ROWS)):
            w.writerow([utc(tcols["timestamp"][row]) if c == "utc" else tcols[c][row]
                        for c in torder])
    return book, trades


# =============================================== the answers, worked by hand

# spreads [0.40, 0.20, 0.40, 0.40, 0.80] -> median 0.40, mean 0.44,
# p90 = 0.4 + 0.6*0.4 = 0.64, p99 = 0.4 + 0.96*0.4 = 0.784, max 0.80
# mids [100.20, 100.70, 100.40, 101.50, 101.90] -> mean 504.70 / 5 = 100.94
EXPECTED_SPREAD = SpreadAndMid(
    snapshots=5,
    spread_median_usd=0.40,
    spread_mean_usd=0.44,
    spread_p90_usd=0.64,
    spread_p99_usd=0.784,
    spread_max_usd=0.80,
    pct_le_half_usd=80.0,          # 4 of 5 are <= 0.5
    mid_mean_usd=100.94,
)

# |d mid| over 1 s = [0.50, 0.30, 1.10, 0.40] -> median 0.45, p90 0.92,
# p99 = 0.5 + 0.97*0.6 = 1.082, worst 1.10. The threshold is this book's own median
# spread — 0.40 USD, the middle of [0.20, 0.40, 0.40, 0.40, 0.80] — so 3 of 4 clear it.
EXPECTED_MOVES_1S = MidMoves(
    seconds=1,
    threshold_usd=0.40,
    windows=4,
    median_usd=0.45,
    p90_usd=0.92,
    p99_usd=1.082,
    worst_usd=1.10,
    pct_ge_threshold=75.0,
)

# row 0: mid 100.20; bids 100.00/99.90/99.80 cum 1,3,6; asks 100.40/100.50/100.60
# cum 0.5,1,2 -> bid 0.5 reaches level 0 (0.20), 1.0 level 0, 2.0 level 1 (0.30)
#                ask 0.5 level 0 (0.20), 1.0 level 1 (0.30), 2.0 level 2 (0.40)
EXPECTED_DEPTH = DepthAtRow(
    row=0,
    mid_usd=100.20,
    targets_btc=(0.5, 1.0, 2.0),
    bid_usd=(0.20, 0.20, 0.30),
    ask_usd=(0.20, 0.30, 0.40),
)

# minute 0: 0.1 + 0.2 + 0.3 = 0.6 BTC in 3 prints; minute 1: 0.5 + 0.5 = 1.0 in 2.
# The 9 BTC row stamped 23:59:59.989 is excluded -> 2 minutes, not 3.
EXPECTED_MINUTES = MinuteVolume(
    n_minutes=2,
    vol_median_btc=0.80,
    vol_mean_btc=0.80,
    vol_max_btc=1.00,
    busiest_minute="00:01",
    fewest_prints=2,
)


def snapshot(row: int = 0) -> BookSnapshot:
    """One fixture row as a `BookSnapshot`, without going through a file."""
    cols = book_columns()
    ts = cols["timestamp"][row]

    def levels(side: str) -> tuple[Level, ...]:
        return tuple(Level(price_usd=cols[f"{side}_{i}_price"][row],
                           size_btc=cols[f"{side}_{i}_size"][row])
                     for i in range(LEVELS))

    return BookSnapshot(ts_ns=int(ts),
                        receipt_ts_ns=int(cols["receipt_timestamp"][row]),
                        sequence_number=int(cols["sequence_number"][row]),
                        bids=levels("bid"), asks=levels("ask"))


def trades() -> list[Trade]:
    """The fixture's trades as `Trade` objects."""
    cols = trade_columns()
    return [Trade(ts_ns=int(cols["timestamp"][i]),
                  receipt_ts_ns=int(cols["receipt_timestamp"][i]),
                  trade_id=int(cols["id"][i]), side=cols["side"][i],
                  amount_btc=float(cols["amount"][i]),
                  price_usd=float(cols["price"][i]))
            for i in range(len(TRADE_ROWS))]


def main() -> int:
    ap = argparse.ArgumentParser(description="write the fixture as CSV or parquet")
    ap.add_argument("--csv", type=Path, default=None, help="directory for the CSVs")
    ap.add_argument("--parquet", type=Path, default=None, help="directory for the parquet")
    args = ap.parse_args()
    if args.csv:
        for p in write_csv(args.csv):
            print("wrote", p)
    if args.parquet:
        for p in write_parquet(args.parquet):
            print("wrote", p)
    if not args.csv and not args.parquet:
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
