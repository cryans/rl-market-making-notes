# How to run it

What the project needs, what it costs, and what was — and was not — executed
while producing these notes.

## Requirements

| | |
| --- | --- |
| Python | `3.11.5`, pinned exactly in `pyproject.toml` |
| Environment manager | Poetry (`poetry install`) |
| Data | The Crypto Lake **sample day** for 2022-10-01 — already on disk under `tools/data/`, or fetch it with `python3 tools/fetch_data.py`. See **[Getting the data](getting-the-data.md)** |
| Credentials | None: `utils/load_data.py:8` calls `lakeapi.use_sample_data(anonymous_access=True)`, which is a public S3 bucket |
| Packages | `lakeapi ^0.14`, `numpy 1.26.4`, `scipy`, `statsmodels`, `sortedcontainers`, `seaborn`, `matplotlib`, `plotly`, `cufflinks`, `torch ^2.3.1+cpu`, `torchvision`, `nbformat`, `ipykernel` |
| Data download | `python3 tools/fetch_data.py` — stdlib only, no key, ~315 MB |

`torch` is listed and `strategies/ml.py` imports it, but no executed code path
uses it — the RL here is a numpy table. It is ~2 GB of install for nothing.

## Running it

```bash
git clone https://github.com/CossonArthur/RL-Market-Making
cd RL-Market-Making
poetry install
jupyter lab analysis.ipynb         # feature study first
jupyter lab market_making.ipynb    # then training + evaluation
```

There is no CLI, no entry point and no script: both notebooks are the interface.
`market_making.ipynb` must be run top to bottom — later cells depend on
`market_event_train` / `market_event_test` and on the constants defined in
cell 9, and the training cells are what create the `.npy` files the test cells
load.

## Cost

Every figure below is quoted from the notebooks' saved outputs, on the author's
machine (CPU only — the dependency set is `+cpu` torch, and nothing here is
GPU-aware).

| Step | Cost | Source |
| --- | --- | --- |
| `load_data(max_depth=5)` | 36.9 s download + 19.5 s event merge (the download alone is ~315 MB — see [Getting the data](getting-the-data.md)) | `market_making.ipynb` cell 5 output |
| Split | 2,442,938 train / 610,735 test events (80/20, chronological) | cell 5 output |
| Q-learning training | 24 runs (4 ensemble rounds × 6 inventories) at 6 M ticks each; the visible runs took 346 s, 344 s, 368 s | cell 14 output |
| SARSA training | same shape; visible runs 324 s, 318 s, 317 s | cell 16 output |
| Stoikov grid search | 25 parameter pairs × 3 windows × 500 k ticks; ~20–33 s per simulation | cell 19 output |
| Naive test | 7.9 s for 350 k ticks | cell 22 output |
| Stoikov test | 18.3 s | cell 24 output |
| Q-learning test | 51.9 s | cell 26 output |
| SARSA test | 49.9 s | cell 28 output |

Training is the wall: 24 runs × ~330 s ≈ **2.2 hours per model**, ~4.5 hours for
the pair. The ensemble is also *serial*: nothing is parallelised, and
`ThreadPoolExecutor` in `load_data.py` only overlaps the book and trade
downloads.

Memory is the other wall. One `MarketEvent` with a 5-level book pickles to 388
bytes and one with a trade to 212 bytes; for 3.05 M events that is a ~1.2 GB
pickle and comfortably more as live `@dataclass` objects with lists inside. That
matches the two commented-out subsampling lines left in `load_data.py`
(`# books = books[::2]`, `# trades = trades[::4]`) and the analysis notebook's
own comment at cell 9: *"reduce the size of the dataset for memory issues"*.

## What was not run here, and why

The notebooks were **not** re-executed for these notes. The data itself is no
longer the obstacle — it is on disk
([Getting the data](getting-the-data.md#getting-the-data)) — but no interpreter
here has the dependency set installed (`numpy`, `pyarrow` and `matplotlib` are
available; `sortedcontainers`, `lakeapi`, `statsmodels`, `seaborn` are not), and
re-running the training would still cost the ~4.5 hours above.

Instead the parts that could be checked without the network were checked
directly:

- `environment/env.py` was imported and driven with hand-built `OrderBook` and
  `Trade` events, using a two-line `SortedDict` shim so the module would import.
  That is what confirms the fill rules and the `levels=True` volume bug — see
  [The simulator](../mechanics/simulator.md).
- `model/*.npy` were loaded with numpy and counted — see
  [Q-table forensics](../mechanics/qtable-forensics.md).
- `git show` on each commit was read to reconstruct how the reward and the state
  space got to their current shape.

Anything in these notes that comes from training or testing is therefore
**author-reported**: quoted from the notebook outputs the author committed, not
reproduced.
