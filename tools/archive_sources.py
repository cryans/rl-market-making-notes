#!/usr/bin/env python3
"""Fetch the Binance sources the notes cite, and keep a copy of each one.

The `About Binance` page quotes these sources and links them. Links rot: a page is
rewritten, paywalled, or taken down, and a claim that rested on it can no longer be
checked. So each source is fetched once and kept, byte for byte — and the page links
the copy next to the original, with the date it was retrieved.

WHERE THE COPIES LIVE: TWO PLACES, BY LICENCE
---------------------------------------------
The notes under `docs/` are published from a public repository (CC BY 4.0), so a copy
may only be committed if somebody other than us allows it:

* **Public domain and Creative Commons** — the DOJ, CFTC, SEC and Treasury releases
  (US Government works, no copyright) and Wikipedia (CC BY-SA 4.0) — are fetched into
  **`docs/sources/`** and committed. A reader can follow the citation to the copy.
* **Copyrighted** — the BBC/Star item — is fetched into **`sources/archive/`**, which
  is git-ignored: it is kept on the machine that wrote the notes and not
  redistributed. The page quotes a short excerpt and links the original only.

`MANIFEST.json` in each folder records, for every copy there: url, publisher, date,
licence, the **retrieved** date, sha256 and byte count. In `docs/sources/` that file
is committed, so the retrieval date and the fingerprint of a published copy are part
of the record rather than a file's mtime. `--verify` re-checks the copies against it.

Some of these hosts refuse an automated fetch (SEC answers 403, justice.gov answers
an interstitial, the news sites answer 401/403). Where the original refuses, the
bytes come from the Wayback Machine's copy of that same URL. `Source.via` records
which, and the page says so.

USAGE
-----
    uv run python tools/archive_sources.py            # fetch what is missing, write manifests
    uv run python tools/archive_sources.py --force    # re-download everything
    uv run python tools/archive_sources.py --verify   # check the copies against the manifest
    uv run python tools/archive_sources.py --table    # print the citation table for the page
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DOCS = ROOT / "docs" / "sources"          # publishable copies: committed
PRIVATE = ROOT / "sources" / "archive"    # copyrighted: git-ignored
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

RETRIEVED = "2026-12-16"                  # the day the copies below were fetched

PUBLIC_DOMAIN = "public domain (US Government work)"
CC_BY_SA = "CC BY-SA 4.0"
COPYRIGHT = "© the publisher"
PUBLISHABLE = (PUBLIC_DOMAIN, CC_BY_SA)


@dataclass(frozen=True, slots=True)
class Source:
    """One cited source: what it is, where it lives, and how to fetch the bytes."""

    slug: str
    title: str
    publisher: str
    date: str
    url: str
    via: str                  # "direct" | "wayback"
    licence: str
    ext: str = "html"
    stamp: str = "2024id_"    # which Wayback snapshot id_ the bytes come from
    retrieved: str = RETRIEVED

    @property
    def fetch_url(self) -> str:
        """The URL that actually serves the bytes from this machine."""
        if self.via == "direct":
            return self.url
        return f"https://web.archive.org/web/{self.stamp}/{self.url}"

    @property
    def publishable(self) -> bool:
        """True when the licence lets the copy be committed to a public repo."""
        return self.licence in PUBLISHABLE

    @property
    def folder(self) -> Path:
        return DOCS if self.publishable else PRIVATE

    @property
    def path(self) -> Path:
        return self.folder / f"{self.slug}.{self.ext}"

    @property
    def rel(self) -> str:
        """The copy's path relative to the repository root."""
        return self.path.relative_to(ROOT).as_posix()

    @property
    def href(self) -> str | None:
        """The link to the copy from a page in `docs/project/`, if it is published."""
        return f"../sources/{self.slug}.{self.ext}" if self.publishable else None


SOURCES: tuple[Source, ...] = (
    Source(
        slug="cftc-2023-03-27",
        title="CFTC Charges Binance and Its Founder, Changpeng Zhao, with Willful "
              "Evasion of Federal Law and Operating an Illegal Digital Asset "
              "Derivatives Exchange",
        publisher="CFTC — Release 8680-23",
        date="2023-03-27",
        url="https://www.cftc.gov/PressRoom/PressReleases/8680-23",
        via="direct",
        licence=PUBLIC_DOMAIN,
    ),
    Source(
        slug="sec-2023-06-05",
        title="SEC Files 13 Charges Against Binance Entities and Founder Changpeng Zhao",
        publisher="SEC — Press Release 2023-101",
        date="2023-06-05",
        url="https://www.sec.gov/newsroom/press-releases/2023-101",
        via="wayback",                       # sec.gov answers 403 to this host
        licence=PUBLIC_DOMAIN,
    ),
    Source(
        slug="sec-complaint-2023-06-05",
        title="SEC v. Binance Holdings Ltd. — complaint (the Sigma Chain allegations)",
        publisher="SEC — litigation release, complaint PDF",
        date="2023-06-05",
        url="https://www.sec.gov/files/litigation/complaints/2023/comp-pr2023-101.pdf",
        via="wayback",
        licence=PUBLIC_DOMAIN,
        ext="pdf",
    ),
    Source(
        slug="doj-2023-11-21",
        title="Binance and CEO Plead Guilty to Federal Charges in $4B Resolution",
        publisher="US Department of Justice — Office of Public Affairs",
        date="2023-11-21",
        url="https://www.justice.gov/opa/pr/binance-and-ceo-plead-guilty-federal-charges-4b-resolution",
        via="wayback",                       # justice.gov answers a bot interstitial
        licence=PUBLIC_DOMAIN,
        stamp="20231122id_",                 # the snapshot that answers without a 429
    ),
    Source(
        slug="treasury-2023-11-21",
        title="U.S. Treasury Announces Largest Settlements in History with World's "
              "Largest Virtual Currency Exchange Binance for Violations of U.S. "
              "Anti-Money Laundering and Sanctions Laws",
        publisher="US Department of the Treasury — press release jy1925",
        date="2023-11-21",
        url="https://home.treasury.gov/news/press-releases/jy1925",
        via="direct",
        licence=PUBLIC_DOMAIN,
    ),
    Source(
        slug="wikipedia-binance",
        title="Binance",
        publisher="Wikipedia",
        date="retrieved 2026-12-16",
        url="https://en.wikipedia.org/wiki/Binance",
        via="direct",
        licence=CC_BY_SA,
    ),
    Source(
        slug="bbc-star-2025-10-24",
        title="President Trump pardons Binance founder Changpeng Zhao",
        publisher="BBC News, via The Star (Kenya)",
        date="2025-10-24",
        url="https://www.the-star.co.ke/news/world/2025-10-24-trump-pardons-binance-founder-changpeng-zhao",
        via="direct",
        licence=COPYRIGHT,
    ),
)


def fetch(src: Source, force: bool = False, attempts: int = 3,
          pause: float = 20.0) -> str:
    """Fetch one source to `src.path`. Returns 'have' | 'got' | 'FAILED ...'.

    Two things this has to survive. The host may answer `Content-Encoding: gzip`
    (the SEC page does), and `urllib` hands back the compressed bytes — so a gzip
    stream is decompressed before it is stored. And the Wayback Machine answers 429
    to a burst, so a rate-limited attempt is retried after a pause.
    """
    if src.path.exists() and not force:
        return "have"
    src.path.parent.mkdir(parents=True, exist_ok=True)
    data = b""
    for attempt in range(attempts):
        req = urllib.request.Request(src.fetch_url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < attempts - 1:
                time.sleep(pause)
                continue
            return f"FAILED HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError) as e:
            return f"FAILED {e}"
    if data[:2] == b"\x1f\x8b":                 # gzip magic: store the plain bytes
        data = gzip.decompress(data)
    if len(data) < 2048:
        return f"FAILED only {len(data)} bytes — probably a bot wall"
    src.path.write_bytes(data)
    return "got"


def digest(path: Path) -> tuple[str, int]:
    """(sha256, bytes) of a copy on disk."""
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest(), len(data)


def entry(src: Source) -> dict[str, object]:
    """The manifest record for one source: citation, licence and fingerprint."""
    sha, size = digest(src.path) if src.path.exists() else ("", 0)
    return {
        "slug": src.slug,
        "file": src.rel,
        "title": src.title,
        "publisher": src.publisher,
        "date": src.date,
        "url": src.url,
        "fetched_via": src.via,
        "licence": src.licence,
        "retrieved": src.retrieved,
        "sha256": sha,
        "bytes": size,
    }


def write_manifests() -> None:
    """Write `MANIFEST.json` beside the copies, one file per folder."""
    for folder in (DOCS, PRIVATE):
        rows = [entry(s) for s in SOURCES if s.folder == folder and s.path.exists()]
        if not rows:
            continue
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "MANIFEST.json").write_text(
            json.dumps({"retrieved": RETRIEVED, "sources": rows}, indent=2) + "\n",
            encoding="utf-8",
        )


def read_manifest(folder: Path) -> dict[str, dict[str, object]]:
    path = folder / "MANIFEST.json"
    if not path.exists():
        return {}
    body = json.loads(path.read_text(encoding="utf-8"))
    return {str(r["slug"]): r for r in body.get("sources", [])}


def table() -> str:
    """The citation table for the docs page: original, copy, licence, fingerprint."""
    rows = ["| Source | Original | Copy in the repository | Licence | sha256 | Bytes |",
            "| --- | --- | --- | --- | --- | ---: |"]
    for src in SOURCES:
        name = f"{src.publisher}, {src.date} — {src.title}"
        if not src.path.exists():
            copy, sha, size = "*(not archived)*", "—", "—"
        else:
            sha_full, n = digest(src.path)
            sha, size = f"`{sha_full[:12]}`", f"{n:,}"
            if src.href:
                copy = f"[retrieved {src.retrieved}]({src.href})"
            else:
                copy = (f"*not committed* — `{src.rel}`, "
                        f"retrieved {src.retrieved} (local only)")
        rows.append(f"| **{name}** | [original]({src.url}) | {copy} "
                    f"| {src.licence} | {sha} | {size} |")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true", help="re-download everything")
    ap.add_argument("--verify", action="store_true",
                    help="check the copies against MANIFEST.json, download nothing")
    ap.add_argument("--table", action="store_true",
                    help="print the docs-page citation table and exit")
    args = ap.parse_args(argv)

    if args.table:
        print(table())
        return 0

    fails = 0
    for src in SOURCES:
        where = "docs" if src.publishable else "private"
        if args.verify:
            if not src.path.exists():
                print(f"  MISSING  {src.rel}")
                fails += 1
                continue
            sha, size = digest(src.path)
            recorded = read_manifest(src.folder).get(src.slug, {}).get("sha256")
            state = "OK" if recorded == sha else "CHANGED"
            fails += state == "CHANGED"
            print(f"  {state:7s} {src.rel:44s} {size:>10,} B  {sha[:12]}  {where}")
        else:
            result = fetch(src, force=args.force)
            fails += result.startswith("FAILED")
            print(f"  {result:6s} {src.rel:44s} {src.via}")

    if not (args.verify or args.table):
        write_manifests()

    print()
    if fails:
        print(f"{fails} of {len(SOURCES)} source(s) need attention.")
        return 1
    n_docs = sum(1 for s in SOURCES if s.publishable)
    print(f"ok — {n_docs} copies in docs/sources/ (committed, public domain or CC) and "
          f"{len(SOURCES) - n_docs} in sources/archive/ (git-ignored, copyrighted)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
