#!/usr/bin/env python3
"""A copy of the board with the Pi and the real Tiny Tapeout demoboard attached, for rendering.

KiCad draws one board and its footprints' models, so the demoboard goes
in as a model: kicad-cli exports it as VRML, which keeps its solder mask,
copper, silk screen and parts, and that file hangs on one footprint with
no pads at the tab frame's origin, beside the simplified Pi of
scripts/make_models.py.  The real board is not touched.

Two steps, with kicad-cli's VRML export between them:

  --prepare   copies the demoboard (tmp/tt-demo-pcb, fetched by
              scripts/fetch_tt_demo.py) to tmp/assembly-tt/demo/ with its
              model paths pointing at KiCad 10's library and at this
              repository's tinytapeout-kicad-libs
  (default)   reads both boards, works out where the demoboard is when
              the three plugs are in its three Pmod hosts, checks every
              plug pad meets a host pad, and writes
              tmp/assembly-tt/rpi-pmod-adapter.kicad_pcb

The demoboard lies face up like the adapter, turned half a turn so its
host edge meets the plug edge.  Along that edge its pad 1 to 6 row is
3.81 above its top face and its 7 to 12 row 1.27 (KiCad's
PinSocket_2x06_P2.54mm_Horizontal, whose face is 12.57 from pad 1); the
adapter's rows are 1.27 and 3.81 below its underside, so the hosts' tops
touch the adapter's underside.  The plug bodies stop 0.25 short of the
host faces, as on the Arty in scripts/make_models.py.

Run: scripts/kicad10.sh assembly-tt     (fetch, models, this, the renders)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO_SRC = ROOT / "tmp/tt-demo-pcb/tinytapeout-demo.kicad_pcb"
WORK = ROOT / "tmp/assembly-tt"
DEMO_COPY = WORK / "demo/tinytapeout-demo.kicad_pcb"
DEMO_VRML = WORK / "tt-demo.wrl"
PI_MODEL = ROOT / "tmp/models/rpi4b.step"

#: The plug bodies' faces in the tab frame, as scripts/make_models.py has
#: them, and the gap left to the host faces.
PLUG_FACE_Y = -2.57
FACE_GAP = 0.25
#: KiCad's horizontal 2x6 socket: its face from pad 1, and its rows above
#: the board it stands on.
HOST_FACE_FROM_PAD1 = 12.57
HOST_ROW_1_6, HOST_ROW_7_12 = 3.81, 1.27
#: The plug's rows below the adapter's underside.
PLUG_ROW_1_6, PLUG_ROW_7_12 = 1.27, 3.81
#: A plug pad and its host pad may be this far apart along the edge.
TOLERANCE = 0.1


def prepare() -> int:
    """The demoboard copied to where its models resolve inside KiCad 10's image."""
    if not DEMO_SRC.is_file():
        raise SystemExit(f"{DEMO_SRC} is missing: run scripts/fetch_tt_demo.py first")
    text = DEMO_SRC.read_text(encoding="utf-8")
    # The board names KiCad 9's model library, in two spellings; the image has 10's.
    text = text.replace(":KICAD9_3DMODEL_DIR:", "${KICAD10_3DMODEL_DIR}/")
    text = text.replace("${KICAD9_3DMODEL_DIR}", "${KICAD10_3DMODEL_DIR}")
    DEMO_COPY.parent.mkdir(parents=True, exist_ok=True)
    DEMO_COPY.write_text(text, encoding="utf-8")
    # Its DIP switch's model is ${KIPRJMOD}/tinytapeout-kicad-libs/..., the
    # submodule this repository has too.
    link = DEMO_COPY.parent / "tinytapeout-kicad-libs"
    if not link.is_symlink():
        os.symlink(os.path.relpath(ROOT / "tinytapeout-kicad-libs", link.parent), link)
    print(f"wrote {DEMO_COPY.relative_to(ROOT)}")
    return 0


def pmod_pads(board, *, hosts: bool):
    """{reference: (value, {pad number: (x mm, y mm, net)})} of the 2x6 Pmod connectors."""
    import pcbnew

    out = {}
    for fp in board.GetFootprints():
        name = str(fp.GetFPID().GetLibItemName())
        if "2x06" not in name or ("PinSocket" in name) != hosts:
            continue
        pads = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y),
                                p.GetNetname()) for p in fp.Pads()}
        out[fp.GetReference()] = (fp.GetValue(), pads)
    return out


def assemble(args) -> int:
    import pcbnew

    sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling modules, even under python -I
    from make_pcb import at

    for path, how in ((DEMO_COPY, "--prepare"), (DEMO_VRML, "kicad-cli pcb export vrml"),
                      (PI_MODEL, "scripts/make_models.py")):
        if not path.exists():
            raise SystemExit(f"{path} is missing: {how} first (scripts/kicad10.sh assembly-tt does it all)")
    board = pcbnew.LoadBoard(str(args.pcb))
    demo = pcbnew.LoadBoard(str(DEMO_COPY))
    plugs = pmod_pads(board, hosts=False)
    hosts = pmod_pads(demo, hosts=True)
    if len(plugs) != 3 or len(hosts) != 3:
        raise SystemExit(f"expected three plugs and three hosts, found {sorted(plugs)} and {sorted(hosts)}")
    # Half a turn: the adapter's x runs against the demoboard's.  The plug
    # with the least pad 1 x meets the host with the greatest.
    by_plug = sorted(plugs, key=lambda r: plugs[r][1]["1"][0])
    by_host = sorted(hosts, key=lambda r: -hosts[r][1]["1"][0])
    first_plug, first_host = plugs[by_plug[0]][1]["1"], hosts[by_host[0]][1]["1"]
    x_sum = first_plug[0] + first_host[0]  # adapter x = x_sum - demoboard x
    worst = 0.0
    for p, h in zip(by_plug, by_host):
        for number, (px, py, _net) in plugs[p][1].items():
            hx, hy, _ = hosts[h][1][number]
            worst = max(worst, abs(x_sum - hx - px))
            # Pads 1 to 6 on the plug's outer row, the host's inner row.
            if (py > plugs[p][1]["7"][1]) != (hy < hosts[h][1]["7"][1]):
                raise SystemExit(f"{p} pad {number} is not on the row of {h} pad {number}")
            # Each signal pad on the host's pad of the same bank and bit:
            # /UI_IN3 on ui_in3.
            if number not in ("5", "6", "11", "12") and _net.lstrip("/").lower() != hosts[h][1][number][2].lstrip("/").lower():
                raise SystemExit(f"{p} pad {number} carries {_net}, {h} pad {number} {hosts[h][1][number][2]}")
        print(f"{p} {plugs[p][0]}, pad 1 {plugs[p][1]['1'][2]}  ->  demoboard {h}, pad 1 {hosts[h][1]['1'][2]}")
    if worst > TOLERANCE:
        raise SystemExit(f"a plug pad is {worst:.3f} mm from its host pad along the edge")
    print(f"every plug pad within {worst:.3f} mm of its host pad along the edge")

    origin = at(0, 0)
    ox = pcbnew.ToMM(origin.x)
    adapter_thick = pcbnew.ToMM(board.GetDesignSettings().GetBoardThickness())
    demo_thick = pcbnew.ToMM(demo.GetDesignSettings().GetBoardThickness())
    if abs(PLUG_ROW_7_12 - PLUG_ROW_1_6 - (HOST_ROW_1_6 - HOST_ROW_7_12)) > 1e-9:
        raise SystemExit("the plug's rows and the host's are not the same distance apart")
    # The VRML's origin is the demoboard file's own, y up, z from the
    # middle of the board's thickness; turned half a turn about z its y
    # runs with the tab frame's y', so only x needs the frame's origin.
    host_face = max(pads["1"][1] for _value, pads in hosts.values()) + HOST_FACE_FROM_PAD1
    demo_top = -(adapter_thick + PLUG_ROW_1_6) - HOST_ROW_1_6
    offset = (x_sum - ox, PLUG_FACE_Y - FACE_GAP - host_face, demo_top - demo_thick / 2)
    print(f"demoboard top face {-demo_top:.2f} mm below the adapter's, "
          f"host faces {FACE_GAP} mm from the plug bodies")

    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID("Mech", "TinyTapeoutDemoboard"))
    fp.SetReference("MECH1")
    fp.SetValue("Pi 4B, simplified, and the Tiny Tapeout demoboard")
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    fp.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
    fp.SetPosition(origin)
    pi = pcbnew.FP_3DMODEL()
    pi.m_Filename = str(PI_MODEL)
    fp.Models().push_back(pi)
    tt = pcbnew.FP_3DMODEL()
    tt.m_Filename = str(DEMO_VRML)
    tt.m_Offset = pcbnew.VECTOR3D(*offset)
    tt.m_Rotation = pcbnew.VECTOR3D(0, 0, 180)
    fp.Models().push_back(tt)
    board.Add(fp)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    pcbnew.SaveBoard(str(args.out), board)
    print(f"wrote {args.out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--prepare", action="store_true", help="only copy the demoboard for the VRML export")
    ap.add_argument("--pcb", type=Path, default=ROOT / "rpi-pmod-adapter.kicad_pcb")
    ap.add_argument("--out", type=Path, default=WORK / "rpi-pmod-adapter.kicad_pcb")
    args = ap.parse_args()
    return prepare() if args.prepare else assemble(args)


if __name__ == "__main__":
    sys.exit(main())
