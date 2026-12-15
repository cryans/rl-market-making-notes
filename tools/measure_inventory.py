"""Believed vs actual inventory, measured on the REAL sample day (2022-10-01).

WHY THIS EXISTS
---------------
`tools/run_comparison.py` measured the `"BOOK"`-fill blind spot on a *synthetic*
feed. The analysed repo's strategies disagree about their own position:

    actual      net of every fill that happened (only reconstructable from trades)
    believed    `self.inventory`, updated on `execute == "TRADE"` ONLY
                (strategies/rl.py:297, strategies/baselines.py:342)
    implied     `inventory_ratio` binned into the agent's state
                (strategies/rl.py:443-476 state_space[0] = (8, 0, 1, True))

A fill caused by the *book* crossing a resting order is labelled `"BOOK"`
(environment/env.py:313-335) and the strategy counts only `"TRADE"`. So the
believed position drifts away from the real one, and the believed one is what the
state, the reward and the position-limit logic all read.

This script replays the author's own day through the author's own fill rule and
reports the drift. It does NOT re-implement the fill rule: `Real_Data_Env` from
the analysed repository does every fill, unmodified. Only the *streaming* part is
ours — the day is 3.05 M events, which will not fit in memory as dataclasses, so
the env's market-event queue is replaced by a lazy one-element queue
(`_Stream`); the env reads it through the same three operations
(`len`, `[0]`, `popleft`) it uses on its deque.

WHAT IS MEASURED
----------------
Three quoting policies, quoted at the author's settings (EXECUTION_DELAY 1e-8,
MARKET_EVENT_DELAY 1e-6, +/-0.1 BTC band, 0.05 s between orders, 0.001 BTC size):

  touch_actual     the naive BestPos rule; inventory counted on EVERY fill
                   (what the author's BestPosStrategy does)
  touch_believed   the same rule, but the limit check reads the TRADE-only
                   inventory (what a TRADE-only tracker would do at the touch)
  stoikov_believed the author's Stoikov rule, gamma = k = 5 (model/Stoikov_params.txt),
                   inventory TRADE-only as in strategies/baselines.py:342

`--validate` cross-checks the drivers against the repository's own
BestPosStrategy/StoikovStrategy on a prefix of the day: the fill streams must be
identical, event for event.

Run:
    PYTHONDONTWRITEBYTECODE=1 python3 \
        tools/measure_inventory.py [--validate] [--max-events N]

`PYTHONDONTWRITEBYTECODE=1` is not optional: the analysed repository is read-only
and this script imports its modules.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))

from synthetic_feed import REPO  # noqa: E402  (puts the clone + shim on sys.path)

from environment.env import (  # noqa: E402
    MarketEvent,
    OrderBook,
    OwnTrade,
    Real_Data_Env,
    Trade,
    update_best_positions,
)

OUT = HERE / "out"
DATA = HERE / "data" / "sample.crypto.lake"

# The author's own constants (market_making.ipynb cells 9 and 12)
EXECUTION_DELAY = 1e-8
MARKET_EVENT_DELAY = 1e-6
MIN_POS, MAX_POS = -0.1, 0.1
DELAY = 5e-2
SIZE = 0.001
GAMMA, K = 5.0, 5.0            # model/Stoikov_params.txt
INV_SPACE = (8, 0, 1, True)    # RLStrategy.state_space[0]: inventory ratio

BOOK_PQ = DATA / "book/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet"
TRADES_PQ = DATA / "trades/exchange=BINANCE/symbol=BTC-USDT/dt=2022-10-01/1.snappy.parquet"


# ---------------------------------------------------------------------------
# Streaming the day
# ---------------------------------------------------------------------------
class _Stream:
    """A one-element lazy stand-in for the deque `Real_Data_Env` expects.

    The env only ever asks it three things: `len(q) == 0`, `q[0]`, `q.popleft()`.
    Kept minimal so the env's own code paths are the ones doing the work.
    """

    __slots__ = ("_it", "_head", "_done")

    def __init__(self, iterator):
        self._it = iter(iterator)
        self._head = None
        self._done = False
        self._fill()

    def _fill(self):
        if self._head is None and not self._done:
            try:
                self._head = next(self._it)
            except StopIteration:
                self._done = True

    def __len__(self):
        self._fill()
        return 0 if self._head is None else 1

    def __getitem__(self, i):
        self._fill()
        if i != 0 or self._head is None:
            raise IndexError(i)
        return self._head

    def popleft(self):
        self._fill()
        value, self._head = self._head, None
        return value


class StreamEnv(Real_Data_Env):
    """`Real_Data_Env`, but with a lazy market-event queue instead of a list."""

    def __init__(self, iterator, execution_latency, market_event_latency):
        super().__init__([], execution_latency, market_event_latency)
        self.market_event_queue = _Stream(iterator)


def load_day(levels: int = 1) -> dict:
    """Top `levels` of book + trades for the day, as nanosecond int64 arrays."""
    bcols = ["timestamp", "receipt_timestamp"]
    tcols = ["timestamp", "receipt_timestamp", "side", "price", "amount"]
    for i in range(levels):
        bcols += [f"bid_{i}_price", f"bid_{i}_size", f"ask_{i}_price", f"ask_{i}_size"]

    b = pq.read_table(BOOK_PQ, columns=bcols).to_pydict()
    t = pq.read_table(TRADES_PQ, columns=tcols).to_pydict()

    return {
        "book_ts": np.asarray(b["timestamp"], dtype=np.int64),
        "book_rc": np.asarray(b["receipt_timestamp"], dtype=np.int64),
        "bid_px": np.column_stack([np.asarray(b[f"bid_{i}_price"], dtype=float) for i in range(levels)]),
        "bid_sz": np.column_stack([np.asarray(b[f"bid_{i}_size"], dtype=float) for i in range(levels)]),
        "ask_px": np.column_stack([np.asarray(b[f"ask_{i}_price"], dtype=float) for i in range(levels)]),
        "ask_sz": np.column_stack([np.asarray(b[f"ask_{i}_size"], dtype=float) for i in range(levels)]),
        "tr_ts": np.asarray(t["timestamp"], dtype=np.int64),
        "tr_rc": np.asarray(t["receipt_timestamp"], dtype=np.int64),
        "tr_side": np.asarray([s == "buy" for s in t["side"]], dtype=bool),  # True = buy
        "tr_px": np.asarray(t["price"], dtype=float),
        "tr_qty": np.asarray(t["amount"], dtype=float),
    }


def event_stream(day: dict, max_events: int | None = None, test_frac: float = 0.8, holder=None):
    """Yield MarketEvent in the author's order: sorted by (exchange_ts, receive_ts).

    `utils/load_data.py:compute_market_event` merges books and trades by
    `(exchange_ts, receive_ts)`. Checked on this day: neither table has duplicate
    keys and no book key equals a trade key, so a plain ordered merge is exactly
    equivalent to the author's dict-based merge (which would have collapsed them).

    Times become float seconds, as the author's loader makes them
    (`DataFrame[...].apply(lambda x: x.timestamp())`).
    """
    n_book, n_tr = len(day["book_ts"]), len(day["tr_ts"])
    kind = np.concatenate([np.zeros(n_book, np.int8), np.ones(n_tr, np.int8)])
    ex = np.concatenate([day["book_ts"], day["tr_ts"]])
    rc = np.concatenate([day["book_rc"], day["tr_rc"]])
    order = np.lexsort((kind, rc, ex))[: (max_events or len(kind))]

    boundary = int(test_frac * len(kind))     # the author's test window starts here
    bid_px, bid_sz, ask_px, ask_sz = day["bid_px"], day["bid_sz"], day["ask_px"], day["ask_sz"]
    tr_side, tr_px, tr_qty = day["tr_side"], day["tr_px"], day["tr_qty"]

    for k, i in enumerate(order):
        ex_s = ex[i] / 1e9
        rc_s = rc[i] / 1e9
        if k == boundary and holder is not None:
            holder["test_start_receive_ts"] = rc_s
        if kind[i] == 0:
            asks = [(ask_px[i][j], ask_sz[i][j]) for j in range(ask_px.shape[1])]
            bids = [(bid_px[i][j], bid_sz[i][j]) for j in range(bid_px.shape[1])]
            yield MarketEvent(ex_s, rc_s, OrderBook(ex_s, rc_s, asks, bids), None)
        else:
            j = i - n_book          # trades were concatenated after the books
            side = "buy" if tr_side[j] else "sell"
            yield MarketEvent(ex_s, rc_s, None, Trade(ex_s, rc_s, side, tr_px[j], tr_qty[j]))


def materialise(day: dict, max_events: int) -> list:
    """The first `max_events` events as a plain list, for the validation runs."""
    return list(event_stream(day, max_events=max_events))


# ---------------------------------------------------------------------------
# The strategies' state bin, taken from the repo's own rule
# ---------------------------------------------------------------------------
def inv_bin(inv: float) -> int:
    """`inventory_ratio` binned exactly as RLStrategy.state_to_index bins it.

    state_space[0] = (8, 0, 1, True): the flag means "bin the extremes": below 0
    -> bin 0, above 1 -> bin 9 (8 + 1), otherwise int(ratio * (8 - 1) + 1).
    """
    levels, lo, hi, flag = INV_SPACE
    ratio = (inv - MIN_POS) / (MAX_POS - MIN_POS)   # utils/features.py:inventory_ratio
    if flag and ratio < lo:
        return 0
    if ratio > hi:
        return levels + 1
    return int(ratio * (levels - 1) + flag)


# ---------------------------------------------------------------------------
# Drivers — the author's placement loops, without retaining the event stream
# ---------------------------------------------------------------------------
class Book:
    """What one policy run produced: its fill stream, nothing else retained."""

    def __init__(self):
        self.fills: list[tuple[float, str, float, float, str]] = []  # ts, side, px, size, execute
        self.quotes = 0
        self.ticks = 0
        self.last_receive_ts = float("nan")


def drive_touch(env, *, believed_limits: bool) -> Book:
    """`BestPosStrategy.run`, mirrored; quoting at the touch every `delay`.

    With `believed_limits=False` this is the author's BestPosStrategy (it adds
    every fill to `self.inventory`). With `believed_limits=True` the limit check
    reads the TRADE-only inventory instead — the same fills, the accounting the
    RL and Stoikov strategies use.
    """
    out = Book()
    best_bid, best_ask = -np.inf, np.inf
    prev_time = -np.inf
    ongoing: dict[int, object] = {}
    inv_actual = 0.0
    inv_believed = 0.0
    hold_time = min(DELAY * 5, 5e-2)

    while True:
        receive_ts, updates = env.tick()
        if updates is None:
            break
        out.ticks += 1
        out.last_receive_ts = receive_ts

        for update in updates:
            if isinstance(update, MarketEvent):
                best_bid, best_ask = update_best_positions(best_bid, best_ask, update)
            else:                                        # OwnTrade
                out.fills.append(
                    (update.exchange_ts, update.side, update.price, update.size, update.execute)
                )
                ongoing.pop(update.order_id, None)
                signed = update.size if update.side == "buy" else -update.size
                inv_actual += signed
                if update.execute == "TRADE":
                    inv_believed += signed

        inv = inv_believed if believed_limits else inv_actual
        if receive_ts - prev_time >= DELAY and not ongoing:
            prev_time = receive_ts
            if inv > MAX_POS:
                o = env.place_order(receive_ts, SIZE, "sell", best_ask)
                ongoing[o.order_id] = o
            elif inv < MIN_POS:
                o = env.place_order(receive_ts, SIZE, "buy", best_bid)
                ongoing[o.order_id] = o
            else:
                for side, px in (("buy", best_bid), ("sell", best_ask)):
                    o = env.place_order(receive_ts, SIZE, side, px)
                    ongoing[o.order_id] = o
            out.quotes += 1

        for oid in [k for k, o in ongoing.items() if o.place_ts < receive_ts - hold_time]:
            env.cancel_order(receive_ts, oid)
            ongoing.pop(oid, None)

    return out


def drive_stoikov(env, gamma: float = GAMMA, k: float = K) -> Book:
    """`StoikovStrategy.run`, mirrored — believed inventory, as the repo has it."""
    out = Book()
    best_bid, best_ask = -np.inf, np.inf
    prev_time = -np.inf
    ongoing: dict[int, object] = {}
    mids: deque[float] = deque(maxlen=500)
    mid_price = float("nan")
    inv_believed = 0.0
    hold_time = min(DELAY * 5, 5e-2)

    while True:
        receive_ts, updates = env.tick()
        if updates is None:
            break
        out.ticks += 1
        out.last_receive_ts = receive_ts

        for update in updates:
            if isinstance(update, MarketEvent):
                best_bid, best_ask = update_best_positions(best_bid, best_ask, update)
                mid_price = (best_bid + best_ask) / 2
                mids.append(mid_price)
            else:                                        # OwnTrade
                out.fills.append(
                    (update.exchange_ts, update.side, update.price, update.size, update.execute)
                )
                ongoing.pop(update.order_id, None)
                if update.execute == "TRADE":            # baselines.py:342
                    inv_believed += update.size if update.side == "buy" else -update.size

        if receive_ts - prev_time >= DELAY and not ongoing:
            prev_time = receive_ts
            sigma = float(np.std(mids)) if len(mids) == 500 else 1.0
            sigma = sigma * float(np.sqrt(1 / 0.032))
            dt = 0.1
            q = inv_believed
            reservation = mid_price - q * gamma * (sigma ** 2) * dt
            deltas = gamma * (sigma ** 2) * dt + 2 / gamma * np.log(1 + gamma / k)
            bid_px = float(np.round(reservation - deltas / 2, 1))
            ask_px = float(np.round(reservation + deltas / 2, 1))
            for side, px in (("buy", bid_px), ("sell", ask_px)):
                o = env.place_order(receive_ts, SIZE, side, px)
                ongoing[o.order_id] = o
            out.quotes += 1

        for oid in [x for x, o in ongoing.items() if o.place_ts < receive_ts - hold_time]:
            env.cancel_order(receive_ts, oid)
            ongoing.pop(oid, None)

    return out


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def band(x: float) -> bool:
    return MIN_POS <= x <= MAX_POS


def summarise(book: Book, name: str, end_ts: float, test_start_ts: float | None) -> dict:
    """Time-weighted metrics from the fill stream.

    The inventory is piecewise constant, so it is exact to weight each state by
    the time until the next fill — no sampling, no interpolation. `end_ts` is the
    timestamp of the last event the run covered (not the end of the day: a
    truncated run must not weight its final state over the missing hours).
    """
    fills = book.fills
    if not fills:
        return {"name": name, "fills": 0}

    t = np.array([f[0] for f in fills], dtype=float)
    signed = np.array([(f[3] if f[1] == "buy" else -f[3]) for f in fills], dtype=float)
    trade = np.array([f[4] == "TRADE" for f in fills], dtype=bool)

    # Piecewise-constant inventory paths, evaluated at fill times.
    inv_actual = np.cumsum(signed)
    inv_believed = np.cumsum(np.where(trade, signed, 0.0))

    # Time weights: each state holds until the next fill, the last until end_ts.
    edges = np.append(t[1:], max(end_ts, t[-1]))
    dur = np.maximum(edges - t, 0.0)
    total = float(dur.sum()) or 1.0

    gap = inv_actual - inv_believed
    outside_actual = np.array([not band(x) for x in inv_actual])
    outside_believed = np.array([not band(x) for x in inv_believed])
    bins_a = np.array([inv_bin(x) for x in inv_actual])
    bins_b = np.array([inv_bin(x) for x in inv_believed])

    def w(mask):
        return float(dur[mask].sum() / total)

    out = {
        "name": name,
        "ticks": book.ticks,
        "quotes": book.quotes,
        "fills": int(len(fills)),
        "fills_trade_print": int(trade.sum()),
        "fills_book_cross": int((~trade).sum()),
        "book_cross_share": float((~trade).mean()),
        "fills_book_cross_buy": int(((~trade) & (signed > 0)).sum()),
        "fills_book_cross_sell": int(((~trade) & (signed < 0)).sum()),
        "fills_per_hour": float(len(fills) / (total / 3600)),
        "inventory_final_actual": float(inv_actual[-1]),
        "inventory_final_believed": float(inv_believed[-1]),
        "inventory_gap_final": float(gap[-1]),
        "inventory_gap_max_abs": float(np.max(np.abs(gap))),
        "inventory_actual_max": float(np.max(inv_actual)),
        "inventory_actual_min": float(np.min(inv_actual)),
        "inventory_believed_max": float(np.max(inv_believed)),
        "inventory_believed_min": float(np.min(inv_believed)),
        "share_time_actually_outside_band": w(outside_actual),
        "share_time_believed_outside_band": w(outside_believed),
        "share_time_outside_but_believing_inside": w(outside_actual & ~outside_believed),
        "share_time_bin_mismatch": w(bins_a != bins_b),
        "max_bin_gap": int(np.max(np.abs(bins_a - bins_b))),
        "share_time_believed_in_band_state_reality_breached": w(
            outside_actual & ~outside_believed & (bins_b >= 1) & (bins_b <= INV_SPACE[0])
        ),
        "day_span_hours": total / 3600,
        # kept out of the JSON; saved as arrays for the figure
        "_paths": {"ts": t, "inv_actual": inv_actual, "inv_believed": inv_believed},
    }

    if test_start_ts is not None and t[-1] > test_start_ts:
        m = t >= test_start_ts
        if m.any():
            out["test_window_fills"] = int(m.sum())
            out["test_window_book_cross_share"] = float((~trade)[m].mean())
            out["test_window_share_time_outside_but_believing_inside"] = w(
                m & outside_actual & ~outside_believed
            )
            out["test_window_bin_mismatch"] = w(m & (bins_a != bins_b))
    return out


# ---------------------------------------------------------------------------
# Are the invisible fills the adverse ones?
# ---------------------------------------------------------------------------
def mid_series(day: dict) -> tuple[np.ndarray, np.ndarray]:
    """Mid price as the strategy could see it: (receive time, mid), sorted."""
    ts = day["book_rc"] / 1e9
    mid = (day["bid_px"][:, 0] + day["ask_px"][:, 0]) / 2.0
    order = np.argsort(ts, kind="stable")
    return ts[order], mid[order]


def mark_out(book: Book, mid_ts: np.ndarray, mid: np.ndarray, horizon_s: float) -> dict:
    """Signed mark-out per fill at `horizon_s`, split by how the fill was labelled.

    Positive = the mid moved in our favour after the fill. A "BOOK" fill happens
    because the book crossed our resting order, which is the market moving
    *through* us, so if the blind spot hides a systematically bad fill this is
    where it shows.
    """
    out = {"BOOK": [], "TRADE": []}
    late = [np.searchsorted(mid_ts, f[0] + horizon_s) for f in book.fills]
    for f, i in zip(book.fills, late):
        if i >= len(mid):
            continue
        m = float(mid[i])
        _, side, price, size, execute = f
        out[execute].append((m - price) * size if side == "buy" else (price - m) * size)
    res = {}
    for k, v in out.items():
        arr = np.asarray(v, dtype=float)
        tag = f"{horizon_s:g}s"
        res[f"markout_{tag}_{k.lower()}_per_fill"] = float(arr.mean()) if len(arr) else float("nan")
        res[f"markout_{tag}_{k.lower()}_total"] = float(arr.sum()) if len(arr) else 0.0
        res[f"markout_{tag}_{k.lower()}_n"] = int(len(arr))
    return res


# ---------------------------------------------------------------------------
# Validation against the repository's own strategies
# ---------------------------------------------------------------------------
def validate(day: dict, max_books: int, tol: float = 0.0) -> bool:
    """Run the repo's own BestPos/Stoikov on a prefix; the fill streams must match."""
    from strategies.baselines import BestPosStrategy, StoikovStrategy

    # A prefix that ends on a book event, so the two drivers see the same feed.
    events = []
    n_books = 0
    for e in event_stream(day):
        events.append(e)
        if e.orderbook is not None:
            n_books += 1
        if n_books >= max_books:
            break
    n = len(events)
    print(f"validation prefix: {n} events, {n_books} book snapshots", flush=True)

    # The stream must be the day's own rows, in the day's own order — a wrong
    # index here would validate a driver against a feed that is not the data.
    books = [e for e in events if e.orderbook is not None]
    trs = [e for e in events if e.trade is not None]
    feed_ok = len(books) == n_books
    for k, e in enumerate(books):
        if (e.orderbook.bids[0][0] != day["bid_px"][k][0]
                or e.orderbook.asks[0][0] != day["ask_px"][k][0]
                or e.orderbook.exchange_ts != day["book_ts"][k] / 1e9):
            feed_ok = False
            break
    for k, e in enumerate(trs):
        if (e.trade.price != day["tr_px"][k]
                or e.trade.exchange_ts != day["tr_ts"][k] / 1e9
                or e.trade.side != ("buy" if day["tr_side"][k] else "sell")):
            feed_ok = False
            break
    print(f"  feed matches the parquet rows, in order: {feed_ok} "
          f"({len(books)} books, {len(trs)} trades checked)", flush=True)

    ok = feed_ok
    for label, mine, theirs in [
        (
            "BestPos (touch, actual)",
            lambda ev: drive_touch(StreamEnv(iter(ev), EXECUTION_DELAY, MARKET_EVENT_DELAY),
                                   believed_limits=False),
            lambda: BestPosStrategy(min_position=MIN_POS, max_position=MAX_POS, delay=DELAY,
                                    trade_size=SIZE, log=False).run(
                Real_Data_Env(list(events), EXECUTION_DELAY, MARKET_EVENT_DELAY), count=10 ** 9),
        ),
        (
            "Stoikov (believed)",
            lambda ev: drive_stoikov(StreamEnv(iter(ev), EXECUTION_DELAY, MARKET_EVENT_DELAY)),
            lambda: StoikovStrategy(min_position=MIN_POS, max_position=MAX_POS, delay=DELAY,
                                    trade_size=SIZE, risk_aversion=GAMMA, k=K, log=False).run(
                Real_Data_Env(list(events), EXECUTION_DELAY, MARKET_EVENT_DELAY), count=10 ** 9),
        ),
    ]:
        got = mine(events).fills
        res = theirs()
        trades = res[0]                                  # both return trades_list first
        theirs_fills = [(x.exchange_ts, x.side, x.price, x.size, x.execute) for x in trades]
        same = len(got) == len(theirs_fills)
        if same:
            for a, b in zip(got, theirs_fills):
                if a[0] != b[0] or a[1] != b[1] or a[4] != b[4] or abs(a[2] - b[2]) > tol:
                    same = False
                    break
        print(f"  {label:28s} mine {len(got):5d} fills | repo {len(theirs_fills):5d} fills "
              f"| identical: {same}", flush=True)
        ok = ok and same
    return ok


# ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true", help="cross-check the drivers on a prefix")
    ap.add_argument("--max-events", type=int, default=None, help="stop after N events")
    ap.add_argument("--out", default=str(OUT / "inventory_real.json"))
    args = ap.parse_args()

    OUT.mkdir(exist_ok=True)
    t0 = time.time()
    day = load_day(levels=1)
    n_events = len(day["book_ts"]) + len(day["tr_ts"])
    print(f"loaded: {len(day['book_ts'])} book snapshots + {len(day['tr_ts'])} trades "
          f"= {n_events} events in {time.time() - t0:.1f}s", flush=True)

    if args.validate:
        ok = validate(day, max_books=400)
        print("VALIDATION", "PASSED" if ok else "FAILED", flush=True)
        if not ok:
            return 1

    span_s = float((max(day["book_rc"].max(), day["tr_rc"].max()) - min(day["book_rc"].min(), day["tr_rc"].min())) / 1e9)

    mid_ts, mid = mid_series(day)
    runs = {}
    for name, factory in [
        ("touch_actual", lambda env: drive_touch(env, believed_limits=False)),
        ("touch_believed", lambda env: drive_touch(env, believed_limits=True)),
        ("stoikov_believed", lambda env: drive_stoikov(env)),
    ]:
        holder = {}
        t1 = time.time()
        env = StreamEnv(
            event_stream(day, max_events=args.max_events, holder=holder),
            EXECUTION_DELAY, MARKET_EVENT_DELAY,
        )
        book = factory(env)
        test_start = holder.get("test_start_receive_ts")
        runs[name] = summarise(book, name, book.last_receive_ts, test_start)
        runs[name].update(mark_out(book, mid_ts, mid, 1.0))
        runs[name].update(mark_out(book, mid_ts, mid, 10.0))
        print(f"  {name:18s} {runs[name].get('fills', 0):7d} fills "
              f"({runs[name].get('fills_trade_print', 0)} TRADE / "
              f"{runs[name].get('fills_book_cross', 0)} BOOK) in {time.time() - t1:.0f}s",
              flush=True)

    paths = {f"{name}__{k}": v for name, r in runs.items()
             for k, v in (r.pop("_paths", None) or {}).items()}
    if paths:
        np.savez_compressed(OUT / "inventory_paths.npz", **paths)

    payload = {
        "day": "2022-10-01",
        "events": {"book": int(len(day["book_ts"])), "trades": int(len(day["tr_ts"]))},
        "covered_seconds": span_s,
        "config": {"min_position": MIN_POS, "max_position": MAX_POS, "delay": DELAY,
                   "trade_size": SIZE, "execution_delay": EXECUTION_DELAY,
                   "market_event_delay": MARKET_EVENT_DELAY,
                   "stoikov": {"gamma": GAMMA, "k": K}},
        "runs": runs,
    }
    Path(args.out).write_text(json.dumps(payload, indent=2))
    show(runs)
    print(f"\nwrote {args.out}  ({time.time() - t0:.0f}s total)")
    return 0


def show(runs: dict):
    print("\n" + "=" * 118)
    print(f"{'policy':18s} {'fills':>7s} {'TRADE':>6s} {'BOOK':>6s} {'BOOK%':>6s} "
          f"{'inv act':>9s} {'inv bel':>9s} {'max gap':>8s} {'out(act)':>9s} "
          f"{'out(bel)':>9s} {'out&bel in':>10s} {'bin diff':>9s}")
    print("=" * 118)
    for r in runs.values():
        if not r.get("fills"):
            print(f"{r['name']:18s} no fills")
            continue
        print(f"{r['name']:18s} {r['fills']:7d} {r['fills_trade_print']:6d} "
              f"{r['fills_book_cross']:6d} {r['book_cross_share']:6.1%} "
              f"{r['inventory_final_actual']:9.4f} {r['inventory_final_believed']:9.4f} "
              f"{r['inventory_gap_max_abs']:8.4f} "
              f"{r['share_time_actually_outside_band']:9.1%} "
              f"{r['share_time_believed_outside_band']:9.1%} "
              f"{r['share_time_outside_but_believing_inside']:10.1%} "
              f"{r['share_time_bin_mismatch']:9.1%}")
    print("=" * 118)
    print("  band = %+g .. %+g BTC;  out&bel in = outside the band while the believed"
          " position says it is inside" % (MIN_POS, MAX_POS))
    print("  bin diff = share of the day where the 8-bin inventory feature the RL state"
          " carries differs between believed and actual")
    for r in runs.values():
        if r.get("fills"):
            print(f"  {r['name']:18s} actual {r['inventory_actual_min']:+.4f}.."
                  f"{r['inventory_actual_max']:+.4f}  believed "
                  f"{r['inventory_believed_min']:+.4f}..{r['inventory_believed_max']:+.4f}"
                  f"  | BOOK fills buy {r['fills_book_cross_buy']} / sell "
                  f"{r['fills_book_cross_sell']}  | {r['fills_per_hour']:.0f} fills/h")
    print("\n  mark-out per fill, USD (positive = mid moved in our favour after the fill)")
    print(f"  {'policy':18s} {'BOOK 1s':>10s} {'TRADE 1s':>10s} {'BOOK 10s':>10s} {'TRADE 10s':>11s}")
    for r in runs.values():
        if r.get("fills"):
            print(f"  {r['name']:18s} "
                  f"{r.get('markout_1s_book_per_fill', float('nan')):10.6f} "
                  f"{r.get('markout_1s_trade_per_fill', float('nan')):10.6f} "
                  f"{r.get('markout_10s_book_per_fill', float('nan')):10.6f} "
                  f"{r.get('markout_10s_trade_per_fill', float('nan')):11.6f}")


if __name__ == "__main__":
    raise SystemExit(main())
