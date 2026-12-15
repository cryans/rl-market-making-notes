#!/usr/bin/env python3
"""Download the Crypto Lake sample day the analysed repo was written against.

The analysed repository (`CossonArthur/RL-Market-Making`) reads one day of
Binance BTC/USDT order-book and trade data through `lakeapi`:

    lakeapi.use_sample_data(anonymous_access=True)
    lakeapi.load_data(table="book",   start=2022-10-01, end=2022-10-02,
                      symbols=["BTC-USDT"], exchanges=["BINANCE"])
    lakeapi.load_data(table="trades", ...)

`use_sample_data(anonymous_access=True)` is nothing more than a public S3 bucket
with anonymous read access, so this script fetches the same objects directly —
no API key, no `lakeapi`, no `boto3`, no AWS CLI. Standard library only.

WHERE THE FILES GO
------------------
The S3 key layout is mirrored under `tools/data/`, which means pyarrow can read
the result as a hive-partitioned dataset and hand you the `exchange`, `symbol`
and `dt` columns for free:

    tools/data/sample.crypto.lake/book/exchange=BINANCE/symbol=BTC-USDT/
        dt=2022-10-01/1.snappy.parquet

`tools/data/` is git-ignored: this is Crypto Lake's free sample data, it is not
ours to redistribute, and it must never be added to a commit or to `docs/`
(everything under `docs/` is published).

USAGE
-----
    python3 tools/fetch_data.py                       # the author's day: book + trades
    python3 tools/fetch_data.py --days 2022-10-01,2022-10-02,2022-10-03
    python3 tools/fetch_data.py --tables book         # just the order book
    python3 tools/fetch_data.py --list                # what is available, download nothing

Re-running is cheap: a file that is already present at the right byte count is
skipped. Downloads land in a `.part` file and are renamed on success, so an
interrupted run never leaves a half file looking complete.
"""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# The free sample bucket behind lakeapi.use_sample_data(anonymous_access=True).
# It lives in eu-west-1 and has dots in its name, so the regional path-style
# endpoint is the one that works (the virtual-host form fails TLS).
BUCKET = "sample.crypto.lake"
ENDPOINT = "https://s3.eu-west-1.amazonaws.com"

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "data"
DEFAULT_DAYS = ["2022-10-01"]          # the day the repo's notebook is written for
DEFAULT_TABLES = ["book", "trades"]
DEFAULT_EXCHANGE = "BINANCE"
DEFAULT_SYMBOL = "BTC-USDT"
CHUNK = 1 << 20                         # 1 MiB


def s3_url(key: str) -> str:
    return f"{ENDPOINT}/{BUCKET}/{urllib.parse.quote(key)}"


def http_head(url: str) -> int | None:
    """Return Content-Length for a key, or None if it is not there."""
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            length = r.headers.get("Content-Length")
            return int(length) if length is not None else -1
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return None
        raise


def list_days(table: str, exchange: str, symbol: str) -> list[str]:
    """List the available dt= partitions for one table/exchange/symbol."""
    prefix = f"{table}/exchange={exchange}/symbol={symbol}/"
    url = (f"{ENDPOINT}/{BUCKET}?list-type=2&delimiter=/&max-keys=1000"
           f"&prefix={urllib.parse.quote(prefix)}")
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError:
        return []
    days = []
    for chunk in body.split("<Prefix>")[1:]:
        p = chunk.split("</Prefix>")[0]
        if "dt=" in p:
            days.append(p.split("dt=")[1].rstrip("/"))
    return sorted(set(days))


def key_for(table: str, exchange: str, symbol: str, day: str) -> str:
    """The object key for one table/day, discovered rather than assumed.

    Most tables store `1.snappy.parquet`, but `level_1` and `candles` store
    `converted_<hash>.snappy.parquet` / `generated_<hash>.snappy.parquet`, so the
    name is read from a listing instead of guessed.
    """
    prefix = f"{table}/exchange={exchange}/symbol={symbol}/dt={day}/"
    url = (f"{ENDPOINT}/{BUCKET}?list-type=2&max-keys=20"
           f"&prefix={urllib.parse.quote(prefix)}")
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError:
        return prefix + "1.snappy.parquet"
    for chunk in body.split("<Key>")[1:]:
        key = chunk.split("</Key>")[0]
        if key.endswith(".snappy.parquet"):
            return key
    return prefix + "1.snappy.parquet"      # nothing listed; HEAD will 404 with a hint


def local_path(out: Path, key: str) -> Path:
    return out / BUCKET / key


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024 or unit == "GB":
            return f"{n:,.1f} {unit}" if unit != "B" else f"{n:,.0f} B"
        n /= 1024
    return f"{n:.1f} GB"


def download(url: str, dest: Path, expected: int, force: bool = False) -> str:
    """Fetch one object. Returns 'have' | 'got' | 'skipped'."""
    if dest.exists() and not force:
        size = dest.stat().st_size
        if expected in (-1, None) or size == expected:
            return "have"
        print(f"    size mismatch ({human(size)} on disk vs {human(expected)} "
              f"expected) - refetching", flush=True)

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    got = 0
    with urllib.request.urlopen(url, timeout=120) as r, open(part, "wb") as f:
        while True:
            block = r.read(CHUNK)
            if not block:
                break
            f.write(block)
            got += len(block)
            if expected and expected > 0:
                pct = 100.0 * got / expected
                print(f"\r    {pct:5.1f}%  {human(got)} / {human(expected)}",
                      end="", flush=True)
    print("", flush=True)
    if expected and expected > 0 and got != expected:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"short read: got {got} bytes, expected {expected}")
    part.replace(dest)
    return "got"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Download the Crypto Lake sample data the analysed repo uses.")
    ap.add_argument("--days", default=",".join(DEFAULT_DAYS),
                    help=f"comma-separated dt= partitions (default {DEFAULT_DAYS[0]})")
    ap.add_argument("--tables", default=",".join(DEFAULT_TABLES),
                    help="comma-separated (default book,trades). For BINANCE BTC-USDT on "
                         "2022-10-01 the sample also holds level_1 and candles")
    ap.add_argument("--exchange", default=DEFAULT_EXCHANGE)
    ap.add_argument("--symbol", default=DEFAULT_SYMBOL)
    ap.add_argument("--out", default=str(DEFAULT_OUT),
                    help="destination directory (default tools/data/)")
    ap.add_argument("--force", action="store_true",
                    help="re-download even if the file is already complete")
    ap.add_argument("--list", action="store_true",
                    help="list the available days for each table, download nothing")
    args = ap.parse_args(argv)

    out = Path(args.out)
    tables = [t.strip() for t in args.tables.split(",") if t.strip()]
    days = [d.strip() for d in args.days.split(",") if d.strip()]

    if args.list:
        print(f"bucket s3://{BUCKET} ({ENDPOINT}) - anonymous read")
        for table in tables:
            avail = list_days(table, args.exchange, args.symbol)
            print(f"  {table:8s} {args.exchange} {args.symbol}: "
                  f"{', '.join(avail) if avail else '(nothing)'}")
        return 0

    jobs = []
    for table in tables:
        avail = list_days(table, args.exchange, args.symbol)
        for day in days:
            key = key_for(table, args.exchange, args.symbol, day)
            jobs.append((table, day, key, avail))

    print(f"bucket s3://{BUCKET} (anonymous read, no credentials)")
    print(f"destination {out}\n")

    failures = 0
    total_bytes = 0
    for table, day, key, avail in jobs:
        dest = local_path(out, key)
        url = s3_url(key)
        length = http_head(url)
        if length is None:
            hint = (f"available days for {table}: {', '.join(avail)}"
                    if avail else "nothing listed for this table/exchange/symbol")
            print(f"  MISSING  {key}\n           {hint}")
            failures += 1
            continue
        print(f"  {table:6s} {day}  {human(length)}")
        try:
            result = download(url, dest, length, force=args.force)
        except (urllib.error.URLError, RuntimeError, TimeoutError) as e:
            print(f"           FAILED: {e}", flush=True)
            failures += 1
            continue
        total_bytes += dest.stat().st_size
        print(f"           {result:4s} -> {dest}")
        print(f"           s3://{BUCKET}/{key}")

    print()
    if failures:
        print(f"{failures} of {len(jobs)} object(s) did not download.")
        return 1
    print(f"ok - {len(jobs)} object(s), {human(total_bytes)} under {out}")
    print("\nnext: read one with pyarrow, e.g.")
    print(f"  import pyarrow.parquet as pq")
    print(f"  pf = pq.ParquetFile('{local_path(out, jobs[0][2])}')")
    print(f"  print(pf.metadata.num_rows, pf.schema_arrow.names[:6])")
    print("or, as a hive-partitioned dataset (gives you exchange/symbol/dt):")
    print(f"  import pyarrow.dataset as ds")
    print(f"  t = ds.dataset('{out / BUCKET / jobs[0][0]}', partitioning='hive').to_table()")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
