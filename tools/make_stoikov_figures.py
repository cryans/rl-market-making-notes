"""Figures for the Avellaneda–Stoikov page.

Three diagrams of the model, drawn with the parameters the analysed repository
uses where it uses them, and with the measured market numbers where it does not:

  stoikov-quotes.png      what the two formulas mean geometrically, flat vs long
  stoikov-inventory.png   both quotes slide with inventory; the width does not move
  stoikov-gamma-k.png     what k means (fills thin out with distance) and how the
                          optimal spread depends on gamma, k and sigma

Measured inputs (from tools/data, the real sample day):
  mid                      19,325.8 USD
  per-tick relative vol    1.79e-5  -> absolute 0.346 USD per 0.1 s tick
  sigma (USD / sqrt(s))    1.09
  observed median spread   0.41 USD
  repo's sigma             std(last 500 mids) * sqrt(1/0.032) -> median 7.7 USD

Run:
    PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mplc \
      python3 tools/make_stoikov_figures.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import figure_style
figure_style.apply(plt)
from figure_style import AMBER, BLUE, GREEN, GREY, PURPLE, RED  # noqa: E402

IMG = Path(__file__).resolve().parent.parent / "docs" / "img"

MID = 19_325.8          # measured mean mid, 2022-10-01
SIGMA = 1.09            # measured, USD per sqrt(second)
SPREAD_OBS = 0.41       # measured median best bid/ask spread
GAMMA, K, DT = 5.0, 5.0, 0.1     # the repo's grid-search winner, and its delta_t
SIGMA_REPO = 7.7        # what the repo's sigma expression actually computes


def optimal_total_spread(gamma, k, sigma, horizon):
    """delta_a + delta_b of the Avellaneda-Stoikov solution."""
    return gamma * sigma**2 * horizon + (2.0 / gamma) * np.log(1.0 + gamma / k)


def reservation(q, gamma, sigma, horizon):
    """The shift of the reservation price away from the mid."""
    return -q * gamma * sigma**2 * horizon


# ---------------------------------------------------------------------------
# 1. The geometry: flat inventory and long inventory
# ---------------------------------------------------------------------------
def fig_quotes():
    """The geometry of one quote pair, in offset-from-mid coordinates (USD)."""
    d = optimal_total_spread(GAMMA, K, SIGMA, DT)
    fig, axes = plt.subplots(2, 1, figsize=(11, 5.4))

    for ax, q, title in (
        (axes[0], 0.0, "flat inventory (q = 0): the pair sits symmetrically on the mid"),
        (axes[1], 0.1, "long inventory (q = +0.1 BTC): the WHOLE pair slides down"),
    ):
        true_shift = reservation(q, GAMMA, SIGMA, DT)          # USD; 0.06 at q=0.1
        shift = true_shift * 10 if q else 0.0                   # ×10 so it is visible
        centre = shift
        bid, ask = centre - d / 2, centre + d / 2

        ax.axhline(0, color=GREY, lw=1)
        ax.axvline(0, color=GREY, lw=1, ls=":")
        ax.scatter([bid], [0], marker="<", s=110, color=GREEN, zorder=5)
        ax.scatter([ask], [0], marker=">", s=110, color=RED, zorder=5)
        ax.scatter([centre], [0], s=40, color=AMBER, zorder=4)

        ax.text(bid, -0.42, f"your BID\n{MID + bid:,.2f}", color=GREEN, ha="center", fontsize=9)
        ax.text(ask, -0.42, f"your ASK\n{MID + ask:,.2f}", color=RED, ha="center", fontsize=9)
        ax.text(0.02, 0.34, "mid = the market's price  (offset 0)", color=GREY, fontsize=9)

        ax.annotate("", xy=(centre, 0.16), xytext=(bid, 0.16),
                    arrowprops=dict(arrowstyle="|-|", color=BLUE, lw=1.2))
        ax.annotate("", xy=(ask, 0.16), xytext=(centre, 0.16),
                    arrowprops=dict(arrowstyle="|-|", color=BLUE, lw=1.2))
        ax.text(bid / 2, 0.22, f"δ/2 = {d/2:.2f} USD", color=BLUE, ha="center", fontsize=8)
        ax.text((centre + ask) / 2, 0.22, "δ/2", color=BLUE, ha="center", fontsize=8)

        if q:
            ax.annotate("", xy=(centre, -0.20), xytext=(0, -0.20),
                        arrowprops=dict(arrowstyle="->", color=AMBER, lw=1.6))
            ax.text(centre / 2 + 0.25, -0.28,
                    f"reservation price shifts by −q·γ·σ²·(T−t) = {true_shift:+.2f} USD "
                    f"(drawn ×10)", color=AMBER, ha="center", fontsize=8.5)

        ax.set_xlim(-0.95, 0.95)
        ax.set_ylim(-0.55, 0.40)
        ax.set_yticks([])
        ax.set_title(title, fontsize=10, loc="left")
        ax.grid(axis="x", alpha=0.2)

    axes[1].set_xlabel("offset from the mid price (USD)")
    fig.suptitle(
        f"Avellaneda–Stoikov in one picture — γ = {GAMMA:g}, k = {K:g}, "
        f"δ = {d:.2f} USD, σ = {SIGMA} USD/√s, T−t = {DT:g} s "
        f"(measured on the real day)", fontsize=11)
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(IMG / "stoikov-quotes.png", dpi=110)
    plt.close(fig)
    print("wrote stoikov-quotes.png")


# ---------------------------------------------------------------------------
# 2. Inventory moves both quotes; the width stays put
# ---------------------------------------------------------------------------
def fig_inventory():
    q = np.linspace(-0.1, 0.1, 41)
    d = optimal_total_spread(GAMMA, K, SIGMA, DT)
    r = reservation(q, GAMMA, SIGMA, DT)

    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.plot(q, r + d / 2, lw=2, color=RED, label="your ASK")
    ax.plot(q, r, lw=1.2, ls=":", color=GREY, label="reservation price  r = mid − q·γ·σ²·(T−t)")
    ax.plot(q, r - d / 2, lw=2, color=GREEN, label="your BID")
    ax.axhline(0, color=GREY, lw=1)
    ax.text(0.1, 0.03, "mid", color=GREY, fontsize=9, ha="right")

    ax.annotate("", xy=(0.098, r[-1] + d / 2), xytext=(0.098, r[-1] - d / 2),
                arrowprops=dict(arrowstyle="<->", color=AMBER, lw=1.4))
    ax.text(0.094, 0.0, f"width is\nconstant: δ = {d:.2f} USD", color=AMBER,
            ha="right", va="center", fontsize=9)

    ax.set_xlabel("inventory q (BTC) — how much BTC you are holding")
    ax.set_ylabel("price, offset from the mid (USD)")
    ax.set_title("The whole idea: inventory slides BOTH quotes — it does not widen them\n"
                 f"slope = −γ·σ²·(T−t) = {-reservation(1.0, GAMMA, SIGMA, DT):.2f} USD per BTC"
                 f"  →  ±0.1 BTC moves the quotes by ±{abs(reservation(0.1, GAMMA, SIGMA, DT)):.2f} USD",
                 fontsize=10)
    ax.legend(fontsize=8, loc="upper right")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(IMG / "stoikov-inventory.png", dpi=110)
    plt.close(fig)
    print("wrote stoikov-inventory.png")


# ---------------------------------------------------------------------------
# 3. What k means, and what gamma does to the width
# ---------------------------------------------------------------------------
def fig_gamma_k():
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.6))

    ax = axes[0]
    dist = np.linspace(0, 1.0, 200)          # distance from mid, USD
    for k, col in ((5, GREEN), (20, BLUE), (100, PURPLE)):
        ax.plot(dist, np.exp(-k * dist), lw=1.8, color=col,
                label=f"k = {k}  (fill rate ×{np.exp(-k*0.2):.2f} at 0.20 USD away)")
    ax.axvline(SPREAD_OBS / 2, color=AMBER, ls="--", lw=1.2,
               label=f"half the real spread = {SPREAD_OBS/2:.2f} USD")
    ax.set_xlabel("distance of your quote from the mid (USD)")
    ax.set_ylabel("fill intensity, relative to a quote at the mid")
    ax.set_title("What k is: how fast fills thin out as you quote further away", fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)

    ax = axes[1]
    gammas = np.logspace(-1, 2.5, 120)
    for k, col in ((5, GREEN), (20, BLUE), (100, PURPLE)):
        d = optimal_total_spread(gammas, k, SIGMA, DT)
        ax.plot(gammas, d, lw=1.8, color=col, label=f"k = {k}")
    ax.axhline(SPREAD_OBS, color=AMBER, ls="--", lw=1.4,
               label=f"the market's spread today: {SPREAD_OBS:.2f} USD")
    ax.axvline(GAMMA, color=GREY, ls=":", lw=1)
    d_repo = optimal_total_spread(GAMMA, K, SIGMA, DT)
    d_bad = optimal_total_spread(GAMMA, K, SIGMA_REPO, DT)
    ax.scatter([GAMMA], [d_repo], s=60, color=GREEN, zorder=5)
    ax.annotate(f"the repo's choice γ = {GAMMA:g}, k = {K:g}\nwith the right σ: {d_repo:.2f} USD",
                xy=(GAMMA, d_repo), xytext=(0.35, 0.55), fontsize=8, color=GREEN,
                arrowprops=dict(arrowstyle="->", color=GREEN, lw=1))
    ax.scatter([GAMMA], [d_bad], s=60, color=RED, zorder=5)
    ax.annotate(f"…and with the repo's σ ({SIGMA_REPO} USD): {d_bad:.0f} USD\n→ that is the 15 USD it actually quotes",
                xy=(GAMMA, d_bad), xytext=(0.35, 30), fontsize=8, color=RED,
                arrowprops=dict(arrowstyle="->", color=RED, lw=1))
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("risk aversion γ")
    ax.set_ylabel("optimal total spread δ (USD)")
    ax.set_title("δ = γσ²(T−t) + (2/γ)·ln(1 + γ/k) — wide when you fear risk,\n"
                 "narrow when fills are plentiful", fontsize=10)
    ax.legend(fontsize=8, loc="lower left")
    ax.grid(alpha=0.25)

    fig.suptitle("The two parameters: k is a property of the market, γ is a property of you",
                 fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(IMG / "stoikov-gamma-k.png", dpi=110)
    plt.close(fig)
    print("wrote stoikov-gamma-k.png")


if __name__ == "__main__":
    fig_quotes()
    fig_inventory()
    fig_gamma_k()
