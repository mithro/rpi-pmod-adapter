#!/usr/bin/env python3
"""A copy of the board with the simplified Pi and Arty attached, for rendering.

KiCad draws a board's footprint models and nothing else, so the two STEP
files scripts/make_models.py writes (already in the adapter's frame) go
on one footprint with no pads at the tab frame's origin, and kicad-cli
renders that copy.  The real board is not touched.

Run: scripts/kicad10.sh assembly        (models, this, then the renders)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I

from make_pcb import ROOT, at  # noqa: E402

MODELS = ("rpi4b", "arty-a7")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pcb", type=Path, default=ROOT / "rpi-pmod-adapter.kicad_pcb")
    ap.add_argument("--models", type=Path, default=ROOT / "tmp/models")
    ap.add_argument("--out", type=Path, default=ROOT / "tmp/assembly/rpi-pmod-adapter.kicad_pcb")
    args = ap.parse_args()
    board = pcbnew.LoadBoard(str(args.pcb))
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID("Mech", "SimplifiedBoards"))
    fp.SetReference("MECH1")
    fp.SetValue("Pi 4B and Arty A7, simplified")
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    fp.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
    fp.SetPosition(at(0, 0))
    for name in MODELS:
        path = args.models / f"{name}.step"
        if not path.exists():
            raise SystemExit(f"{path} is missing: run scripts/make_models.py first")
        model = pcbnew.FP_3DMODEL()
        model.m_Filename = str(path)
        fp.Models().push_back(model)
    board.Add(fp)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    pcbnew.SaveBoard(str(args.out), board)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
