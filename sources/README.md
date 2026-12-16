# sources/

Copies of the articles cited on [About Binance](../docs/project/binance.md). Which ones
live where is decided by their licence:

- **`docs/sources/`** (committed) — the copies that may be republished: the DOJ, CFTC,
  SEC and Treasury releases (US Government works, public domain) and Wikipedia
  (CC BY-SA 4.0). They are published with the notes, so a reader can follow a citation
  to the document itself. `docs/sources/MANIFEST.json` records each one's URL,
  licence, retrieval date and sha256.
- **`sources/archive/`** (git-ignored, this folder) — the copyrighted one, the BBC/Star
  item: kept on the machine that wrote the notes and **not** redistributed. The page
  quotes a short excerpt and links the original.

`tools/archive_sources.py` puts the copies back and writes the manifests:

```bash
uv run python tools/archive_sources.py            # fetch what is missing, write manifests
uv run python tools/archive_sources.py --verify   # check the copies against the manifest
uv run python tools/archive_sources.py --table    # the citation table for the page
```

Everything was retrieved on **2026-12-16**, so a copy's date is the record in the
manifest rather than a file's modification time.
