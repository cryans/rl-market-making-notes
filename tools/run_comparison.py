"""Run the analysed repo's four strategies on one synthetic feed and measure them.

What this produces that the author's own evaluation does not:

  * a **cumulative mark-to-market PnL curve** per strategy (cash + inventory x mid),
    instead of the mean per-fill spread capture the author prints as "Mean PnL";
  * **mark-out** at 1 s and 10 s after each fill — the standard adverse-selection
    measure, which a toy simulator can still report honestly;
  * the **inventory path** with its limits and a Dickey-Fuller statistic on it;
  * the gap between the inventory a strategy *believes* it holds and the inventory
    it actually holds (the `"BOOK"`-fill blind spot);
  * for the RL agents: how many of the Q-table's 10,000 states were actually used,
    the greedy action per visited state, and whether that greedy map changed during
    the *test* run (the author's test settings keep training at alpha=0.01).

Run:
    PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc \
      python3 tools/run_comparison.py

`PYTHONDONTWRITEBYTECODE=1` matters: the analysed repository is read-only and this
script imports its modules, which would otherwise drop `__pycache__` into it.
"""

from __future__ import annotations

import json
import sys
import collections
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))

from synthetic_feed import make_feed, REPO  # noqa: E402
from environment.env import Real_Data_Env, MarketEvent, OwnTrade  # noqa: E402
from strategies.baselines import BestPosStrategy, StoikovStrategy  # noqa: E402
from strategies.rl import QLearning, SARSA, RLStrategy  # noqa: E402

OUT = HERE / "out"

# The author's own constants (market_making.ipynb cells 9 and 12)
EXECUTION_DELAY = 1e-8
MARKET_EVENT_DELAY = 1e-6
MIN_POS, MAX_POS = -0.1, 0.1
DELAY = 5e-2
SIZE = 0.001
DEPTH = 5

N_BOOKS = 120_000
N_TICKS = 2_000_000      # run the feed to exhaustion
SEED = 20261215
VOL_SETTINGS = [(1.79e-5, "measured"), (3.58e-5, "stressed")]  # ~32 % and ~64 % annualised


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def mid_series(events):
    ts, mid = [], []
    for e in events:
        if e.orderbook is not None:
            ts.append(e.exchange_ts)
            mid.append((e.orderbook.bids[0][0] + e.orderbook.asks[0][0]) / 2.0)
    return np.asarray(ts), np.asarray(mid)


def walk(updates):
    """Replay the update stream: cash, inventory, mark-to-market equity, fills."""
    best_mid = float("nan")
    cash = 0.0
    inv = 0.0
    inv_believed = 0.0      # what the strategy itself counts: TRADE fills only
    ts_out, inv_out, pnl_out, mid_out, invb_out = [], [], [], [], []
    fills, fill_mid, fill_pnl = [], [], []

    for u in updates:
        if isinstance(u, MarketEvent):
            if u.orderbook is not None:
                best_mid = (u.orderbook.bids[0][0] + u.orderbook.asks[0][0]) / 2.0
        elif isinstance(u, OwnTrade):
            fill_mid.append(best_mid)
            fill_pnl.append(abs(best_mid - u.price) * u.size)
            signed = u.size if u.side == "buy" else -u.size
            cash -= signed * u.price
            inv += signed
            if u.execute == "TRADE":
                inv_believed += signed
            fills.append(u)
        if best_mid == best_mid:                      # not nan
            ts_out.append(u.exchange_ts)
            inv_out.append(inv)
            invb_out.append(inv_believed)
            pnl_out.append(cash + inv * best_mid)
            mid_out.append(best_mid)

    return (np.asarray(ts_out), np.asarray(inv_out), np.asarray(pnl_out),
            np.asarray(mid_out), fills, np.asarray(fill_mid), np.asarray(fill_pnl),
            np.asarray(invb_out))


def df_statistic(x):
    """Dickey-Fuller t-statistic: dq_t = a + b q_{t-1} + e_t, t-stat of b.

    statsmodels is not installed here, so this is the ADF regression with zero
    lags. 5 % critical value is about -2.86 for large samples.
    """
    x = np.asarray(x, dtype=float)
    dx, xl = np.diff(x), x[:-1]
    n = len(dx)
    if n < 10 or np.std(xl) == 0:
        return float("nan")
    X = np.column_stack([np.ones(n), xl])
    beta, *_ = np.linalg.lstsq(X, dx, rcond=None)
    resid = dx - X @ beta
    s2 = float(resid @ resid) / (n - 2)
    se = float(np.sqrt(s2 * np.linalg.inv(X.T @ X)[1, 1]))
    return float(beta[1] / se) if se > 0 else float("nan")


def mark_out(fills, mid_ts, mid, horizon_s):
    out = []
    for f in fills:
        i = int(np.searchsorted(mid_ts, f.exchange_ts + horizon_s))
        if i >= len(mid):
            continue
        m = float(mid[i])
        out.append((m - f.price) * f.size if f.side == "buy"
                   else (f.price - m) * f.size)
    if not out:
        return float("nan"), float("nan")
    return float(np.mean(out)), float(np.sum(out))


def quote_stats(actions_history, kind):
    """How far from the touch each strategy actually quotes."""
    if not actions_history:
        return {}
    if kind == "stoikov":
        # rows: (receive_ts, inventory, "(bid,ask)", best_ask, best_bid)
        dist = []
        for row in actions_history:
            try:
                bid_q, ask_q = (float(x) for x in row[2].strip("()").split(","))
            except Exception:
                continue
            mid = (row[3] + row[4]) / 2.0
            dist += [abs(bid_q - mid), abs(ask_q - mid)]
        return {"mean_quote_distance_usd": float(np.mean(dist)),
                "median_quote_distance_usd": float(np.median(dist)),
                "quotes": len(actions_history)}
    if kind == "rl":
        lv = np.array([[int(x) for x in row[2].strip("()").split(",")]
                       for row in actions_history])
        return {"mean_ask_level": float(lv[:, 0].mean()),
                "mean_bid_level": float(lv[:, 1].mean()),
                "share_level0_both": float(np.mean((lv[:, 0] == 0) & (lv[:, 1] == 0))),
                "quotes": len(actions_history)}
    # naive: (receive_ts, inventory, "(0,0)", best_ask, best_bid)
    dist = [abs(row[3] - (row[3] + row[4]) / 2.0) for row in actions_history]
    return {"mean_quote_distance_usd": float(np.mean(dist)),
            "quotes": len(actions_history)}


def summarise(name, result, belief, mid_ts, mid, extras=None):
    trades, _, actions_history, updates = result
    ts, inv, pnl, mids, fills, fmid, fpnl, inv_b = walk(updates)

    n = len(fills)
    n_trade = sum(1 for f in fills if f.execute == "TRADE")
    mo1, mo1_sum = mark_out(fills, mid_ts, mid, 1.0)
    mo10, mo10_sum = mark_out(fills, mid_ts, mid, 10.0)
    peak = np.maximum.accumulate(pnl) if len(pnl) else np.array([0.0])
    actual_inv = float(inv[-1]) if len(inv) else 0.0

    out = {
        "name": name,
        "ticks": int(len(updates)),
        "fills": n,
        "fills_trade_print": n_trade,
        "fills_book_cross": n - n_trade,
        "author_mean_pnl_per_fill": float(np.mean(fpnl)) if n else float("nan"),
        "spread_capture_total": float(np.sum(fpnl)) if n else 0.0,
        "mtm_pnl_final": float(pnl[-1]) if len(pnl) else 0.0,
        "mtm_pnl_std": float(np.std(pnl)) if len(pnl) else 0.0,
        "mtm_pnl_min": float(np.min(pnl)) if len(pnl) else 0.0,
        "mtm_pnl_max": float(np.max(pnl)) if len(pnl) else 0.0,
        "mtm_max_drawdown": float(np.min(pnl - peak)) if len(pnl) else 0.0,
        "markout_1s_per_fill": mo1,
        "markout_1s_total": mo1_sum,
        "markout_10s_per_fill": mo10,
        "markout_10s_total": mo10_sum,
        "inventory_final_actual": actual_inv,
        "inventory_final_believed": float(belief),
        "inventory_mismatch": float(actual_inv - belief),
        "inventory_mean": float(np.mean(inv)) if len(inv) else 0.0,
        "inventory_std": float(np.std(inv)) if len(inv) else 0.0,
        "inventory_min": float(np.min(inv)) if len(inv) else 0.0,
        "inventory_max": float(np.max(inv)) if len(inv) else 0.0,
        "inventory_df_t": df_statistic(inv),
        # the blind spot, as a risk number: time spent outside the position band
        # while the strategy believed it was inside
        "share_time_actually_outside_limits": float(np.mean(
            (inv > MAX_POS) | (inv < MIN_POS))) if len(inv) else 0.0,
        "share_time_believed_outside_limits": float(np.mean(
            (inv_b > MAX_POS) | (inv_b < MIN_POS))) if len(inv_b) else 0.0,
        "share_time_outside_but_believing_inside": float(np.mean(
            ((inv > MAX_POS) | (inv < MIN_POS))
            & ~((inv_b > MAX_POS) | (inv_b < MIN_POS)))) if len(inv) else 0.0,
        "max_abs_belief_gap": float(np.max(np.abs(inv - inv_b))) if len(inv) else 0.0,
        "quote_stats": quote_stats(actions_history, extras.get("kind") if extras else None),
        "_paths": {"ts": ts, "inv": inv, "pnl": pnl, "inv_believed": inv_b},
    }
    if extras:
        out.update(extras.get("extra", {}))
        out.pop("kind", None)
    return out


# ---------------------------------------------------------------------------
# RL instrumentation
# ---------------------------------------------------------------------------
def instrument_rl(model, strategy):
    """Record the greedy branch only; keep the stochastic branch separate."""
    rec = {"states": [], "greedy": [], "random": [], "zero_rows": 0, "calls": 0}
    orig = model.choose_action

    def choose(state, epsilon=0.1):
        greedy = int(np.argmax(model.q_table[state]))
        a = orig(state, epsilon=epsilon)
        rec["calls"] += 1
        rec["states"].append(tuple(int(x) for x in state))
        if not (model.q_table[state] != 0).any():
            rec["zero_rows"] += 1
        (rec["random"] if int(a) != greedy else rec["greedy"]).append(int(a))
        return a

    model.choose_action = choose
    return rec


def rl_extras(rec, table_before, table_after):
    states = set(rec["states"])
    greedy_map_before = {s: int(np.argmax(table_before[s])) for s in states}
    greedy_map_after = {s: int(np.argmax(table_after[s])) for s in states}
    changed = [s for s in states if greedy_map_before[s] != greedy_map_after[s]]
    return {
        "distinct_states_visited": len(states),
        "share_decisions_in_zero_rows": rec["zero_rows"] / max(1, rec["calls"]),
        "decisions": rec["calls"],
        "random_decisions": len(rec["random"]),
        "random_share": len(rec["random"]) / max(1, rec["calls"]),
        "greedy_actions_used": len(set(rec["greedy"])),
        "greedy_action_mix": sorted(
            ((str(a), c) for a, c in collections.Counter(rec["greedy"]).items()),
            key=lambda kv: -kv[1])[:8],
        "greedy_states_changed_during_test": len(changed),
        "table_max_change": float(np.abs(table_after - table_before).max()),
    }


# ---------------------------------------------------------------------------
def run_all(mid_vol: float, label: str):
    print(f"\n########## volatility {label} (mid_vol={mid_vol:g}) ##########", flush=True)
    feed = make_feed(n_books=N_BOOKS, seed=SEED, mid_vol=mid_vol)
    n_books = sum(1 for e in feed if e.orderbook is not None)
    n_trades = sum(1 for e in feed if e.trade is not None)
    mid_ts, mid = mid_series(feed)
    ann = mid_vol * np.sqrt(10 * 3600 * 24 * 365) * 100
    print(f"feed: {n_books} books, {n_trades} trades, mid {mid[0]:.0f} -> {mid[-1]:.0f}, "
          f"{(mid_ts[-1] - mid_ts[0]) / 3600:.2f} h, ~{ann:.0f}% annualised vol", flush=True)

    runs = {}

    def do(name, strategy, kind, mode=None):
        np.random.seed(7)
        env = Real_Data_Env(list(feed), EXECUTION_DELAY, MARKET_EVENT_DELAY)
        res = strategy.run(env, mode, N_TICKS) if mode else strategy.run(env, N_TICKS)
        belief = float(getattr(strategy, "inventory", 0.0))
        extras = {"kind": kind}
        runs[name] = summarise(name, res, belief, mid_ts, mid, extras)
        r = runs[name]
        print(f"  {name:34s} fills {r['fills']:6d} (TRADE {r['fills_trade_print']:5d}) "
              f"MTM {r['mtm_pnl_final']:8.2f}", flush=True)

    s = BestPosStrategy(delay=DELAY, min_position=MIN_POS, max_position=MAX_POS,
                        trade_size=SIZE, log=False)
    do("Naive (BestPos)", s, "naive")

    s = StoikovStrategy(delay=DELAY, min_position=MIN_POS, max_position=MAX_POS,
                        trade_size=SIZE, risk_aversion=5.0, k=5.0, log=False)
    do("Stoikov (gamma=5, k=5)", s, "stoikov")

    for key, label_, model_cls, alpha, path in [
        ("qlearning", "Q-learning (author's test settings)", QLearning, 0.01,
         "ensemble_Qlearning_table.npy"),
        ("qlearning_frozen", "Q-learning (table frozen, alpha=0)", QLearning, 0.0,
         "ensemble_Qlearning_table.npy"),
        ("sarsa_frozen", "SARSA (table frozen, alpha=0)", SARSA, 0.0,
         "ensemble_SARSA_table.npy"),
    ]:
        m = model_cls(alpha=alpha, alpha_decay=0.9999 if alpha else 1.0,
                      gamma=0.99, min_alpha=alpha)
        st = RLStrategy(model=m, min_position=MIN_POS, max_position=MAX_POS,
                        delay=DELAY, trade_size=SIZE, order_book_depth=DEPTH,
                        log=False)
        st.load_q_table(str(REPO / "model" / path))
        before = m.q_table.copy()
        rec = instrument_rl(m, st)
        do(label_, st, "rl", mode="test")
        runs[label_].update(rl_extras(rec, before, m.q_table.copy()))

    return runs, mid_ts, mid


def main() -> int:
    OUT.mkdir(exist_ok=True)
    all_runs = {}
    for v, label in VOL_SETTINGS:
        runs, mid_ts, mid = run_all(v, label)
        all_runs[label] = runs

    payload = {
        "feed": {"books": N_BOOKS, "seed": SEED,
                 "note": "SYNTHETIC feed at BTC/USDT scale - NOT the author's data"},
        "config": {"min_position": MIN_POS, "max_position": MAX_POS, "delay": DELAY,
                   "trade_size": SIZE, "order_book_depth": DEPTH,
                   "execution_delay": EXECUTION_DELAY,
                   "market_event_delay": MARKET_EVENT_DELAY},
        "vol_settings": {l: v for v, l in VOL_SETTINGS},
        "runs": {lab: {k: {kk: vv for kk, vv in r.items() if kk != "_paths"}
                       for k, r in runs.items()}
                 for lab, runs in all_runs.items()},
    }
    (OUT / "comparison.json").write_text(json.dumps(payload, indent=2, default=str))
    np.savez_compressed(
        OUT / "paths.npz",
        **{f"{lab}__{k}__{nm}": v for lab, runs in all_runs.items()
           for k, r in runs.items() for nm, v in r["_paths"].items()},
    )

    show(all_runs)
    print("\nwrote", OUT / "comparison.json", "and paths.npz")
    return 0


def show(all_runs):
    for lab, runs in all_runs.items():
        print("\n" + "=" * 132)
        print(f"volatility setting: {lab}")
        print(f"{'strategy':34s} {'fills':>7s} {'TRADE':>6s} {'BOOK':>6s} {'per-fill':>9s} "
              f"{'MTM PnL':>9s} {'maxDD':>8s} {'spread':>8s} {'mo10s':>9s} "
              f"{'inv std':>8s} {'DF t':>7s} {'mismatch':>9s}")
        print("=" * 132)
        for r in runs.values():
            print(f"{r['name'][:34]:34s} {r['fills']:7d} {r['fills_trade_print']:6d} "
                  f"{r['fills_book_cross']:6d} {r['author_mean_pnl_per_fill']:9.6f} "
                  f"{r['mtm_pnl_final']:9.2f} {r['mtm_max_drawdown']:8.2f} "
                  f"{r['spread_capture_total']:8.2f} {r['markout_10s_per_fill']:9.5f} "
                  f"{r['inventory_std']:8.4f} {r['inventory_df_t']:7.2f} "
                  f"{r['inventory_mismatch']:9.5f}")
        print("=" * 132)
        print(f"  {'-- position-limit risk (band is %+g .. %+g BTC) --' % (MIN_POS, MAX_POS)}")
        for r in runs.values():
            print(f"  {r['name'][:34]:34s} actually outside {r['share_time_actually_outside_limits']:6.1%} "
                  f"| believed outside {r['share_time_believed_outside_limits']:6.1%} "
                  f"| OUTSIDE but BELIEVING INSIDE {r['share_time_outside_but_believing_inside']:6.1%} "
                  f"| worst gap {r['max_abs_belief_gap']:.4f} BTC")
        for r in runs.values():
            if "distinct_states_visited" in r:
                print(f"  {r['name'][:34]:34s} states {r['distinct_states_visited']:3d}/10000 "
                      f"| zero-row decisions {r['share_decisions_in_zero_rows']:.1%} "
                      f"| random {r['random_share']:.1%} "
                      f"| greedy actions {r['greedy_actions_used']:2d} "
                      f"| greedy map changed {r['greedy_states_changed_during_test']}"
                      f"/{r['distinct_states_visited']} "
                      f"| table moved {r['table_max_change']:.2f}")


if __name__ == "__main__":
    raise SystemExit(main())
