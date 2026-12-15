"""Figures for the synthetic-feed comparison (tools/out -> docs/img).

Reads the outputs of run_comparison.py and writes three PNGs:

  1. cumulative mark-to-market PnL per strategy - the money curve the analysed
     repo never plots;
  2. inventory a strategy BELIEVES it holds vs the inventory it ACTUALLY holds,
     with the +/-0.1 BTC band - the `"BOOK"`-fill blind spot;
  3. the author's "Mean PnL" next to a mark-to-market PnL across strategies -
     what each metric can and cannot tell apart.

Run:
    MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc \
      python3 tools/make_comparison_figures.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import figure_style

figure_style.apply(plt)

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
IMG = HERE.parent / "docs" / "img"
LIMIT = 0.1

data = json.loads((OUT / "comparison.json").read_text())
paths = np.load(OUT / "paths.npz")

COLORS = {
    "Naive (BestPos)": "#8a93a3",
    "Q-learning (author's test settings)": "#f56565",
    "Q-learning (table frozen, alpha=0)": "#63b3ed",
    "SARSA (table frozen, alpha=0)": "#48bb78",
    "Stoikov (gamma=5, k=5)": "#b794f4",
}


def downsample(x, n=4000):
    if len(x) <= n:
        return np.arange(len(x))
    return np.linspace(0, len(x) - 1, n).astype(int)


# ---------------------------------------------------------------------------
# 1. cumulative mark-to-market PnL, low volatility
# ---------------------------------------------------------------------------
runs = data["runs"]["measured"]
fig, ax = plt.subplots(figsize=(11, 5))
for name, r in runs.items():
    key = f"measured__{name}__pnl"
    if key not in paths:
        continue
    pnl = paths[key]
    ts = paths[f"measured__{name}__ts"]
    hours = (ts - ts[0]) / 3600.0
    idx = downsample(pnl)
    style = "-" if r["fills"] else ":"
    ax.plot(hours[idx], pnl[idx], style, lw=1.6,
            color=COLORS.get(r["name"], None),
            label=f"{r['name']}  (final {r['mtm_pnl_final']:+.1f}, fills {r['fills']:,})")
ax.axhline(0, color="#8a93a3", lw=1)
ax.set_xlabel("hours into the 3.33 h synthetic window")
ax.set_ylabel("cumulative mark-to-market PnL (USD)")
ax.set_title("Cumulative mark-to-market PnL — synthetic BTC/USDT feed (measured calibration: 32 % annualised vol)\n"
             "cash + inventory x mid after every fill; the analysed repo never plots this")
ax.grid(alpha=0.3)
ax.legend(fontsize=8, loc="upper left")
fig.tight_layout()
fig.savefig(IMG / "synthetic-mtm-pnl.png", dpi=110)
plt.close(fig)
print("wrote synthetic-mtm-pnl.png")

# ---------------------------------------------------------------------------
# 2. believed vs actual inventory - the BOOK-fill blind spot
# ---------------------------------------------------------------------------
worst = max(
    data["runs"]["stressed"].values(),
    key=lambda r: r.get("share_time_outside_but_believing_inside", 0.0),
)
name = worst["name"]
act = paths[f"stressed__{name}__inv"]
bel = paths[f"stressed__{name}__inv_believed"]
ts = paths[f"stressed__{name}__ts"]
hours = (ts - ts[0]) / 3600.0
idx = downsample(act)

fig, ax = plt.subplots(figsize=(11, 5))
ax.plot(hours[idx], bel[idx], lw=1.4, color="#48bb78",
        label=f"inventory the strategy believes it holds  "
              f"(outside band {worst['share_time_believed_outside_limits']:.1%} of the time)")
ax.plot(hours[idx], act[idx], lw=1.2, color="#f56565", alpha=0.85,
        label=f"inventory it ACTUALLY holds  "
              f"(outside band {worst['share_time_actually_outside_limits']:.1%} of the time)")
for y in (LIMIT, -LIMIT):
    ax.axhline(y, color="#63b3ed", ls="--", lw=1.2,
               label="position limit +/-0.1 BTC" if y == LIMIT else None)
ax.set_xlabel("hours into the 3.33 h synthetic window")
ax.set_ylabel("inventory (BTC)")
ax.set_title(
    f"{name} — the \"BOOK\"-fill blind spot (stressed 64 % annualised vol)\n"
    f"outside the limit but believing it is inside: "
    f"{worst['share_time_outside_but_believing_inside']:.1%} of the time; "
    f"worst gap {worst['max_abs_belief_gap']:.3f} BTC")
ax.grid(alpha=0.3)
ax.legend(fontsize=8, loc="lower left")
fig.tight_layout()
fig.savefig(IMG / "synthetic-inventory-blindspot.png", dpi=110)
plt.close(fig)
print("wrote synthetic-inventory-blindspot.png")

# ---------------------------------------------------------------------------
# 3. what each metric can tell apart
# ---------------------------------------------------------------------------
fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))
names = [r["name"] for r in data["runs"]["measured"].values() if r["fills"]]
short = [n.replace(" (author's test settings)", "\n(author's test)")
          .replace(" (table frozen, alpha=0)", "\n(frozen)")
          .replace(" (BestPos)", "") for n in names]
x = np.arange(len(names))

ax = axes[0]
vals = [data["runs"]["measured"][n]["author_mean_pnl_per_fill"] for n in names]
ax.bar(x, vals, color=[COLORS.get(n, "#7a8494") for n in names])
ax.set_ylim(0, max(vals) * 2.2)
ax.set_title('the author\'s "Mean PnL" (per fill)\n— identical to 3 decimal places', fontsize=10)
ax.set_ylabel("USD per fill")
for i, v in enumerate(vals):
    ax.text(i, v * 1.05, f"{v:.6f}", ha="center", fontsize=7)
ax.set_xticks(x); ax.set_xticklabels(short, fontsize=7)
ax.grid(axis="y", alpha=0.3)

for ax, lab in zip(axes[1:], ("measured", "stressed")):
    rr = data["runs"][lab]
    nn = [n for n in names]
    vv = [rr[n]["mtm_pnl_final"] for n in nn]
    ax.bar(x, vv, color=[COLORS.get(n, "#7a8494") for n in nn])
    ax.axhline(0, color="#8a93a3", lw=1)
    ax.set_title(f"mark-to-market PnL, final\n({lab} volatility)", fontsize=10)
    ax.set_ylabel("USD")
    ax.set_xticks(x); ax.set_xticklabels(short, fontsize=7)
    ax.grid(axis="y", alpha=0.3)

fig.suptitle("Two metrics, same three synthetic runs: the per-fill number cannot tell the "
             "strategies apart, the money number can — and it changes sign with volatility",
             fontsize=11)
fig.tight_layout(rect=[0, 0, 1, 0.9])
fig.savefig(IMG / "synthetic-metrics.png", dpi=110)
plt.close(fig)
print("wrote synthetic-metrics.png")
