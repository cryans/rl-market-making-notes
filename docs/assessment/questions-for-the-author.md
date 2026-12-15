# Questions for the author

What I would want to ask after this read, ordered by how much the answer would
change my understanding. These are written as conversation openers, not
accusations — several of the findings are the kind of thing that is invisible
until someone else looks.

## About the intent

1. **What was the target outcome of the reward?** The inventory term
   `1e2 · |IR − 0.5|⁴` and the breaching penalty `−1e3` are 4–6 orders of
   magnitude larger than a fill's spread capture. Was the intent "learn to stay
   in bounds first, optimise spread second" (a deliberate curriculum), or was the
   scale meant to be roughly balanced and drifted during the eight reward edits?
2. **Why tabular RL rather than the natural alternative?** With four features
   binned ten ways each and a 25-action space, a linear or small-MLP policy
   (or a contextual bandit, since each quote pair is placed and resolved within
   50 ms) would generalise across states. Was a table chosen because it is
   inspectable, or because it was the fastest thing to get working?
3. **Was the level-relative action space the design decision you are proudest
   of?** It is the neatest idea in the project — quoting by depth keeps the
   action space at 25 and moves with the market. I would want to hear how you
   arrived at it.
4. **What did you learn from `analysis.ipynb`?** Every feature came out with a
   negative out-of-sample R² against future returns, and RSI had a 0.50
   correlation with the 10-tick return while still predicting it worse than the
   mean. Was the conclusion "these features do not predict returns, so use them
   as state descriptors in RL instead" — and if so, does that follow?

## About the bugs

5. **Did you know book imbalance was computed from prices?** `env.py:93–94` uses
   `level[0]` twice. It is a two-character fix, and the trained tables show the
   feature is a constant. Did any of the early reward-tuning runs behave
   differently after the `correct features` commit (`dc24134`)?
6. **Was `INITIAL_INVENTORIES` supposed to vary the starting position?** The
   loop sets `strategy.initial_position = x` but `self.inventory` is only reset
   inside `reset()`. If the six runs were meant to be independent episodes, the
   ensemble numbers change meaning (and training time).
7. **Did a training run ever crash on `order_type`?** `rl.py:293–297` reads
   `order_type` without guaranteeing it is bound. A crash would have looked like
   an `UnboundLocalError` in the middle of a multi-hour run — I would ask whether
   that ever happened, because it would date the bug.
8. **How did you choose `ORDER_BOOK_DEPTH = 5`?** It fixes the 25-action space and
   the `.npy` shape. Was 5 a speed decision, or did you compare against depth 3
   and 8?

## About the evaluation

9. **What is "Mean PnL" meant to be?** It is the mean per-fill spread capture. If
   that is deliberate, how would you compare a strategy that fills 360 times with
   one that fills 29,639? The ranking inverts between per-fill and cumulative.
10. **Why does the evaluation only count `execute == "TRADE"`?** Both the agent
    and `get_pnl` skip `"BOOK"` fills, so crossing orders change nothing in the
    accounting. Was that a deliberate simplification (passive-only analysis) or an
    oversight?
11. **Does the non-stationary inventory bother you?** ADF p-values of 0.32–0.82 on
    all four strategies mean none of them mean-revert inventory — the property the
    reward was designed to produce. Is that the finding you would lead with in a
    write-up, or did you read the ADF output differently?
12. **How do you think the missing size and queue position affects the results?**
    A 0.0001 BTC print fills a 0.001 BTC order in full. Everything else in the
    simulator is careful, so I would want to know whether you considered adding a
    queue model and where the difficulty was.

## About what to do next

13. **What would you fix first?** My order: the imbalance feature, the volatility
    bin range, a cumulative mark-to-market PnL with mark-out, then multiple seeds.
    I would be curious whether you would start somewhere else — probably on the
    fill model or on the state representation.
14. **What would you keep?** The event loop and the latency model are better than
    the RL layer; if this became a serious project, I would expect the simulator
    to survive and the tabular agent to be replaced.

## If I were asked to defend the project

Three sentences I would actually be comfortable saying about it:

- *The simulator is a real discrete-event replay of captured L2 data with
  separate exchange and receive timestamps, per-order latency and an
  event-driven strategy interface — that is the substance of the repository.*
- *The RL formulation is sensible on paper (level-relative discrete quoting,
  inventory-aware reward, tabular Q-learning and SARSA compared against two
  classical baselines), and the state-space recipe does not work as
  implemented — two of four features are constant in the trained tables.*
- *The evaluation reports per-fill spread capture as "PnL", which is why the
  least active strategy appears to win; a cumulative mark-to-market PnL would
  change the ranking.*
