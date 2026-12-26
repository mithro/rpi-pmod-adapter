#!/usr/bin/env python3
"""Fetch the Tiny Tapeout demoboard's KiCad files, at one pinned commit, into tmp/.

For the assembly renders on the demoboard (scripts/kicad10.sh assembly-tt).
The board is TinyTapeout/tt-demo-pcb, "Tiny Tapeout Demoboard v3" rev 3.4
(the ETR board, RP2350B), Apache-2.0; its files are not kept in this
repository, only fetched, over SSH, into tmp/tt-demo-pcb (git-ignored).
Nothing in the checkout is run: it is read as data.

Run: uv run --no-project python -I scripts/fetch_tt_demo.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "tmp/tt-demo-pcb"
URL = "git@github.com:TinyTapeout/tt-demo-pcb.git"
#: main on 2026-12-22, "Minor BOM tweaks": the board file says rev 3.4.
COMMIT = "babd08059a396bb3377964a8e3c0ede340119516"
PCB = "tinytapeout-demo.kicad_pcb"


def git(*args: str) -> str:
    return subprocess.run(("git", "-C", str(DEST), *args), check=True, text=True,
                          stdout=subprocess.PIPE).stdout.strip()


def head() -> str:
    """The checkout's commit, or nothing before the first fetch."""
    done = subprocess.run(("git", "-C", str(DEST), "rev-parse", "--verify", "--quiet", "HEAD"),
                          text=True, stdout=subprocess.PIPE)
    return done.stdout.strip() if done.returncode == 0 else ""


def main() -> int:
    if not (DEST / ".git").is_dir():
        DEST.mkdir(parents=True, exist_ok=True)
        git("init", "--quiet")
        git("remote", "add", "origin", URL)
    if head() != COMMIT:
        git("fetch", "--quiet", "--depth", "1", "origin", COMMIT)
        git("checkout", "--quiet", "--detach", "--force", "FETCH_HEAD")
    if head() != COMMIT:
        raise SystemExit(f"{DEST} is at {head()}, not the pinned {COMMIT}")
    if not (DEST / PCB).is_file():
        raise SystemExit(f"{DEST / PCB} is missing")
    print(f"{DEST.relative_to(ROOT)} at {COMMIT[:9]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
