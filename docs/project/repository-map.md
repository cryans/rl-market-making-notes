# Repository map

What is in the clone and how the pieces fit together.

## Layout

```text
RL-Market-Making/
├── README.md                  the pitch: state space, action space, reward, 4 result figures
├── pyproject.toml             Poetry, python 3.11.5, lakeapi + numpy + torch + plotting
├── poetry.lock                locked dependency set
├── analysis.ipynb             feature study on the raw order-book data (31 cells)
├── market_making.ipynb        training + evaluation of all four strategies (29 cells)
├── environment/
│   └── env.py                 the simulator: event queue, latencies, order book, fills
├── strategies/
│   ├── rl.py                  QLearning, SARSA, RLStrategy (the agent)
│   ├── baselines.py           BestPosStrategy (naive), StoikovStrategy
│   └── ml.py                  dead scaffold: a one-layer torch net, imported nowhere
├── utils/
│   ├── load_data.py           Crypto Lake -> OrderBook/Trade -> MarketEvent stream
│   ├── features.py            inventory_ratio, volatility, RSI, book_imbalance
│   └── evaluate.py            PnL reconstruction, ADF test, the 6-panel evaluation figure
├── model/
│   ├── ensemble_Qlearning_table.npy   trained Q-table, shape (10,10,10,10,25)
│   ├── ensemble_SARSA_table.npy       trained Q-table, shape (10,10,10,10,25)
│   └── Stoikov_params.txt             the winning (gamma, k) = (5.0, 5.0)
└── images/                    4 PNGs the README embeds (naive, stoikov, qlearning, sarsa)
```

1,826 lines of Python in 7 modules. The two notebooks are ~1.9 MB together,
almost all of it embedded plot images and streamed training logs.

## Dependency graph

```mermaid
graph TD
    subgraph notebooks
      A[analysis.ipynb]
      M[market_making.ipynb]
    end
    LD[utils/load_data.py]
    FE[utils/features.py]
    EV[utils/evaluate.py]
    ENV[environment/env.py]
    RL[strategies/rl.py]
    BL[strategies/baselines.py]
    ML[strategies/ml.py]

    A -->|lakeapi directly| LAKE[(Crypto Lake sample day)]
    M --> LD
    M --> EV
    M --> ENV
    M --> RL
    M --> BL
    LD --> LAKE
    LD --> ENV
    RL --> ENV
    RL --> FE
    RL --> EV
    BL --> ENV
    EV --> ENV
    ML -.->|nothing imports it| NOTHING( )
```

Every arrow points at `environment/env.py`, which is the only module that knows
what an order and a fill are. `strategies/ml.py` is orphaned: it builds a
`torch.nn.Linear(20, 5)` and prints it at import time, and no other module
mentions it.

## File by file

| File | Lines | What it does | What to look at |
| --- | --- | --- | --- |
| `environment/env.py` | 372 | The simulator. Six dataclasses (`Order`, `CancelOrder`, `Trade`, `OrderBook`, `OwnTrade`, `MarketEvent`) and `Real_Data_Env`, which merges three event queues by timestamp and decides when a resting order fills. | `tick()` (:229) is the whole machine; `execute_orders()` (:313) and `execute_last_order()` (:270) are the fill rules |
| `strategies/rl.py` | 543 | `QLearning` and `SARSA` (each ~35 lines, a table and one update rule), plus `RLStrategy`, the 470-line agent that owns the quoting loop, the reward function, the state binning and the ε schedule. | The reward block at :297–:323 is the heart of the project |
| `strategies/baselines.py` | 445 | `BestPosStrategy` — quote the touch, lean to one side at the inventory limits. `StoikovStrategy` — the Avellaneda–Stoikov reservation price and optimal spread. | The Stoikov maths with its parameters explained in a comment at :356–:385 |
| `strategies/ml.py` | 32 | Nothing. A leftover torch scaffold. | — |
| `utils/load_data.py` | 121 | Downloads the Crypto Lake `book` and `trades` tables for 2022-10-01, converts datetimes to float seconds, and zips them into a single time-ordered `MarketEvent` stream. | `compute_market_event()` (:82) — how books and trades are interleaved |
| `utils/features.py` | 76 | Four functions used both by the analysis notebook and by the agent's state: `inventory_ratio`, `volatility`, `RSI`, `book_imbalance`. | `volatility` needs `n+1` prices or returns 0; `RSI` returns 50 when it has too few |
| `utils/evaluate.py` | 237 | Rebuilds inventory/PnL from the update stream, runs an ADF test on inventory, and draws the 3×2 evaluation figure. | `get_pnl()` (:12) — what "PnL" actually means here |
| `analysis.ipynb` | 31 cells | Do the four features predict returns at horizons of 10–10,000 ticks? Out-of-sample R² and sign accuracy from a one-feature OLS. | The conclusion cells: R² is negative for every feature |
| `market_making.ipynb` | 29 cells | Loads the day, trains Q-learning and SARSA (4-round ensemble), grid-searches Stoikov's two parameters, evaluates all four on the held-out last 20 %. | Cell indices 5, 9, 12, 14, 16, 19, 22, 24, 26, 28 |

## Unit conventions — read this before the numbers

Three different time units appear, and nothing in the code enforces them:

- `load_data.py` converts timestamps with `datetime.timestamp()`, so all
  `exchange_ts` / `receive_ts` values are **float seconds** since the epoch.
- `Real_Data_Env`'s docstring calls latency "nanoseconds", and
  `RLStrategy.run`'s progress print divides by 3600 as if `receive_ts` were
  seconds. The notebook passes `EXECUTION_DELAY = 1e-8` and
  `MARKET_EVENT_DELAY = 1e-6`, which are 10 ns and 1 µs **in seconds** — so the
  parameter is honoured as seconds and the docstrings' "nanoseconds" is wrong.
- The analysis notebook measures the actual inter-update spacing as
  `tick_val = 0.10006 s`, i.e. ~10 book updates per second. The Stoikov
  strategy hard-codes `delta_t = 0.1` to match, and multiplies its per-update
  sigma by `sqrt(1/0.032)` to annualise-ish it — a constant that appears nowhere
  else in the repository.

Sizes are in BTC (`TRADE_SIZE = 0.001`, position limits ±0.1), prices in USDT.
On the measured sample day the mid averages **19,326 USD** (range 19,160–19,484)
and the spread has **median 0.41 USD** (mean 0.426, p99 1.36). The *single*
event the notebook prints happens to have a 1.31 USD spread — roughly the 99th
percentile, not a typical one. See
[Getting the data](the-dataset.md#the-day-at-a-glance).
