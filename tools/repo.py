"""Where the analysed repository is — the one dependency this project cannot ship.

`CossonArthur/RL-Market-Making` is not part of this repository and is not vendored:
its strategy code, its simulator and its two shipped Q-tables are *inputs* to the
scripts here, on the same footing as the market data. `tools/fetch_repo.py` clones
it at the pinned commit into `deps/RL-Market-Making/` (git-ignored).

Two layouts are accepted, in this order:

  1. `deps/RL-Market-Making/`      — what `tools/fetch_repo.py` creates;
  2. `../RL-Market-Making/`        — a clone kept as a sibling of this checkout, which
                                     is how an older working copy is laid out.

Nothing else in `tools/` should hard-code either path: import `repo_dir()` from
here, so there is one answer to "where is it" and one error message when it is
missing.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]

# The commit these notes were written against: frozen, 2024-07-02 ("result").
PIN = "55ee16d5b0274ee429cbb5b7f2d155683fda6194"
URL = "https://github.com/CossonArthur/RL-Market-Making"


def candidates() -> list[pathlib.Path]:
    """Every place the analysed repository is looked for, in order."""
    return [ROOT / "deps" / "RL-Market-Making", ROOT.parent / "RL-Market-Making"]


def repo_dir() -> pathlib.Path:
    """The analysed repository, or a SystemExit that says how to fetch it."""
    for path in candidates():
        if (path / "strategies").is_dir() and (path / "model").is_dir():
            return path
    raise SystemExit(
        "The analysed repository is missing — it is a dependency of these scripts,\n"
        "not part of this repository, and it is pinned at commit 55ee16d.\n"
        "Fetch it:\n\n"
        "    python3 tools/fetch_repo.py\n"
    )
