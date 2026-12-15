# The simulator

`environment/env.py` is the part of this repository that is genuinely careful
work. It is a discrete-event simulator that replays real captured market data
with realistic latency, and it is what makes the RL problem look like trading
rather than like a bandit.

## The event loop

Everything hangs off one method, `Real_Data_Env.tick()` (`:229`). Three queues
are merged by timestamp:

| Queue | Type | Meaning |
| --- | --- | --- |
| `market_event_queue` | `deque[MarketEvent]` | the captured feed — order-book snapshots and trade prints, interleaved by `utils/load_data.py` |
| `actions_queue` | `deque[Order \| CancelOrder]` | the agent's own requests, stamped with `exchange_ts = ts + execution_latency` |
| `strategy_updates_queue` | `SortedDict[float, list]` | what the strategy will be *told* at each receive timestamp: market data and its own fills |

`tick()` loops internally, popping whichever queue has the earliest timestamp,
and **only returns when a strategy update is due** — the earliest key in
`strategy_updates_queue`. So `tick()` is not "one market event": one call can
consume several book updates and trade prints, and the training loop's
`count=6000000` counts *strategy updates*, not market events.

The latency model is two numbers, passed in from the notebook
(`market_making.ipynb` cell 9):

| Parameter | Value | Meaning |
| --- | --- | --- |
| `EXECUTION_DELAY` | `1e-8` s (10 ns) | a placed order's `exchange_ts = placement + this` (`:364`) |
| `MARKET_EVENT_DELAY` | `1e-6` s (1 µs) | added to every *fill*'s `receive_ts` so the agent learns of it late (`:292`, `:341`) |

Market events themselves already carry two timestamps from the data —
`exchange_ts` (when Binance stamped it) and `receive_ts` (when Crypto Lake
received it — **median 4.65 ms** apart on the measured sample day, p99 7.3 ms).
The environment preserves
both, which is why `OwnTrade` carries three: `placing_ts`, `exchange_ts`,
`receive_ts`.

## The fill rules

Two methods decide everything, and they are **not** the same method — which is
itself the first thing to notice.

`execute_last_order()` (`:270`) runs immediately for the order the agent has just
placed:

```python
if self.last_order.side == "buy"  and self.last_order.price >= self.best_ask:
    executed_price, execute = self.best_ask, "BOOK"
elif self.last_order.side == "sell" and self.last_order.price <= self.best_bid:
    executed_price, execute = self.best_bid, "BOOK"
```

If it does not cross, the order is parked in `ready_to_execute_orders`.
`execute_orders()` (`:313`) then re-checks every parked order on every loop
iteration:

```python
if   order.side == "buy"  and order.price >= self.best_ask:            price=order.price, "BOOK"
elif order.side == "sell" and order.price <= self.best_bid:            price=order.price, "BOOK"
elif order.side == "buy"  and order.price >= self.trade_price["sell"]: price=order.price, "TRADE"
elif order.side == "sell" and order.price <= self.trade_price["buy"]:  price=order.price, "TRADE"
```

Four properties follow, and they are the model's real assumptions:

1. **There is no size and no queue position.** A 0.0001 BTC print fills a
   0.001 BTC order completely; there is no partial fill, no pro-rata, no
   "you are behind 40 BTC of queue at this level". Every fill is optimistic
   about what a passive quote would actually get.
2. **A passive order fills at its own limit price** (`order.price`), not at the
   book's price.
3. **A just-placed crossing order fills at the book's price** (`best_ask` /
   `best_bid`), not at its own. So the same crossing event fills at different
   prices depending on whether the order was placed in this loop iteration.
4. **`execute` is `"BOOK"` or `"TRADE"`**, and the rest of the codebase treats
   those two very differently. `RLStrategy` only updates inventory and reward
   when `execute == "TRADE"` (`strategies/rl.py:297`), and `utils/evaluate.py:42`
   only counts `"TRADE"` fills when it rebuilds PnL. Every `"BOOK"` fill — which
   is what *any* crossing order produces — is invisible to the strategy's
   accounting.

## What I verified by running it

The module imports with one three-line shim (a `SortedDict` that keeps keys
sorted) and was then driven with hand-built books: bids `100.0/99.5/99.0`,
asks `100.5/101.0/101.5`. Five results:

| Experiment | Result |
| --- | --- |
| `update_best_positions(..., levels=True)` on a 3-level book | returned `asks_volume = [100.5, 101.0, 101.5]` and `bids_volume = [100.0, 99.5, 99.0]` — the **prices**, while the real sizes were `[1.5, 2.5, 3.5]` and `[1.0, 2.0, 3.0]` |
| Buy 0.01 at 200.0 while the ask is 100.5 | filled at 100.5, `execute='BOOK'` — the book price, as designed |
| Resting bid at 100.0, then a market **sell** print at 100.0 | filled at 100.0, `execute='TRADE'` — the order's own price |
| Resting bid at 100.0, then the book gaps down so `best_ask = 100.0` | filled at 100.0, `execute='BOOK'` |
| Resting bid at 100.0, then only book updates with no crossing | **no fill ever**; the queue drains. There is no "the price traded through my level" rule for book-only data |
| `place_order(ts)` with `execution_latency=5` | `Order.exchange_ts = ts + 5` |

And one that matters more than it looks: in the third experiment the fill arrived
in the tick *after* the trade print, at `receive_ts = exchange_ts + 1e-6`,
confirming the market-event latency is applied per fill rather than per event.

## The volume bug, in context

`update_best_positions(..., levels=True)` (`:88–:96`) builds four lists and gets
two of them wrong:

```python
asks_price  = [level[0] for level in market_event.orderbook.asks]
bids_price  = [level[0] for level in market_event.orderbook.bids]
asks_volume = [level[0] for level in market_event.orderbook.asks]   # level[1] is the size
bids_volume = [level[0] for level in market_event.orderbook.bids]   # level[1] is the size
```

The consequence is not cosmetic: `book_imbalance()` (`utils/features.py:61`) sums
those lists, so the "book imbalance" state feature is computed from the **sum of
prices** on each side rather than the sum of sizes. For the 5-level book the
notebook itself prints (cell 6), the bid prices sum to 97,112.37 and the ask
prices to 97,119.71, giving an "imbalance" of −3.78e-5 — a number that can only
ever be a few basis points negative, because five bid prices are always just
under five ask prices. Discretised over `[-1, 1]` in ten bins, that is bin 4
every single time. And that is exactly what the saved Q-tables show: bin 4 of 10
for all 71 visited states
([Q-table forensics](qtable-forensics.md#feature-coverage)).

One of the README's four advertised state features is therefore a constant, and
the fix is two characters.

## Other things worth knowing before reading `tick()`

- **Trade events move the "best" prices adversarially.** `update_best_positions`
  on a `Trade` event does `best_ask = max(trade.price, best_ask)` for a buy print
  and `best_bid = min(best_bid, trade.price)` for a sell print (`:100–:105`):
  trade prints can only push the quote *against* the agent, never back. The
  values are reset by the next order-book snapshot, which is the only thing that
  sets them from the real book (`:187–:190`).
- **`price_history` only grows on book events** (`:190`), one entry per snapshot.
  The 300-tick volatility and RSI windows are therefore over ~30 seconds of wall
  time at the measured 0.1 s update rate.
- **Cancellation is immediate and free.** `cancel_order` (`:368`) puts a
  `CancelOrder` on the actions queue with the same latency stamp as a new order,
  and `update_action` (`:222`) simply drops the order from
  `ready_to_execute_orders`. In reality a cancel races the pending fill; here it
  either cancels or does not, and a fill that was already queued still arrives in
  `strategy_updates_queue` after the cancel — which is precisely the situation
  the agent's `ongoing_orders` bookkeeping has to survive.
- **Nothing bounds the open-order book.** `ready_to_execute_orders` is a plain
  dict keyed by order id; orders leave it only by filling or by the strategy
  cancelling them.
