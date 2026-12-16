# About Binance — the venue behind the data

Every row in [the book](dataset-book.md) and [the trades](dataset-trades.md) is a
Binance row: BTC/USDT, spot, on the order book of Binance Holdings Ltd., 2022-10-01.
That makes the operator part of the provenance, and Binance is not a neutral pipe. It
is the largest crypto exchange by volume, it has no official headquarters, and in
2023 it pleaded guilty to US criminal charges.

What follows is the receipts, in the order they were published. **None of it is a
finding made by this study.** Each claim is attributed to the document that makes it,
and *allegation* is kept apart from *admission*: a regulator's complaint says what it
accused someone of, not what was proved.

## The company

- **Binance Holdings Ltd.**, branded Binance — founded in **2017** by **Changpeng
  Zhao** ("CZ"); the largest cryptocurrency exchange by daily trading volume. Based in
  China, then Japan, then Malta; now no official company headquarters
  ([Wikipedia](https://en.wikipedia.org/wiki/Binance), retrieved 2026-12-16).
- The US Department of Justice describes it as "the entity that operates the world's
  largest cryptocurrency exchange, Binance.com".
- **This data is Binance.com's, not Binance.US's.** After the November 2023
  settlement, FinCEN's order requires Binance's "complete exit from the United
  States"; Binance.US (BAM Trading) is a separate platform with a separate book and a
  separate rulebook.

## The timeline

| Date | What | Kind | Source |
| --- | --- | --- | --- |
| 2023-03-27 | CFTC files a civil action in the Northern District of Illinois against Zhao and three Binance entities; the complaint also charges the former chief compliance officer with aiding and abetting | **allegation** | [CFTC 8680-23](https://www.cftc.gov/PressRoom/PressReleases/8680-23) |
| 2023-06-05 | SEC files 13 charges: operating unregistered exchanges, broker-dealers and clearing agencies; misrepresenting trading controls on Binance.US; the unregistered offer and sale of securities — and alleging commingled customer assets and wash trading by an affiliate | **allegation** | [SEC 2023-101](https://www.sec.gov/newsroom/press-releases/2023-101) |
| 2023-11-21 | Binance pleads guilty (Bank Secrecy Act, failure to register as a money transmitting business, IEEPA) and agrees to pay over $4 bn; Zhao pleads guilty to failing to maintain an effective AML program and **resigns as CEO** | **admission** | [DOJ](https://www.justice.gov/opa/pr/binance-and-ceo-plead-guilty-federal-charges-4b-resolution) |
| 2023-11-21 | FinCEN: a **$3.4 bn** penalty and a five-year monitorship. OFAC: **$968 m** | **settlement** | [Treasury, jy1925](https://home.treasury.gov/news/press-releases/jy1925) |
| 2024-04-30 | Zhao sentenced to four months in prison; released in September 2024 | — | [BBC News, via The Star](https://www.the-star.co.ke/news/world/2025-10-24-trump-pardons-binance-founder-changpeng-zhao) |
| 2025-10-24 | President Trump pardons Zhao | — | [BBC News, via The Star](https://www.the-star.co.ke/news/world/2025-10-24-trump-pardons-binance-founder-changpeng-zhao) |

The same chronology as a chart, with the day these notes cover on it: it comes first,
and everything Binance has admitted or been accused of comes **after** it.

```mermaid
%%{init: {"theme":"base","themeVariables":{"background":"transparent","primaryColor":"transparent","primaryTextColor":"#7f7f7f","primaryBorderColor":"#8a93a3","lineColor":"#8a93a3","textColor":"#7f7f7f","titleColor":"#7f7f7f","secondaryColor":"transparent","tertiaryColor":"transparent","cScale0":"transparent","cScaleLabel0":"#7f7f7f","cScalePeer0":"#8a93a3","cScale1":"transparent","cScaleLabel1":"#7f7f7f","cScalePeer1":"#8a93a3"}}}%%
timeline
    title The day in these notes, and the US cases after it
    section The data
        2022-10-01 : Binance.com BTC/USDT spot : 2,190,208 prints
    section US regulators and courts
        2023-03-27 : CFTC civil action : Zhao and three Binance entities
        2023-06-05 : SEC files 13 charges : commingling and Sigma Chain alleged
        2023-11-21 : Guilty pleas, Zhao resigns : FinCEN $3.4 bn, OFAC $968 m
        2024-04-30 : Zhao sentenced : four months
        2025-10-24 : Zhao pardoned
```

What was admitted, in the DOJ's words: Binance "pleaded guilty today and has agreed
to pay over $4 billion"; Zhao "also pleaded guilty to failing to maintain an effective
anti-money laundering (AML) program … and has resigned as CEO of Binance". The release
describes a venue that for years let users open accounts and trade "without submitting
any identifying information beyond an email address".

## The allegation that touches market making

The most relevant item to a study of market making is the SEC's allegation about
**Sigma Chain**, and it is worth being precise about what it says and about whom.

From the complaint (¶12):

> from at least September 2019 until June 2022, Sigma Chain … a trading firm owned and
> controlled by Zhao, engaged in wash trading that artificially inflated the trading
> volume … on the Binance.US Platform

From ¶33, establishing what Sigma Chain was:

> [it] was an active trader on both Binance Platforms, and described itself as "the
> main market maker for Binance.com"

And ¶269, on the mechanism:

> Sigma Chain held dozens of user accounts through which it conducted wash trading
> that fraudulently inflated trading volumes on the Binance.US Platform

Two things follow, and they pull in opposite directions:

- **The allegation is about Binance.US**, a different book from the one in these
  files. Nothing in the complaint says the Binance.com BTC/USDT tape studied here was
  inflated; the Sigma Chain wash-trading claim is tied to the US platform.
- **The same firm described itself as Binance.com's main market maker.** So the
  allegation is not about some other exchange's corner of the market. It is about an
  affiliate of this venue, on an affiliate platform, using dozens of accounts.

## What this does and does not change about these notes

**It does not invalidate the day.** The criminal resolutions are about AML, sanctions
and US-customer access — compliance failures, not a finding that the matching engine
mis-reported prices. A print in these files is still two orders meeting.

**It does not make the volume clean either.** This dataset cannot tell a wash from a
real trade, and it is worth being explicit about why: `trades` has **no account id and
no participant identity** — only the aggressor's side ([the trades
table](dataset-trades.md#what-this-table-cannot-tell-you)). A round trip between two
accounts of one owner and a genuine buyer meeting a genuine seller produce the same
row. So every volume figure here — 165,625 BTC ≈ 3.2 bn USD — is a statement about
**prints**, not about distinct economic interest. That was true before 2023 and it is
true now; the complaints simply show it is not a hypothetical worry.

**What would move the needle:** the kind of structure the complaint describes — one
firm on many accounts, printing on both sides — shows up in the tape as prints that
are adjacent in time, size and price, at a rate real flow does not produce. Nobody has
looked for that here, and this study makes no claim either way.

## The sources, and the copies

Each one was fetched once, on **2026-12-16**, and kept byte for byte. The copies that
may be republished **are in the repository** under `docs/sources/`, so the citation
and the copy sit side by side and a reader can check any claim above against the
document it came from.

What may be committed is decided by the licence, not by preference. The DOJ, CFTC,
SEC and Treasury releases are US Government works — public domain, no copyright — and
Wikipedia is CC BY-SA 4.0, so those six are published here with the rest of the notes.
The BBC/Star item is © the publisher: it is fetched to a git-ignored folder
(`sources/archive/`), quoted above in a short excerpt, and linked at the original
only. `docs/sources/MANIFEST.json` records every copy's URL, licence, retrieval date
and sha256; `uv run python tools/archive_sources.py --verify` re-checks them.

| Source | Original | Copy in the repository | Licence | sha256 | Bytes |
| --- | --- | --- | --- | --- | ---: |
| **CFTC — Release 8680-23, 2023-03-27 — CFTC Charges Binance and Its Founder, Changpeng Zhao, with Willful Evasion of Federal Law and Operating an Illegal Digital Asset Derivatives Exchange** | [original](https://www.cftc.gov/PressRoom/PressReleases/8680-23) | [retrieved 2026-12-16](../sources/cftc-2023-03-27.html) | public domain (US Government work) | `508082aa04b2` | 44,962 |
| **SEC — Press Release 2023-101, 2023-06-05 — SEC Files 13 Charges Against Binance Entities and Founder Changpeng Zhao** | [original](https://www.sec.gov/newsroom/press-releases/2023-101) | [retrieved 2026-12-16](../sources/sec-2023-06-05.html) | public domain (US Government work) | `e48fa1083cb7` | 68,127 |
| **SEC — litigation release, complaint PDF, 2023-06-05 — SEC v. Binance Holdings Ltd. — complaint (the Sigma Chain allegations)** | [original](https://www.sec.gov/files/litigation/complaints/2023/comp-pr2023-101.pdf) | [retrieved 2026-12-16](../sources/sec-complaint-2023-06-05.pdf) | public domain (US Government work) | `0bee93782b4e` | 1,304,370 |
| **US Department of Justice — Office of Public Affairs, 2023-11-21 — Binance and CEO Plead Guilty to Federal Charges in $4B Resolution** | [original](https://www.justice.gov/opa/pr/binance-and-ceo-plead-guilty-federal-charges-4b-resolution) | [retrieved 2026-12-16](../sources/doj-2023-11-21.html) | public domain (US Government work) | `1c375e1a4f20` | 100,434 |
| **US Department of the Treasury — press release jy1925, 2023-11-21 — U.S. Treasury Announces Largest Settlements in History with World's Largest Virtual Currency Exchange Binance for Violations of U.S. Anti-Money Laundering and Sanctions Laws** | [original](https://home.treasury.gov/news/press-releases/jy1925) | [retrieved 2026-12-16](../sources/treasury-2023-11-21.html) | public domain (US Government work) | `42cec96635cc` | 74,194 |
| **Wikipedia, retrieved 2026-12-16 — Binance** | [original](https://en.wikipedia.org/wiki/Binance) | [retrieved 2026-12-16](../sources/wikipedia-binance.html) | CC BY-SA 4.0 | `6e06efcc6a50` | 812,660 |
| **BBC News, via The Star (Kenya), 2025-10-24 — President Trump pardons Binance founder Changpeng Zhao** | [original](https://www.the-star.co.ke/news/world/2025-10-24-trump-pardons-binance-founder-changpeng-zhao) | *not committed* — `sources/archive/bbc-star-2025-10-24.html`, retrieved 2026-12-16 (local only) | © the publisher | `014a3cb35268` | 197,411 |

Three notes:

- The **SEC** and **DOJ** pages refuse an automated fetch — sec.gov answers 403 to
  this host and justice.gov answers a bot interstitial — so their bytes come from the
  Wayback Machine's copy of the same URL. The originals are linked as published; the
  archived copies are the Wayback render.
- The **SEC complaint** is the 136-page PDF; the paragraph numbers above refer to it.
- **Licence and attribution:** the DOJ, CFTC, SEC and Treasury documents are US
  Government works and carry no copyright. The Wikipedia copy is CC BY-SA 4.0:
  attribution to Wikipedia, "Binance", retrieved 2026-12-16, with the copy stored
  unmodified. The BBC/Star item is © the publisher and is quoted here in short
  excerpts only — that one copy is **not** in the repository.
- **Reading a copy:** on the built site the `.html` links open the page as it was
  captured; on GitHub an `.html` file in the tree is shown as source, so use *Raw* or
  download it. The complaint is a PDF either way.

## What this page is not

Not legal advice, not investment advice, and not a finding of fact: the primary
documents are the ones archived, and they are the ones to read. Nor is it an argument
that the data in these notes is wrong. It is here because the rows come from a
specific company's matching engine, and a reader deserves to know which one — and what
that company has admitted, what it has been accused of, and the one thing the file
genuinely cannot settle.
