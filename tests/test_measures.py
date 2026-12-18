#!/usr/bin/env python3
"""Do the Python and the SQL agree — and are either of them right?

Four questions, four kinds of test:

1. **Right**: a synthetic fixture (`src/datastudy/fixture.py`) whose answers are known by
   hand, so a bug shared by both implementations is caught. Two implementations
   agreeing proves nothing if they are both wrong.
2. **Agree**: the same measure from `measures.py` (numpy) and the `sql_measures_*.sql` + `sql_measures_*.py` pair
   (DuckDB), compared unrounded as `schema.py` result objects — on the fixture and
   on the real sample.
3. **Stable**: the headline numbers published on the pages, so a change in either
   implementation that moves them fails here.
4. **Typed and separated**: the results are the declared types, the measures are
   reductions of the series a chart draws, and the figure scripts call the measures
   rather than recomputing.

    uv sync
    uv run pytest -v
"""
from __future__ import annotations

import csv
import dataclasses
import io
import math
import re
from pathlib import Path

import numpy as np
import pytest

from datastudy import fixture as F
from datastudy import load
from datastudy import measures as M
from datastudy.sql_measures_connect import connect as sql_connect
from datastudy.sql_measures_depth_at_row import depth_at_row as sql_depth_at_row
from datastudy.sql_measures_ladder_coverage import ladder_coverage as sql_ladder_coverage
from datastudy.sql_measures_ladder_totals import ladder_totals as sql_ladder_totals
from datastudy.sql_measures_mid_histogram import mid_histogram as sql_mid_histogram
from datastudy.sql_measures_mid_moves import mid_moves as sql_mid_moves
from datastudy.sql_measures_minute_volume import minute_volume as sql_minute_volume
from datastudy.sql_measures_spread_and_mid import spread_and_mid as sql_spread_and_mid
from datastudy.sql_measures_spread_histogram import spread_histogram as sql_spread_histogram
from datastudy.measures import DAY_START_NS  # noqa: F401  (the fixture's day)
from datastudy.schema import (BookCadence, BookSeries, DepthAtRow, GridStep, Histogram,
                              LadderSeries, MidMoves, MinuteVolume, SpreadAndMid,
                              TradeCadence, TradeSeries)

# the tests live in tests/; the code they test lives in tools/, which
# [tool.pytest.ini_options] pythonpath puts on sys.path
ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
REAL_BOOK, REAL_TRADES = load.data_dir(TOOLS)
have_real = REAL_BOOK.exists() and REAL_TRADES.exists()
needs_real = pytest.mark.skipif(not have_real, reason="run tools/fetch_data.py first")


# --------------------------------------------------------------- comparison

def _same_scalar(got, want, name: str) -> None:
    if isinstance(got, str) or (isinstance(got, int) and not isinstance(got, bool)):
        assert got == want, f"{name}: got {got!r}, expected {want!r}"
    else:
        assert got == pytest.approx(want, rel=1e-9, abs=1e-9), \
            f"{name}: got {got!r}, expected {want!r}"


def assert_same(got, want) -> None:
    """Two results are the same measure: same type, same fields, floats to 1e-9."""
    assert type(got) is type(want), \
        f"type mismatch: {type(got).__name__} vs {type(want).__name__}"
    for f in dataclasses.fields(got):
        g, w = getattr(got, f.name), getattr(want, f.name)
        if isinstance(w, tuple):
            assert len(g) == len(w), f"{f.name}: length {len(g)} vs {len(w)}"
            for i, (a, b) in enumerate(zip(g, w)):
                _same_scalar(a, b, f"{f.name}[{i}]")
        else:
            _same_scalar(g, w, f.name)


def assert_same_histogram(got, want) -> None:
    """Two histograms are the same distribution: same edges, bin for bin, same tail."""
    assert type(got) is type(want), \
        f"type mismatch: {type(got).__name__} vs {type(want).__name__}"
    assert got.width_usd == want.width_usd, got.width_usd
    assert got.over == want.over, f"over: {got.over} vs {want.over}"
    assert np.array_equal(got.edges_usd, want.edges_usd), "edges differ"
    assert np.array_equal(got.counts, want.counts), "counts differ"


# ----------------------------------------------------------------- fixtures

@pytest.fixture(scope="module")
def fixture_files(tmp_path_factory):
    """The synthetic fixture on disk, shaped like the real parquet files."""
    d = tmp_path_factory.mktemp("fixture")
    return F.write_parquet(d)


@pytest.fixture(scope="module")
def book(fixture_files) -> BookSeries:
    return load.book_series(fixture_files[0])


@pytest.fixture(scope="module")
def trades(fixture_files) -> TradeSeries:
    return load.trade_series(fixture_files[1])


@pytest.fixture(scope="module")
def snapshot(fixture_files):
    return load.snapshot(fixture_files[0], 0)


@pytest.fixture(scope="module")
def con(fixture_files):
    return sql_connect(*fixture_files)


@pytest.fixture(scope="module")
def ladder(fixture_files) -> LadderSeries:
    """The fixture's own ladder: three levels a side, never short of a target."""
    return load.ladder_series(fixture_files[0])


@pytest.fixture(scope="module")
def real_book():
    if not have_real:
        pytest.skip("run tools/fetch_data.py first")
    return load.book_series(REAL_BOOK)


@pytest.fixture(scope="module")
def real_trades():
    if not have_real:
        pytest.skip("run tools/fetch_data.py first")
    return load.trade_series(REAL_TRADES)


@pytest.fixture(scope="module")
def real_con():
    if not have_real:
        pytest.skip("run tools/fetch_data.py first")
    return sql_connect(REAL_BOOK, REAL_TRADES)


@pytest.fixture(scope="module")
def real_ladder() -> LadderSeries:
    if not have_real:
        pytest.skip("run tools/fetch_data.py first")
    return load.ladder_series(REAL_BOOK)


# ------------------------------------------ 1. are the answers correct?
# The fixture's answers are worked out by hand in `src/datastudy/fixture.py`, so these
# catch a bug that both implementations share.

def test_spread_and_mid_python_is_right(book):
    assert_same(M.spread_and_mid(book), F.EXPECTED_SPREAD)


def test_spread_and_mid_sql_is_right(con):
    assert_same(sql_spread_and_mid(con), F.EXPECTED_SPREAD)


def test_mid_moves_python_is_right(book):
    assert_same(M.mid_moves(book, 1), F.EXPECTED_MOVES_1S)


def test_mid_moves_sql_is_right(con):
    assert_same(sql_mid_moves(con, 1), F.EXPECTED_MOVES_1S)


def test_depth_python_is_right(snapshot):
    assert_same(M.depth_at_row(snapshot), F.EXPECTED_DEPTH)


def test_depth_sql_is_right(con):
    assert_same(sql_depth_at_row(con, 0), F.EXPECTED_DEPTH)


def test_minute_volume_python_is_right(trades):
    assert_same(M.minute_volume(M.minute_bins(trades)), F.EXPECTED_MINUTES)


def test_minute_volume_sql_is_right(con):
    assert_same(sql_minute_volume(con), F.EXPECTED_MINUTES)


def test_the_fixture_loader_returns_the_same_row_as_the_literal(fixture_files):
    """`fixture.snapshot()` (no file) and `load.snapshot()` (through parquet) agree."""
    assert load.snapshot(fixture_files[0], 0) == F.snapshot(0)


def test_pre_day_rows_are_excluded(trades):
    """The fixture's 23:59:59.989 row is 9 BTC. Leaked into the bins as a minute of
    its own it would make three minutes and a 9.0 BTC maximum."""
    bins = M.minute_bins(trades)
    assert int(bins.in_day.sum()) == len(trades) - 1
    v = M.minute_volume(bins)
    assert v.n_minutes == 2
    assert v.vol_max_btc == pytest.approx(1.0, abs=1e-9)


def test_the_histograms_python_are_right(book):
    """The distribution, worked by hand on the fixture.

    Spreads are `[0.40, 0.20, 0.40, 0.40, 0.80]` USD — ticks 40, 20, 40, 40, 80 — so in
    bins of five ticks: one in bin 4 (0.20–0.25), three in bin 8 (0.40–0.45), one in bin
    16 (0.80–0.85) and nothing past the 2.00 USD cap. Mids are `[100.20, 100.70, 100.40,
    101.50, 101.90]` USD — bands 100 and 101 — three in the first and two in the second.
    """
    h = M.spread_histogram(book)
    assert len(h) == 40
    assert h.width_usd == pytest.approx(0.05, abs=1e-12)
    assert h.edges_usd[0] == 0.0 and h.edges_usd[-1] == pytest.approx(2.0, abs=1e-12)
    assert h.counts[4] == 1
    assert h.counts[8] == 3
    assert h.counts[16] == 1
    assert h.binned == len(F.BOOK_ROWS) and h.over == 0

    m = M.mid_histogram(book)
    assert len(m) == 2
    assert m.edges_usd.tolist() == [100.0, 101.0, 102.0]
    assert m.counts.tolist() == [3, 2]
    assert m.binned == len(F.BOOK_ROWS) and m.over == 0


def test_the_histograms_sql_are_right(con):
    """The same fixture, counted by the two DuckDB queries."""
    h = sql_spread_histogram(con)
    assert len(h) == 40
    assert h.counts[4] == 1 and h.counts[8] == 3 and h.counts[16] == 1
    assert h.binned == len(F.BOOK_ROWS) and h.over == 0

    m = sql_mid_histogram(con)
    assert m.edges_usd.tolist() == [100.0, 101.0, 102.0]
    assert m.counts.tolist() == [3, 2]
    assert m.binned == len(F.BOOK_ROWS) and m.over == 0


# --------------------------------------- 2. do the two implementations agree?

def test_python_and_sql_agree_on_the_fixture(book, trades, snapshot, con):
    assert_same(M.spread_and_mid(book), sql_spread_and_mid(con))
    assert_same(M.mid_moves(book, 1), sql_mid_moves(con, 1))
    assert_same(M.depth_at_row(snapshot), sql_depth_at_row(con, 0))
    assert_same(M.minute_volume(M.minute_bins(trades)), sql_minute_volume(con))
    assert_same_histogram(M.spread_histogram(book), sql_spread_histogram(con))
    assert_same_histogram(M.mid_histogram(book), sql_mid_histogram(con))


@needs_real
def test_python_and_sql_agree_on_the_real_histograms(real_book, real_con):
    """Integration: both distributions, bin for bin, on the whole day."""
    assert_same_histogram(M.spread_histogram(real_book), sql_spread_histogram(real_con))
    assert_same_histogram(M.mid_histogram(real_book), sql_mid_histogram(real_con))


@needs_real
@pytest.mark.parametrize("seconds", [1, 10, 60])
def test_python_and_sql_agree_on_the_real_sample(real_book, real_trades, real_con, seconds):
    assert_same(M.spread_and_mid(real_book), sql_spread_and_mid(real_con))
    assert_same(M.mid_moves(real_book, seconds), sql_mid_moves(real_con, seconds))
    assert_same(M.minute_volume(M.minute_bins(real_trades)), sql_minute_volume(real_con))


@needs_real
def test_python_and_sql_agree_on_the_real_depth_row(real_con):
    snap = load.snapshot(REAL_BOOK, 431744)
    assert_same(M.depth_at_row(snap, 431744), sql_depth_at_row(real_con, 431744))


# ------------------------------------- 3. are the published numbers still true?

@needs_real
def test_the_shallow_ladder_the_page_quotes(real_ladder):
    """Integration: every number on the shallow-ladder page, on the real sample.

    Needs tools/fetch_data.py. Move one of these numbers and the page is wrong.
    """
    c = M.ladder_coverage(real_ladder)
    assert c.snapshots == 863465
    assert c.levels_visible == 20
    assert c.targets_btc == (0.5, 1.0, 2.0)
    assert c.rows_short == (2951, 18457, 79510)
    assert tuple(round(x, 2) for x in c.pct_short) == (0.34, 2.14, 9.21)
    assert tuple(round(x, 2) for x in c.thin_side_median_btc) == (0.40, 0.74, 1.47)
    assert round(c.thin_side_median_all_btc, 2) == 3.77
    assert round(c.window_median_usd, 2) == 1.65

    # the worked rows: 22 is the first snapshot short of 2 BTC
    thin = real_ladder.thin_total_btc
    assert int(np.argmax(thin < 2.0)) == 22
    assert round(float(thin[22]), 3) == 1.597
    assert round(float(real_ladder.ask_total_btc[22]), 3) == 1.597
    assert round(float(real_ladder.bid_total_btc[22]), 3) == 5.116
    # and the published depth row is covered on both sides
    assert float(thin[431744]) > 2.0
    assert round(float(real_ladder.bid_total_btc[431744]), 2) == 6.54
    assert round(float(real_ladder.ask_total_btc[431744]), 2) == 4.57


@needs_real
def test_the_rows_page_is_what_the_files_say():
    """Integration: every block on `docs/project/rows.md` is the row in the parquet.

    The page quotes rows verbatim — header and one CSV line, every column. If a
    regeneration is stale or a row index drifts, the numbers behind the pages stop
    being the numbers in the files, and this is the test that says so.
    """
    page = (ROOT / "docs" / "project" / "rows.md").read_text(encoding="utf-8")
    headings = re.findall(r"^## (book|trades) row ([\d,]+)", page, re.M)
    blocks = re.findall(r"```csv\n(.*?)\n```", page, re.S)
    assert len(headings) == len(blocks) >= 3

    for (table, index), block in zip(headings, blocks):
        path = REAL_BOOK if table == "book" else REAL_TRADES
        truth = load.row(path, int(index.replace(",", "")))
        header, values = list(csv.reader(io.StringIO(block)))[:2]
        assert header == list(truth), f"{table} row {index}: columns differ from the file"
        assert len(values) == len(header)
        for key, value in zip(header, values):
            want = truth[key]
            assert value == (str(want) if isinstance(want, int) else repr(want)), \
                f"{table} row {index} {key}: {value!r} != {want!r}"


def test_the_code_the_pages_quote_names_its_file():
    """The line directly above a quoted block is the path of the file it is.

    A reader never has to guess where a block came from, and the query is the `.sql`
    file verbatim — placeholders and all. Readers see `{row}`, `{seconds}`, `{t0}` in the
    query and the values the page used named in the prose, never a number formatted in: a
    page that inlines the value shows a constant where the code has a parameter, and
    nothing would say the two had come apart. This is the test that says so.

    The standalone examples — the pyarrow readers on the dataset pages, the use of the
    types on `checks/types.md` — are not files in this repository, so they carry no path;
    every block that is a file does. No data needed: this is a check on text.
    """
    sqls = {p.read_text(encoding="utf-8").rstrip("\n"): p.relative_to(ROOT).as_posix()
            for p in (ROOT / "src" / "datastudy").glob("sql_measures_*.sql")}
    quoted: list[tuple[Path, str, str, str]] = []      # page, language, label, body
    for page in sorted((ROOT / "docs").rglob("*.md")):
        lines = page.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if not line.startswith("```") or line == "```":
                continue
            end = lines.index("```", i + 1)
            j = i - 1
            while j >= 0 and not lines[j].strip():      # the label sits directly above
                j -= 1
            label = lines[j].strip().strip("`") if j >= 0 else ""
            quoted.append((page, line[3:], label, "\n".join(lines[i + 1:end])))
    assert sum(1 for _, lang, _, _ in quoted if lang == "sql") >= 5

    for page, lang, label, body in quoted:
        where = page.relative_to(ROOT)
        if lang == "sql":
            path = sqls.get(body)
            assert path, (
                f"{where} quotes SQL that is not a src/datastudy/sql_measures_*.sql file "
                f"verbatim — a placeholder filled in, or the query has drifted from the "
                f"file:\n{body}")
            assert label == path, f"{where}: the SQL is {path}, labelled {label!r}"
        elif lang == "python" and body.startswith("def "):
            # an excerpt of a function: the path above it is the module it is defined in
            assert label.endswith(".py") and (ROOT / label).is_file(), \
                f"{where}: no path above the excerpt, or not a file here: {label!r}"
            assert body.splitlines()[0] in (ROOT / label).read_text(encoding="utf-8"), \
                f"{where}: {body.splitlines()[0]!r} is not in {label}"


@needs_real
def test_the_sweep_the_page_walks_through():
    """Integration: row 508,616 — buying 1 BTC off the asks, level by level.

    Three rungs: 0.68681 BTC at 0.24 USD from the mid, a rung holding 0.00057 BTC at
    0.47, and 0.31262 of the 1.31262 BTC resting at 0.50, which is where the order
    finishes — and the distance the measure reports.
    """
    snap = load.snapshot(REAL_BOOK, 508616)
    curve = M.depth_curve(snap, 508616)
    d = M.depth_at_row(snap, 508616)

    assert d.mid_usd == pytest.approx(19319.23, abs=1e-9)
    assert tuple(round(x, 2) for x in d.ask_usd) == (0.24, 0.50, 0.50)
    assert tuple(round(x, 2) for x in d.bid_usd) == (0.58, 0.94, 1.09)

    # the three rungs the 1 BTC order takes
    assert [round(float(x), 2) for x in curve.ask.dist_usd[:3]] == [0.24, 0.47, 0.50]
    assert round(float(curve.ask.size_btc[0]), 5) == 0.68681
    assert round(float(curve.ask.size_btc[1]), 5) == 0.00057
    assert round(float(curve.ask.cum_btc[1]), 5) == 0.68738
    assert round(1.0 - float(curve.ask.cum_btc[1]), 5) == 0.31262        # left to fill
    assert round(float(curve.ask.size_btc[2]) - 0.31262, 5) == 1.00000   # left resting

    # the whole of level 2 is exactly 2 BTC, so 1 and 2 BTC answer the same 0.50 USD
    assert round(float(curve.ask.cum_btc[2]), 5) == 2.00000
    assert round(float(curve.ask.dist_usd[3]), 2) == 0.56     # where a bigger order goes

    # what the order costs: distance against size taken is the cash above the mid,
    # and the mid added back is the money — 19,319.5514 USD for 1 BTC
    taken = [0.68681, 0.00057, 0.31262]
    above_mid = sum(n * float(curve.ask.dist_usd[j]) for j, n in enumerate(taken))
    cost = sum(n * float(curve.ask.price_usd[j]) for j, n in enumerate(taken))
    assert round(above_mid, 7) == 0.3214123
    assert round(cost, 4) == 19319.5514
    running, spent = [], 0.0
    for j, n in enumerate(taken):
        spent += n * float(curve.ask.price_usd[j])
        running.append(round(spent, 4))
    assert running == [13268.8052, 13279.8174, 19319.5514]     # the table's last column
    assert [round(n * float(curve.ask.price_usd[j]), 4) for j, n in enumerate(taken)] == \
        [13268.8052, 11.0122, 6039.7340]
    assert round(cost - d.mid_usd, 7) == round(above_mid, 7)     # the two ways agree
    assert round(above_mid / 1.0 / d.mid_usd * 1e4, 2) == 0.17    # bps above the mid
    # the quoted spread of that row, and the three ways of stating the cost
    assert round(snap.spread_usd, 2) == 0.48
    assert round(2 * above_mid, 4) == 0.6428                      # "effective spread"
    assert round(above_mid - 0.24, 4) == 0.0814                   # beyond the half-spread
    assert round(100 * (above_mid / 0.24 - 1), 0) == 34          # % more than a small order
    assert round(100 * 0.31262, 0) == 31                          # size share of the last rung
    assert round(100 * 0.1563100 / above_mid, 0) == 49            # its share of the cost
    assert round(float(curve.ask.dist_usd[0]), 2) == 0.24         # of which: the spread
    assert round(above_mid - float(curve.ask.dist_usd[0]), 2) == 0.08   # and the walk

    # the bid side is 0.00161 BTC short of 2 BTC one rung earlier, so it answers 1.09
    assert round(float(curve.bid.cum_btc[7]), 5) == 1.99839
    assert round(2.0 - float(curve.bid.cum_btc[7]), 5) == 0.00161
    assert round(float(curve.bid.dist_usd[8]), 2) == 1.09


@needs_real
def test_the_spread_row_the_page_works_through():
    """Integration: row 431,763 — the definitions table and both ladder tables.

    A 0.41 USD spread on a 19,309.685 mid, and the seven rungs a side the page prints,
    each with its distance from the mid and the size resting there. The thirteen a
    side the tables omit are the same columns, further out.
    """
    snap = load.snapshot(REAL_BOOK, 431763)

    # the definitions table: best bid and best ask, and the two numbers off them
    assert snap.best_bid.price_usd == pytest.approx(19309.48, abs=1e-9)
    assert snap.best_ask.price_usd == pytest.approx(19309.89, abs=1e-9)
    assert snap.spread_usd == pytest.approx(0.41, abs=1e-9)
    assert snap.mid_usd == pytest.approx(19309.685, abs=1e-9)

    # the bid ladder, levels 0-6 — the distances are mid - price, positive below the mid
    assert [round(b.price_usd, 2) for b in snap.bids[:7]] == [
        19309.48, 19309.12, 19308.99, 19308.95, 19308.94, 19308.93, 19308.41]
    assert [round(snap.mid_usd - b.price_usd, 3) for b in snap.bids[:7]] == [
        0.205, 0.565, 0.695, 0.735, 0.745, 0.755, 1.275]
    assert [round(b.size_btc, 5) for b in snap.bids[:7]] == [
        0.00523, 0.20000, 0.05371, 0.12807, 0.05439, 0.02500, 0.05371]

    # the ask ladder, levels 0-6 — the distances are price - mid, positive above it
    assert [round(a.price_usd, 2) for a in snap.asks[:7]] == [
        19309.89, 19310.19, 19310.49, 19310.50, 19310.64, 19310.68, 19310.85]
    assert [round(a.price_usd - snap.mid_usd, 3) for a in snap.asks[:7]] == [
        0.205, 0.505, 0.805, 0.815, 0.955, 0.995, 1.165]
    assert [round(a.size_btc, 5) for a in snap.asks[:7]] == [
        0.02000, 0.15000, 0.00400, 0.10053, 0.12069, 0.04630, 0.01000]


@needs_real
def test_ladder_coverage_python_and_sql_agree(real_ladder, real_con):
    """Integration: the same LadderCoverage from both implementations.

    `assert_same` checks the type first — so the two must return the same shape —
    then every field. The totals are compared element by element as well, which is
    what pins the two queries to the same rows.
    """
    assert_same(M.ladder_coverage(real_ladder), sql_ladder_coverage(real_con))
    sql_bid, sql_ask = sql_ladder_totals(real_con)
    assert len(sql_bid) == len(real_ladder)
    assert np.allclose(sql_bid, real_ladder.bid_total_btc, rtol=1e-12, atol=0)
    assert np.allclose(sql_ask, real_ladder.ask_total_btc, rtol=1e-12, atol=0)


@needs_real
def test_real_sample_headlines(real_book, real_trades):
    """The numbers printed on the pages. If a future edit moves one, this fails."""
    s = M.spread_and_mid(real_book)
    assert s.snapshots == 863465
    assert round(s.spread_median_usd, 2) == 0.41
    assert round(s.spread_mean_usd, 3) == 0.426
    assert round(s.spread_p90_usd, 2) == 0.88
    assert round(s.spread_p99_usd, 2) == 1.36
    assert round(s.spread_max_usd, 2) == 15.62
    assert round(s.pct_le_half_usd, 1) == 59.5
    assert round(s.mid_mean_usd, 1) == 19325.8

    # the threshold is not a constant in the file: it is this book's median spread,
    # so every percentage below is "moved at least as far as the spread"
    for seconds, want in ((1, (0.29, 1.17, 4.19, 36.11, 38.0)),
                          (10, (1.17, 4.90, 12.20, 85.32, 79.3)),
                          (60, (3.40, 11.69, 25.60, 112.05, 92.5))):
        v = M.mid_moves(real_book, seconds)
        assert v.seconds == seconds
        assert v.threshold_usd == pytest.approx(s.spread_median_usd, rel=1e-12)
        assert (round(v.median_usd, 2), round(v.p90_usd, 2), round(v.p99_usd, 2),
                round(v.worst_usd, 2), round(v.pct_ge_threshold, 1)) == want, seconds

    # the row the pages quote is derived from the moment, not written down
    row = M.row_at(real_book, M.NOON_NS)
    assert row == 431744
    d = M.depth_at_row(load.snapshot(REAL_BOOK, row), row)
    assert tuple(round(x, 2) for x in d.bid_usd) == (0.44, 0.60, 0.72)
    assert tuple(round(x, 2) for x in d.ask_usd) == (0.98, 0.99, 1.10)
    assert d.mid_usd == pytest.approx(19312.155, abs=1e-9)

    m = M.minute_volume(M.minute_bins(real_trades))
    assert m.n_minutes == 1440
    assert round(m.vol_median_btc, 1) == 96.5
    assert round(m.vol_mean_btc, 0) == 115
    assert round(m.vol_max_btc, 0) == 1175
    assert m.busiest_minute == "11:29"
    assert m.fewest_prints == 446


@needs_real
def test_the_cadence_the_pages_quote(real_book, real_trades):
    """The 10 Hz grid and lag numbers, from the same series the charts draw."""
    c = M.book_cadence(real_book)
    assert isinstance(c, BookCadence)
    assert c.n == 863465
    assert c.gap_median_ms == 100.0
    assert c.gap_p99_ms == pytest.approx(101.0, abs=0.001)
    assert c.gap_max_ms == 300.0
    assert round(c.share_at_100ms, 1) == 94.5
    assert round(c.share_at_101ms, 1) == 5.5
    assert round(c.share_within_1ms, 1) == 98.0
    assert c.step_median == 22
    assert round(c.step_mean, 0) == 34
    assert c.step_max == 890
    assert round(c.lag_median_ms, 2) == 4.65
    assert round(c.lag_p99_ms, 2) == 7.27
    assert round(c.retained_pct, 1) == 2.9

    t = M.trade_cadence(real_trades)
    assert isinstance(t, TradeCadence)
    assert t.n == 2190208
    assert t.gap_median_ms == pytest.approx(1.0, abs=0.001)
    assert round(t.share_gap_le_1ms, 1) == 52.1
    assert t.gap_p99_ms == pytest.approx(526.0, abs=0.5)
    assert round(t.lag_median_ms, 2) == 5.09
    assert round(t.lag_p99_ms, 0) == 42
    assert t.distinct_ts == 1119333


@needs_real
def test_the_venue_rules_page_is_what_the_day_says():
    """Integration: the tick, the step and the dust on `market-rules.md`.

    The page takes `tickSize` and `stepSize` from Binance's API and claims the day's
    own prices and sizes sit on exactly that grid; and it counts the prints worth less
    than the `NOTIONAL` floor an order must meet. Move the data or move the measure
    and the page is wrong.
    """
    page = (ROOT / "docs" / "project" / "market-rules.md").read_text(encoding="utf-8")

    g = M.grid_step(load.book_series(REAL_BOOK), load.trade_series(REAL_TRADES))
    assert g.tick_usd == pytest.approx(0.01, abs=1e-12)
    assert g.step_btc == pytest.approx(0.00001, abs=1e-15)
    assert g.prices_off_tick == 0 and g.sizes_off_step == 0
    assert (g.prices, g.sizes) == (3917138, 2190208)
    assert round(g.min_price_usd, 2) == 19159.42 and g.max_price_usd == pytest.approx(19484.0)
    assert g.min_size_btc == pytest.approx(0.00001) and round(g.max_size_btc, 5) == 39.84923

    # the numbers the page prints are the ones above
    assert "| Values | 3,917,138 | 2,190,208 |" in page
    assert "| Coarsest grid every value sits on | **0.01** | **0.00001** |" in page
    assert "| Values off that grid | 0 | 0 |" in page

    # and the dust: prints below the 5 USDT notional floor the API states
    dust = M.prints_below_notional(load.trade_series(REAL_TRADES), 5.0)
    assert dust == 22528
    assert "## Dust: 22,528 prints below the minimum notional" in page


@needs_real
def test_the_histograms_the_page_quotes(real_book):
    """Integration: the two distributions the spread page prints, on the whole day.

    40 bins of 0.05 USD, 862,445 snapshots inside them and 1,020 past the 2.00 USD cap —
    and the modal bin is 0.00–0.05 USD, a fifth of the day at one or two ticks. The mid
    lands in 324 bands of 1.00 USD, from 19,160 to 19,483, with all 863,465 inside them.
    """
    h = M.spread_histogram(real_book)
    assert len(h) == 40
    assert h.binned == 862445 and h.over == 1020
    assert h.binned + h.over == 863465
    assert int(h.counts[0]) == 207076
    assert round(100 * int(h.counts[0]) / 863465, 1) == 24.0

    m = M.mid_histogram(real_book)
    assert len(m) == 324                       # 19,160 .. 19,483 USD
    assert m.edges_usd[0] == pytest.approx(19160.0)
    assert m.edges_usd[-1] == pytest.approx(19484.0)
    assert m.binned == 863465 and m.over == 0


# ------------- 4. are the results typed, and is the calculation separated?

# ------------------------- 5. the shallow ladder — unit (no data), then integration

def ladder_of(bid_totals, ask_totals, windows, levels: int = 20) -> LadderSeries:
    """A `LadderSeries` from literals — the unit tests need no file at all."""
    n = len(bid_totals)
    return LadderSeries(
        ts_ns=np.arange(n, dtype=np.int64),
        mid_usd=np.full(n, 100.0),
        bid_total_btc=np.array(bid_totals, dtype=float),
        ask_total_btc=np.array(ask_totals, dtype=float),
        bid_window_usd=np.array(windows, dtype=float),
        ask_window_usd=np.array(windows, dtype=float),
        levels=levels,
    )


def test_ladder_coverage_is_one_entry_per_target():
    """The Python reduction, on six snapshots whose answers fit on this line.

    Thin side per snapshot = min(bid, ask) = 2.5, 5.0, 1.5, 1.2, 0.3, 2.0 — snapshot
    2 runs out on the bid side and snapshot 3 on the ask side, so both sides count.
    Targets 0.1, 0.5, 1.0, 2.0 give 0, 1, 1 and 3 short snapshots.
    """
    lad = ladder_of(bid_totals=[6.0, 5.0, 1.5, 4.0, 0.3, 2.0],
                    ask_totals=[2.5, 5.0, 3.0, 1.2, 2.0, 2.0],
                    windows=[1.0, 2.0, 0.5, 1.5, 0.25, 3.0], levels=20)

    cov = M.ladder_coverage(lad, targets=(0.1, 0.5, 1.0, 2.0))

    assert cov.snapshots == 6
    assert cov.levels_visible == 20
    assert cov.targets_btc == (0.1, 0.5, 1.0, 2.0)

    # one entry per target, all four fields aligned with targets_btc
    assert cov.rows_short == (0, 1, 1, 3)
    assert cov.pct_short == pytest.approx((0.0, 100 / 6, 100 / 6, 50.0), abs=1e-12)
    assert cov.thin_side_median_btc[1] == pytest.approx(0.3, abs=1e-12)
    assert cov.thin_side_median_btc[2] == pytest.approx(0.3, abs=1e-12)
    assert cov.thin_side_median_btc[3] == pytest.approx(1.2, abs=1e-12)
    # a target nothing comes up short of has no median to report: nan, not a crash
    assert math.isnan(cov.thin_side_median_btc[0])
    assert len({len(cov.rows_short), len(cov.pct_short),
                len(cov.thin_side_median_btc), len(cov.targets_btc)}) == 1

    # the whole day: thin side sorted 0.3, 1.2, 1.5, 2.0, 2.5, 5.0 -> 1.75
    assert cov.thin_side_median_all_btc == pytest.approx(1.75, abs=1e-12)
    assert cov.window_median_usd == pytest.approx(1.25, abs=1e-12)

def test_ladder_coverage_on_the_fixture_is_never_short(ladder):
    """The fixture cannot exercise the shallow ladder: its thinnest row holds
    exactly 2.0 BTC, so every walk lands on the last rung instead of past it."""
    assert ladder.levels == F.LEVELS
    c = M.ladder_coverage(ladder)
    assert c.snapshots == len(F.BOOK_ROWS)
    assert c.levels_visible == F.LEVELS
    assert c.rows_short == (0, 0, 0)
    assert c.pct_short == (0.0, 0.0, 0.0)
    assert all(x != x for x in c.thin_side_median_btc)   # nan: no short rows
    assert c.thin_side_median_all_btc == pytest.approx(2.5, abs=1e-12)
    assert c.window_median_usd == pytest.approx(0.40, abs=1e-12)


def test_results_are_the_declared_types(book, trades, snapshot):
    """Nothing returns a dict or a bare array."""
    assert isinstance(M.spread_and_mid(book), SpreadAndMid)
    assert isinstance(M.mid_moves(book, 1), MidMoves)
    assert isinstance(M.depth_at_row(snapshot), DepthAtRow)
    assert isinstance(M.minute_volume(M.minute_bins(trades)), MinuteVolume)
    assert isinstance(M.grid_step(book, trades), GridStep)


def test_measures_are_reductions_of_the_series(book, trades, snapshot):
    """Each published measure is a reduction of a series the charts also draw."""
    curve = M.depth_curve(snapshot)
    got = M.depth_at_row(snapshot)
    assert got.mid_usd == pytest.approx(curve.mid_usd, abs=1e-12)
    assert len(got.targets_btc) == len(got.bid_usd) == len(got.ask_usd) == 3

    bins = M.minute_bins(trades)
    vol = M.minute_volume(bins)
    assert vol.vol_max_btc == pytest.approx(float(bins.vol_btc.max()), rel=1e-12)
    assert vol.n_minutes == int(bins.present.sum())

    # the mid-moves measure counts exactly the windows the chart's series holds
    moves = M.mid_move_series(book, 1)
    mm = M.mid_moves(book, 1)
    assert moves.horizon_s == 1
    assert mm.windows == len(moves)
    assert mm.median_usd == pytest.approx(float(np.median(moves.move_usd)), rel=1e-12)
    assert mm.worst_usd == pytest.approx(float(moves.move_usd.max()), rel=1e-12)
    assert mm.pct_ge_threshold == pytest.approx(
        100 * (moves.move_usd >= mm.threshold_usd).mean(), rel=1e-12)

    # the depth measure reads the same cumulative curve the chart plots
    for target, dist in zip(got.targets_btc, got.bid_usd):
        k = int(np.searchsorted(curve.bid.cum_btc, target))
        assert dist == pytest.approx(float(curve.bid.dist_usd[k]), rel=1e-12)


FIGURE_SCRIPTS = ["make_dataset_figures.py", "make_book_figures.py",
                  "make_trades_figures.py", "make_ladder_figures.py"]


@pytest.mark.parametrize("name", FIGURE_SCRIPTS)
def test_figure_scripts_draw_from_the_measures(name):
    """A chart must not recompute a published number for itself.

    If one of these scripts goes back to reading the parquet and reducing it
    locally, a chart and a page can disagree and no other test here would notice.
    """
    src = (TOOLS / name).read_text(encoding="utf-8")
    assert "datastudy" in src, f"{name} does not import the datastudy package"
    assert src.count("measures.") >= 1, f"{name} imports the package but never calls a measure"
    assert "np.bincount" not in src or name == "make_dataset_figures.py", \
        f"{name} bins the data itself instead of using measures.minute_bins"
