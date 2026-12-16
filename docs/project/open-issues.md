# Open issues

Questions this study has not settled. Each one is a choice the pages made that could
have been made differently, and what would settle it. Nothing here is a mistake: every
number published is right for the definition the pages state.

## The spread and the mid have more than one definition

Every measure in these notes reads the two numbers off the top of the book, one
snapshot at a time:

```text
spread = ask_0_price - bid_0_price
mid    = (bid_0_price + ask_0_price) / 2
```

That is the **quoted** spread and the **unweighted** mid: prices only, sizes ignored.
The sizes are in the same row, and other definitions use them.

One alternative, worked on the one row the notes quote:

```text
mid_w = (bid_0 × ask_0_size + ask_0 × bid_0_size) / (bid_0_size + ask_0_size)
      = (19,309.48 × 0.02000 + 19,309.89 × 0.00523) / (0.00523 + 0.02000)
      = 19,309.565
```

Row 431,763 — the row [the spread and the mid](checks/spread.md) works through — has
0.00523 BTC bid against 0.02000 BTC offered: four times as much on the ask. Weighting
each side by the *other* side's size puts the reference **0.12 USD below** the plain
mid, which is **29 % of the 0.41 USD spread** the two numbers were read from.

Other definitions this study has not run either:

- **Depth-weighted mid** — the size-weighted average over all 20 levels of a side, or
  the price at which the two sides' visible depth balances. It needs only the ladder
  the file already carries.
- **Effective spread** — 2 × |trade price − mid|, what a print paid rather than what the
  book showed. It needs the tape and an asof join; [the depth curve](checks/depth.md)
  works one row out by hand and gets 0.6428 USD against a quoted 0.48.

**Why it might matter.** These pages compare the mid's movement against the spread: the
mid moves further than the whole spread in 79.2 % of ten-second windows ([how far the
mid moves](checks/mid-moves.md)). A definition that moves the reference by 29 % of the
spread is moving the thing being compared.

**What would settle it.** Compute each definition over all 863,465 snapshots, and report
the spread distribution and the mid-move table under each. One pass per definition; no
new data.
