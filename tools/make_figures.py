import pathlib
import numpy as np, collections
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import figure_style
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from repo import repo_dir

figure_style.apply(plt)

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = str(repo_dir())          # the analysed repo: a dependency, see tools/repo.py
IMGDIR = PROJECT_ROOT / "docs" / "img"
q = np.load(f"{REPO}/model/ensemble_Qlearning_table.npy")
vis = np.argwhere(np.abs(q).sum(axis=-1) != 0)
names = ["inventory ratio", "book imbalance", "volatility", "rsi"]

fig, axes = plt.subplots(1, 4, figsize=(14, 3.6), sharey=True)
for d, (ax, name) in enumerate(zip(axes, names)):
    counts = collections.Counter(vis[:, d].tolist())
    xs = list(range(10))
    ys = [counts.get(x, 0) for x in xs]
    colors = ["#63b3ed" if y else "#5a6472" for y in ys]
    ax.bar(xs, ys, color=colors)
    ax.set_title(f"{name}", fontsize=11)
    ax.set_xlabel("discretised bin")
    ax.set_xticks(xs)
    ax.set_xticklabels([str(x) for x in xs], fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    ax.text(0.98, 0.95, f"{len(counts)}/10 bins used", transform=ax.transAxes,
            ha="right", va="top", fontsize=9, color="#63b3ed")
axes[0].set_ylabel("visited states in that bin")
fig.suptitle("State-space coverage of model/ensemble_Qlearning_table.npy "
             "(71 of 10,000 states visited)", fontsize=12)
fig.tight_layout(rect=[0, 0, 1, 0.93])
fig.savefig(str(IMGDIR / "qtable-coverage.png"), dpi=110)
print("wrote qtable-coverage.png")

# Figure 2: reward-scale comparison (log scale)
fig, ax = plt.subplots(figsize=(9, 3.2))
labels = ["spread capture\n0.001 BTC x 1.31 USD", "inventory-risk term\n1e2 x |IR-0.5|^4 at IR=0",
          "out-of-bounds penalty\n1e3", "hold/cancel penalty\n10 x hold/delay"]
vals = [0.001*1.31, 100*0.5**4, 1000, 10]
bars = ax.barh(labels, vals, color=["#48bb78", "#ed8936", "#f56565", "#b794f4"])
ax.set_xscale("log")
ax.set_xlabel("reward magnitude (USD-equivalent, log scale)")
ax.set_title("Reward-scale imbalance in strategies/rl.py (as written)", fontsize=12)
for b, v in zip(bars, vals):
    ax.text(v*1.15, b.get_y()+b.get_height()/2, f"{v:g}", va="center", fontsize=9)
ax.grid(axis="x", alpha=0.3)
fig.tight_layout()
fig.savefig(str(IMGDIR / "reward-scale.png"), dpi=110)
print("wrote reward-scale.png")
