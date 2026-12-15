"""One decision on the real day, traced through the analysed repo's own code.

For the `docs/mechanics/one-decision.md` page. Everything here is the real day
(2022-10-01) and the repo's own `RLStrategy` with the shipped Q-table — no
hand-built numbers: the script runs the strategy over a prefix of the day with a
`TracedRL` subclass (a subclass, not a modification — the clone stays read-only),
and prints the decision, the ladder, the four state features, the Q-row, the
quotes it placed and what happened to them.

Run:
    PYTHONDONTWRITEBYTECODE=1 python3 \
        tools/make_walkthrough.py [--events 40000] [--pick N]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))

from synthetic_feed import REPO  # noqa: E402
from environment.env import MarketEvent, OwnTrade, Real_Data_Env  # noqa: E402
from strategies.rl import QLearning, RLStrategy  # noqa: E402
from utils.features import RSI, book_imbalance, inventory_ratio, volatility  # noqa: E402

import measure_inventory as mi  # noqa: E402  (the day loader + streaming env)

MIN_POS, MAX_POS = mi.MIN_POS, mi.MAX_POS
DELAY = mi.DELAY
SIZE = mi.SIZE
DEPTH = 5
QT_PATH = REPO / "model" / "ensemble_Qlearning_table.npy"

OUT = HERE / "out"


class TracedRL(RLStrategy):
    """The repo's RLStrategy, recording each decision it makes.

    A "decision" is taken in `update_model` (which calls `choose_action`) and
    acted on at the next `place_order`. Both moments are recorded: the state and
    the Q-row **as the agent saw them at choice time**, and the two quotes it
    then placed.
    """

    def __init__(self, *a, **kw):
        self.decisions = []
        self._last_choice = None
        super().__init__(*a, **kw)

    def update_model(self, timestamp, reward, prev_state, prev_action, current_state,
                     nb_updates, mode):
        idx = self.state_to_index(current_state)
        q_before = [float(x) for x in self.model.q_table[idx]]
        action = super().update_model(timestamp, reward, prev_state, prev_action,
                                      current_state, nb_updates, mode)
        greedy = int(np.argmax(q_before))
        self._last_choice = {
            "state_values": [float(x) for x in current_state],
            "state_index": [int(x) for x in idx],
            "q_row": q_before,
            "greedy_action_id": greedy,
            "action_id": int(action),
            "random": bool(int(action) != greedy),
            "trigger_reward": float(reward),
            "trigger_ts": float(timestamp),
        }
        return action

    def place_order(self, sim, action_id, receive_ts, asks_price, bids_price):
        placeholder = not np.isfinite(asks_price[0]) or not np.isfinite(bids_price[0])
        choice = self._last_choice or {}
        d = {
            "receive_ts": receive_ts,
            "placeholder": bool(placeholder),
            "inventory_believed": float(self.inventory),
            "action_id": int(action_id),
            "action": list(self.action_dict[action_id]),
            "quote_ask": float(asks_price[self.action_dict[action_id][0]]),
            "quote_bid": float(bids_price[self.action_dict[action_id][1]]),
            "ladder_asks": [float(p) for p in asks_price[:DEPTH]],
            "ladder_bids": [float(p) for p in bids_price[:DEPTH]],
            "mids_seen": len(sim.price_history),
        }
        d.update(choice or {})
        if choice:
            gid = choice["greedy_action_id"]
            d["greedy_action"] = list(self.action_dict[gid])
            d["greedy_price_ask"] = float(asks_price[self.action_dict[gid][0]])
            d["greedy_price_bid"] = float(bids_price[self.action_dict[gid][1]])
        self.decisions.append(d)
        super().place_order(sim, action_id, receive_ts, asks_price, bids_price)


def instrument(model):
    """Record whether the action came from the greedy branch or exploration."""
    orig = model.choose_action

    def choose_action(state, epsilon=0.1):
        greedy = int(np.argmax(model.q_table[state]))
        a = orig(state, epsilon=epsilon)
        guess = (list(state), int(a), bool(int(a) != greedy))
        model._last_choice = guess
        choose_action.last = guess
        return a

    model.choose_action = choose_action
    return choose_action


def run(events: int, seed: int = 7):
    day = mi.load_day(levels=DEPTH)
    feed = mi.materialise(day, events)

    np.random.seed(seed)
    model = QLearning(alpha=0.01, alpha_decay=0.9999, gamma=0.99, min_alpha=0.01)
    strategy = TracedRL(model=model, min_position=MIN_POS, max_position=MAX_POS,
                        delay=DELAY, trade_size=SIZE, order_book_depth=DEPTH, log=False)
    strategy.load_q_table(str(QT_PATH))
    chooser = instrument(model)

    env = mi.StreamEnv(iter(feed), mi.EXECUTION_DELAY, mi.MARKET_EVENT_DELAY)
    before = model.q_table.copy()
    trades, md, actions_history, updates = strategy.run(env, "test", 10 ** 9)

    return day, feed, strategy, trades, md, before


def actual_inventory_path(trades):
    """Cumulative signed fill size over the strategy's own fills."""
    t, inv = [], []
    running = 0.0
    for tr in trades:
        running += tr.size if tr.side == "buy" else -tr.size
        t.append(tr.exchange_ts)
        inv.append(running)
    return np.asarray(t), np.asarray(inv)


def last_book_before(feed, ts):
    """The book snapshot the strategy is looking at at time `ts` (its last book)."""
    best = None
    for e in feed:
        if e.orderbook is None:
            continue
        if e.orderbook.receive_ts <= ts:
            best = e.orderbook
        else:
            break
    return best


def report(strategy, trades, d, index, feed):
    """Everything the page needs about one decision."""
    ts = d["receive_ts"]
    # the fill(s) this decision produced, if any: fills whose placing_ts == ts
    mine = [tr for tr in trades if abs(tr.placing_ts - ts) < 1e-12]
    # actual inventory as of this decision = every fill of an *earlier* decision
    real_at = sum((tr.size if tr.side == "buy" else -tr.size)
                  for tr in trades if tr.placing_ts < ts)
    book = last_book_before(feed, ts)

    print("\n" + "=" * 78)
    print(f"DECISION #{index}   t = {ts:.3f}  ({_clock(ts)})")
    print("=" * 78)
    print("\nthe ladder the agent is looking at (top 5 levels, BTC):")
    print(f"  {'ask price':>12s} {'ask size':>10s}   |   {'bid price':>12s} {'bid size':>10s}")
    for k in range(DEPTH):
        a = book.asks[k] if book else (float('nan'), float('nan'))
        b = book.bids[k] if book else (float('nan'), float('nan'))
        print(f"  {a[0]:12.2f} {a[1]:10.4f}   |   {b[0]:12.2f} {b[1]:10.4f}")
    mid = (d["ladder_asks"][0] + d["ladder_bids"][0]) / 2
    print(f"  mid {mid:.2f}   spread {d['ladder_asks'][0] - d['ladder_bids'][0]:.2f}")

    sv, si = d["state_values"], d["state_index"]
    print("\nthe four state numbers the agent computes (and their bins):")
    for nm, val, idx, rng in [
        ("inventory ratio", sv[0], si[0], "8 bins + overflow"),
        ("book imbalance", sv[1], si[1], "10 bins over [-1, 1]"),
        ("volatility", sv[2], si[2], "10 bins over [0, 0.3]"),
        ("RSI", sv[3], si[3], "10 bins over [0, 100]"),
    ]:
        print(f"  {nm:16s} {val!r:>14}  -> bin {idx:>2}   ({rng})")
    print(f"  state index {tuple(si)}   (of 10,000 cells)")

    q = np.asarray(d["q_row"])
    print(f"\nthe Q-row the agent reads at that state (as it was at choice time): "
          f"max {q.max():.4f}, min {q.min():.4f}, "
          f"non-zero entries {int((q != 0).sum())} of {len(q)}")
    print(f"  greedy action {d['greedy_action_id']} {tuple(d['greedy_action'])}"
          f"  ->  quotes {d['greedy_price_ask']:.2f} / {d['greedy_price_bid']:.2f}")
    print(f"  action taken  {d['action_id']} {tuple(d['action'])}"
          f"  ->  quotes {d['quote_ask']:.2f} / {d['quote_bid']:.2f}"
          f"   ({'EXPLORATION' if d['random'] else 'greedy'})")
    print(f"  (this choice was triggered at {_clock(d['trigger_ts'])} by a reward of "
          f"{d['trigger_reward']:+.6f})")

    print(f"\nthe two orders it places (size {SIZE} BTC each):")
    print(f"  SELL {SIZE} at {d['quote_ask']:.2f}  (ask level {d['action'][0]})")
    print(f"  BUY  {SIZE} at {d['quote_bid']:.2f}  (bid level {d['action'][1]})")

    print(f"\ninventory at this moment: believed {d['inventory_believed']:+.4f} BTC, "
          f"real {real_at:+.4f} BTC  (gap {real_at - d['inventory_believed']:+.4f})")

    print(f"\nwhat happened to those two orders:")
    if not mine:
        print("  no fill before the 0.05 s hold time expired -> both cancelled")
        print("  reward: -10 * hold_time / delay = -10.00")
    else:
        for tr in mine:
            reward = reward_for(tr, d)
            print(f"  {tr.side.upper():4s} {tr.size} at {tr.price:.2f}  "
                  f"labelled {tr.execute!r}  (fill id {tr.trade_id}, order {tr.order_id})")
            print(f"    reward {reward:+.6f}")
            print(f"    counted into the believed inventory: "
                  f"{'YES' if tr.execute == 'TRADE' else 'NO'}")
    return {"ts": ts, "mid": mid, "fills": [
        {"side": tr.side, "price": tr.price, "size": tr.size,
         "execute": tr.execute, "reward": reward_for(tr, d)} for tr in mine]}


def reward_for(tr, d):
    """The reward the repo computes for this fill (strategies/rl.py:297-324)."""
    best_ask = d["ladder_asks"][0]
    best_bid = d["ladder_bids"][0]
    if tr.execute != "TRADE":
        return 0.0
    if tr.side == "buy":
        reward = tr.size * (best_ask - tr.price)
    else:
        reward = tr.size * (tr.price - best_bid)
    inv = d["inventory_believed"] + (tr.size if tr.side == "buy" else -tr.size)
    ratio = inventory_ratio(inv, MIN_POS, MAX_POS)
    reward -= 1e2 * abs(ratio - 0.5) ** 4
    if inv < MIN_POS or inv > MAX_POS:
        reward = -1e3
    return float(reward)


def d_after(dec, i, ts):
    return dec[i]["receive_ts"] >= ts


def _clock(ts):
    import datetime
    return datetime.datetime.utcfromtimestamp(ts).strftime("%H:%M:%S UTC")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", type=int, default=40_000)
    ap.add_argument("--pick", type=int, default=None, help="decision index to report")
    ap.add_argument("--after-seconds", type=float, default=60.0,
                    help="skip the first N seconds so the features are past their "
                         "300-mid warm-up")
    ap.add_argument("--json", default=str(OUT / "walkthrough.json"))
    args = ap.parse_args()

    day, feed, strategy, trades, md, before = run(args.events)
    dec = strategy.decisions
    n_book = sum(1 for e in feed if e.orderbook is not None)
    print(f"prefix: {len(feed)} events ({n_book} books) | decisions {len(dec)} | "
          f"fills {len(trades)}")
    n_trade = sum(1 for tr in trades if tr.execute == "TRADE")
    print(f"fills: {n_trade} TRADE, {len(trades) - n_trade} BOOK")

    # pick a decision: past the 300-mid warm-up, one whose order filled and whose
    # action was the greedy one (exploration is 1 % of decisions and muddies the
    # story); then the first one whose fill the strategy did NOT count
    t0 = feed[0].receive_ts
    warm = args.after_seconds
    chosen = args.pick
    filled = {}
    for i, d in enumerate(dec):
        if d["placeholder"]:                 # the author's ±inf placeholder ladder
            continue
        hits = [tr for tr in trades if abs(tr.placing_ts - d["receive_ts"]) < 1e-12]
        if hits:
            filled[i] = hits
            if chosen is None and d["receive_ts"] >= t0 + warm and not d.get("random", True):
                chosen = i
    print(f"decisions that produced a fill: {len(filled)}"
          f" (warm-up {warm:g}s, {sum(1 for d in dec if d['mids_seen'] >= 300)} decisions after 300 mids)")
    if chosen is None:
        print("no decision filled in this prefix; try --events larger")
        return 0

    idxs = [chosen]
    for label, pred in [("first unseen BOOK fill", lambda h: all(x.execute == "BOOK" for x in h)),
                        ("first counted TRADE fill", lambda h: any(x.execute == "TRADE" for x in h))]:
        hit = next((i for i, h in filled.items()
                    if i > chosen and d_after(dec, i, t0 + warm) and pred(h)), None)
        if hit is not None and hit not in idxs:
            idxs.append(hit)
            print(f"  {label}: decision #{hit}")

    # and the first decision where the believed and the real position have parted
    # by at least 0.01 BTC (ten fills)
    fills_ts = np.array([tr.placing_ts for tr in trades])
    signed = np.array([tr.size if tr.side == "buy" else -tr.size for tr in trades])
    order = np.argsort(fills_ts, kind="stable")
    cum = np.cumsum(signed[order])
    for i, d in enumerate(dec):
        if i <= chosen or d["placeholder"]:
            continue
        k = int(np.searchsorted(fills_ts[order], d["receive_ts"], side="left")) - 1
        real = float(cum[k]) if k >= 0 else 0.0
        if abs(real - d["inventory_believed"]) >= 0.01:
            if i not in idxs:
                idxs.append(i)
                print(f"  first visible gap (>= 0.01 BTC): decision #{i}")
            break

    out = {"prefix_events": len(feed), "decisions": len(dec), "fills": len(trades),
           "reported": []}
    for i in idxs:
        out["reported"].append({"index": i, **report(strategy, trades, dec[i], i, feed)})

    OUT.mkdir(exist_ok=True)
    Path(args.json).write_text(json.dumps(out, indent=2))
    print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
