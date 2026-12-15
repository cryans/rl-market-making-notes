"""Keep a local copy of the papers these notes cite, so the provenance survives.

A citation that is only a URL is a citation that can rot. This script downloads the
reference PDFs into `docs/refs/` — which is *inside* `docs/`, so the published site
serves them and every page can link the paper **offline** as well as online — and
checks each against a recorded SHA-256, so a re-download that returns something
different fails loudly instead of silently replacing the record.

Run:
    python3 tools/fetch_refs.py            # fetch anything missing, verify checksums
    python3 tools/fetch_refs.py --check    # verify only, download nothing
    python3 tools/fetch_refs.py --force    # re-download and re-verify

The files are committed (they are the record), unlike `tools/data/`, which is
Crypto Lake's sample and is git-ignored.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFS_DIR = HERE.parent / "docs" / "refs"

#: name -> (url, sha256, note). The checksum is of the exact bytes served on the
#: date it was first fetched; if a re-fetch differs, the upstream changed.
REFS = {
    "avellaneda-stoikov-2008.pdf": (
        "https://people.orie.cornell.edu/sfs33/LimitOrderBook.pdf",
        "7a53a062ce5786167b592c457975edf212656615f36d6eae148bf410e63858de",
        "Avellaneda & Stoikov, 'High-frequency trading in a limit order book' — "
        "author-hosted working-paper version dated 2006-10-05, 14 pages; the "
        "journal version is Quantitative Finance 8(3), 217-224 (2008)",
    ),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fetch and verify the cited reference PDFs.")
    ap.add_argument("--check", action="store_true", help="verify only, download nothing")
    ap.add_argument("--force", action="store_true", help="re-download even if present")
    args = ap.parse_args(argv)

    REFS_DIR.mkdir(parents=True, exist_ok=True)
    failures = 0

    for name, (url, expected, note) in REFS.items():
        dest = REFS_DIR / name
        print(f"{name}")
        print(f"  source : {url}")
        print(f"  note   : {note}")

        if dest.exists() and not args.force:
            got = sha256(dest)
            state = "present" if got == expected else "PRESENT BUT DIFFERENT"
        elif args.check:
            print("  MISSING (and --check was given)")
            failures += 1
            continue
        else:
            print("  fetching ...", end="", flush=True)
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    data = r.read()
            except Exception as exc:                      # noqa: BLE001
                print(f" FAILED: {exc}")
                failures += 1
                continue
            tmp = dest.with_suffix(dest.suffix + ".part")
            tmp.write_bytes(data)
            tmp.replace(dest)
            print(f" {len(data):,} bytes")
            got = sha256(dest)
            state = "downloaded" if got == expected else "DOWNLOADED BUT DIFFERENT"

        print(f"  sha256 : {got}")
        if got == expected:
            print(f"  checksum OK ({state})")
        else:
            print(f"  CHECKSUM MISMATCH ({state}) — expected {expected}")
            failures += 1

    print()
    if failures:
        print(f"{failures} reference(s) failed.")
        return 1
    print(f"ok - {len(REFS)} reference(s) in {REFS_DIR}, all checksums match")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
