#!/usr/bin/env python3
"""Write `docs/project/rows.md` — rows quoted straight out of the parquet files.

Each block is one row: every column, in file order, as a CSV header and a CSV line.
Nothing is annotated and nothing is explained; the UTC time in the heading is read
off `timestamp` so the row can be found in the file.

Add a row by adding one line to `ROWS`. Regenerate with:

    uv run python tools/dump_rows.py
"""

from __future__ import annotations

import csv
import io
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np  # noqa: E402
from datastudy import load, measures  # noqa: E402

BOOK, TRADES = load.data_dir(HERE)
OUT = HERE.parent / "docs" / "project" / "rows.md"

# table, path, row index. Two of the four are derived — the first row whose ladder
# cannot fill the largest target, and the noon row the depth page quotes — and two are
# picked examples, which is what their comments say.
def rows() -> list[tuple[str, Path, int]]:
    book = load.book_series(BOOK)
    lad = load.ladder_series(BOOK)
    return [
        ("book", BOOK, 508616),      # the depth sweep — 1 BTC of asks at 0.50 USD from the mid
        ("book", BOOK,               # the first shallow ladder — 2 BTC does not fit in the levels
         int(np.argmax(lad.thin_total_btc < measures.TARGETS_BTC[-1]))),
        ("book", BOOK,               # the published depth row — first snapshot at or after noon
         measures.row_at(book, measures.NOON_NS)),
        ("book", BOOK, 431763),      # the spread-and-mid row — a 0.41 USD spread, the day's median
    ]

HEAD = """# The rows

Rows out of the two parquet files: every column, as the file has it. Nothing here is
annotated. The pages that use a row link to it.

"""


def utc(ns: int) -> str:
    """`2022-10-01 14:08:11.935000064` — `timestamp`, made readable for the heading."""
    seconds, frac = divmod(int(ns), 10**9)
    stamp = datetime.fromtimestamp(seconds, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return f"{stamp}.{frac:09d}"


def block(table: str, path: Path, index: int) -> str:
    """One row as a markdown section: a heading and a CSV block of header + row."""
    row = load.row(path, index)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")   # LF, so a regeneration matches git
    writer.writerow(list(row))
    writer.writerow(list(row.values()))
    return (f"## {table} row {index:,} — {utc(row['timestamp'])} UTC\n\n"
            f"```csv\n{buf.getvalue().rstrip()}\n```\n")


def main() -> int:
    out = [HEAD]
    for table, path, index in rows():
        out.append(block(table, path, index))
    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {OUT.relative_to(OUT.parent.parent.parent)} ({len(rows())} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
