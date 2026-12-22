#!/usr/bin/env python3
"""The version the board's silk carries: git describe --tags --always, with
-dirty appended when a tracked file outside images/ is modified.  The
renders in images/ are made from the board, so remaking them does not
make the board dirty: the version they show is the commit the board is
at.

Run: uv run --no-project python -I scripts/describe.py
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def describe() -> str:
    git = ["git", "-C", str(ROOT)]
    version = subprocess.run(git + ["describe", "--tags", "--always"], check=True, capture_output=True, text=True).stdout.strip()
    changed = subprocess.run(git + ["status", "--porcelain", "--untracked-files=no", "--", ".", ":!images"],
                             check=True, capture_output=True, text=True).stdout.strip()
    return version + ("-dirty" if changed else "")


if __name__ == "__main__":
    print(describe())
