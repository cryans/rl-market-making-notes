#!/usr/bin/env python3
"""Fetch the analysed repository — a dependency, not part of this repository.

`CossonArthur/RL-Market-Making` supplies the strategy code, the simulator and the
two shipped Q-tables that the scripts in `tools/` import and count. It is pinned at
the commit these notes were written against (55ee16d, 2024-07-02) and cloned
read-only into `deps/RL-Market-Making/`, which is git-ignored — the same treatment
as the market data in `tools/data/` (see `fetch_data.py`).

    python3 tools/fetch_repo.py              # clone (or say it is already there)
    python3 tools/fetch_repo.py --force      # delete and clone again
    python3 tools/fetch_repo.py --dir PATH   # somewhere else

Needs `git` on PATH; nothing else, no Python packages. The clone is never modified:
only `git clone` and `git checkout` are run, and the working tree is left clean.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from repo import PIN, ROOT, URL  # noqa: E402

DEFAULT_DEST = ROOT / "deps" / "RL-Market-Making"


def git(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def head(dest: Path) -> str | None:
    """The commit the clone is sitting on, or None if it is not a git checkout."""
    out = git("rev-parse", "HEAD", cwd=dest)
    return out.stdout.strip() if out.returncode == 0 else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, default=DEFAULT_DEST,
                    help="destination (default deps/RL-Market-Making)")
    ap.add_argument("--force", action="store_true", help="remove an existing clone first")
    args = ap.parse_args()
    dest: Path = args.dir

    if shutil.which("git") is None:
        print("git is needed to fetch the analysed repository", file=sys.stderr)
        return 2

    if dest.exists() and args.force:
        print(f"removing {dest}")
        shutil.rmtree(dest)

    if (dest / ".git").is_dir():
        current = head(dest)
        if current == PIN:
            print(f"{dest} is already at the pinned commit {PIN[:12]} — nothing to do")
            return 0
        print(f"{dest} is at {str(current)[:12]}, checking out the pinned commit")
        out = git("checkout", "--quiet", "--detach", PIN, cwd=dest)
        if out.returncode != 0:
            print(f"checkout failed: {out.stderr.strip()}", file=sys.stderr)
            return 1
        print(f"now at {PIN[:12]}")
        return 0

    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"cloning {URL} -> {dest}")
    out = git("clone", "--quiet", URL, str(dest))
    if out.returncode != 0:
        print(f"clone failed: {out.stderr.strip()}", file=sys.stderr)
        return 1
    out = git("checkout", "--quiet", "--detach", PIN, cwd=dest)
    if out.returncode != 0:
        print(f"checkout of the pinned commit failed: {out.stderr.strip()}", file=sys.stderr)
        return 1

    size = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file()) / 1e6
    tables = sorted(p.name for p in (dest / "model").glob("*.npy"))
    print(f"at {PIN[:12]} — {size:.1f} MB, Q-tables: {', '.join(tables) or 'none found'}")
    print("read-only: nothing inside it is written to by these notes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
