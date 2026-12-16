#!/usr/bin/env python3
"""Do the Python and the SQL agree — and are either of them right?

Four questions, four kinds of test:

1. **Right**: a synthetic fixture (`src/datastudy/fixture.py`) whose answers are known by
   hand, so a bug shared by both implementations is caught. Two implementations
   agreeing proves nothing if they are both wrong.
2. **Agree**: the same measure from `measures.py` (numpy) and `sql_measures.py`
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

import dataclasses
from pathlib import Path

import pytest

from datastudy import fixture as F
from datastudy import load
from datastudy import measures as M
from datastudy import sql_measures as S
from datastudy.measures import DAY_START_NS  # noqa: F401  (the fixture's day)
from datastudy.schema import (BookCadence, BookSeries, DepthAtRow, MidMoves,
                              MinuteVolume, SpreadAndMid, TradeCadence, TradeSeries)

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
    return S.connect(*fixture_files)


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
    return S.connect(REAL_BOOK, REAL_TRADES)


# ------------------------------------------ 1. are the answers correct?
# The fixture's answers are worked out by hand in `src/datastudy/fixture.py`, so these
# catch a bug that both implementations share.

def test_spread_and_mid_python_is_right(book):
    assert_same(M.spread_and_mid(book), F.EXPECTED_SPREAD)


def test_spread_and_mid_sql_is_right(con):
    assert_same(S.spread_and_mid(con), F.EXPECTED_SPREAD)


def test_mid_moves_python_is_right(book):
    assert_same(M.mid_moves(book, 1), F.EXPECTED_MOVES_1S)


def test_mid_moves_sql_is_right(con):
    assert_same(S.mid_moves(con, 1), F.EXPECTED_MOVES_1S)


def test_depth_python_is_right(snapshot):
    assert_same(M.depth_at_row(snapshot), F.EXPECTED_DEPTH)


def test_depth_sql_is_right(con):
    assert_same(S.depth_at_row(con, 0), F.EXPECTED_DEPTH)


def test_minute_volume_python_is_right(trades):
    assert_same(M.minute_volume(M.minute_bins(trades)), F.EXPECTED_MINUTES)


def test_minute_volume_sql_is_right(con):
    assert_same(S.minute_volume(con), F.EXPECTED_MINUTES)


def test_the_fixture_loader_returns_the_same_row_as_the_literal(fixture_files):
    """`fixture.snapshot()` (no file) and `load.snapshot()` (through parquet) agree."""
    assert load.snapshot(fixture_files[0], 0) == F.snapshot(0)


def test_pre_day_rows_are_excluded(trades):
    """The fixture's 23:59:59.989 row is 9 BTC. If it leaked into the bins the
    maximum would be 10.0 BTC and there would be three minutes."""
    bins = M.minute_bins(trades)
    assert int(bins.in_day.sum()) == len(trades) - 1
    v = M.minute_volume(bins)
    assert v.n_minutes == 2
    assert v.vol_max_btc == pytest.approx(1.0, abs=1e-9)


# --------------------------------------- 2. do the two implementations agree?

def test_python_and_sql_agree_on_the_fixture(book, trades, snapshot, con):
    assert_same(M.spread_and_mid(book), S.spread_and_mid(con))
    assert_same(M.mid_moves(book, 1), S.mid_moves(con, 1))
    assert_same(M.depth_at_row(snapshot), S.depth_at_row(con, 0))
    assert_same(M.minute_volume(M.minute_bins(trades)), S.minute_volume(con))


@needs_real
@pytest.mark.parametrize("seconds", [1, 10, 60])
def test_python_and_sql_agree_on_the_real_sample(real_book, real_trades, real_con, seconds):
    assert_same(M.spread_and_mid(real_book), S.spread_and_mid(real_con))
    assert_same(M.mid_moves(real_book, seconds), S.mid_moves(real_con, seconds))
    assert_same(M.minute_volume(M.minute_bins(real_trades)), S.minute_volume(real_con))


@needs_real
def test_python_and_sql_agree_on_the_real_depth_row(real_con):
    snap = load.snapshot(REAL_BOOK, 431744)
    assert_same(M.depth_at_row(snap, 431744), S.depth_at_row(real_con, 431744))


# ------------------------------------- 3. are the published numbers still true?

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

    for seconds, want in ((1, (0.29, 1.17, 4.19, 36.11, 37.8)),
                          (10, (1.17, 4.90, 12.20, 85.32, 79.2)),
                          (60, (3.40, 11.69, 25.60, 112.05, 92.5))):
        v = M.mid_moves(real_book, seconds)
        assert v.seconds == seconds
        assert (round(v.median_usd, 2), round(v.p90_usd, 2), round(v.p99_usd, 2),
                round(v.worst_usd, 2), round(v.pct_ge_threshold, 1)) == want, seconds

    d = M.depth_at_row(load.snapshot(REAL_BOOK, 431744), 431744)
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


# ------------- 4. are the results typed, and is the calculation separated?

def test_results_are_the_declared_types(book, trades, snapshot):
    """Nothing returns a dict or a bare array."""
    assert isinstance(M.spread_and_mid(book), SpreadAndMid)
    assert isinstance(M.mid_moves(book, 1), MidMoves)
    assert isinstance(M.depth_at_row(snapshot), DepthAtRow)
    assert isinstance(M.minute_volume(M.minute_bins(trades)), MinuteVolume)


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

    # the depth measure reads the same cumulative curve the chart plots
    import numpy as np
    for target, dist in zip(got.targets_btc, got.bid_usd):
        k = int(np.searchsorted(curve.bid.cum_btc, target))
        assert dist == pytest.approx(float(curve.bid.dist_usd[k]), rel=1e-12)


FIGURE_SCRIPTS = ["make_dataset_figures.py", "make_book_figures.py",
                  "make_trades_figures.py"]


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
