# Open questions

Questions this project cannot answer from the repository or from the sample data.
Each one is written so it can be sent as-is, with what has already been measured
under it, so an answer can be checked against the numbers.

- Questions about **intent, bugs and evaluation** are on
  [Questions for the author](questions-for-the-author.md).
- What must be true for any of this to hold is on
  [What this assumes](assumptions-and-open-issues.md).
- What is still open **as our own work** is at the end of this page.

## The book's price levels — for the data provider {#levels}

### Q1. Are `bid_k_price` / `ask_k_price` the k-th *occupied* price level, or the k-th rung of a fixed ladder? {#q1-levels}

Measured on the sample day:

- **every price in the file is on a whole cent** (100.0000 %), so the tick is
  0.01 USD;
- **the gaps between consecutive levels are not one tick.** Over the day the gap
  has a median of **5 cents**: 24 % are exactly one tick, 28 % are 2–5 cents,
  36 % are 6–20 cents, 12 % are 21–100 cents;
- level 0 → level 19 spans a median **1.7 USD** (19 consecutive ticks would be
  0.19 USD);
- **all 20 levels per side carry a positive size in 100 % of snapshots** (the
  smallest is 1e-5 BTC), so the ladder is full to the depth reported.

The natural reading is that a level is *a price that has resting orders*, so a gap
between two levels is a run of ticks with nothing on them. But the file does not
report the ticks it skipped, so **this cannot be confirmed from the data** — it
needs the vendor's schema or the exchange's book-publish semantics.

**Why it matters here:** the analysed repository's 25-action space indexes these
rungs directly (`asks_price[ask_level]`). If the rungs are occupied price levels
then "one level deeper" is not a fixed USD distance, and the agent's price grid is
whatever the book happens to show at that instant.

### Q2. What are the rare multi-dollar gaps? {#q2-gaps}

- the largest is **13.62 USD between ask level 0 and level 1 at 05:26:17 UTC**;
- the largest bid gap is **8.99 USD between level 1 and level 2 at 11:29:47 UTC**;
- **0.6 %** of snapshots have a ≥ 1 USD gap somewhere, 21 % have a gap > 0.5 USD.

Is that a genuinely empty book at that instant, or an artifact of a 10 Hz snapshot
catching a transient state — or of the capture? A snapshot is one instant every
100 ms and the raw stream is not available (22 updates per snapshot, median). The
answer would need the raw feed for those moments, or the vendor.

### Q3. Is the price ladder truncated at 20 levels? {#q3-truncation}

Every one of the 20 levels per side is populated in every snapshot, so the book has
**at least** 20 levels and we never see a 21st. So the 20 is a truncation, not the
book running out. Was the depth a vendor setting, and can deeper levels be
requested?

It matters in one direction especially: the Stoïkov baseline quotes **15–60 USD
from the mid**, far outside a ladder whose top 20 levels span ~1.7 USD.

## The model's price grid — for the author

### Q4. Should a quote be constrained to a price level that exists? {#q4-grid}

The two strategy families do not quote on the same grid at all:

| | price of a quote comes from |
| --- | --- |
| the RL agent | a **book rung** — `asks_price[ask_level]`, which is a price that has resting orders |
| the Stoïkov baseline | **`np.round(mid ± δ/2, 1)`** — a 0.1 USD grid, computed from the mid, which need not be a level the book has |

Was that intended? Quoting where the book shows no resting size is a different
thing from queueing behind it. (Related: [question 3 for the
author](questions-for-the-author.md) — why the level-relative action space was
chosen at all.)

## Our own open work — nobody else's to answer

- the RL agent's **full-day** believed-vs-actual position (the day-wide numbers so
  far are the BestPos/Stoïkov rules; the RL was traced on a prefix);
- **walk-forward** on 2022-10-02 / 10-03 — the sample holds both days;
- **fees** — a 1 bp maker fee is five times the whole spread;
- the **design question** — add the position to the state with finer bins, or just
  count every fill.
