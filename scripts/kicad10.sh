#!/bin/sh
# Run KiCad 10's command line against this project, in KiCad's own Docker
# image, so the schematic is checked by the KiCad that wrote the format.
#
#   scripts/kicad10.sh schematic      write rpi-pmod-adapter.kicad_sch from
#                                     scripts/pinmap.py (scripts/make_schematic.py)
#   scripts/kicad10.sh check          ERC, the netlist checked against the
#                                     pin map, the pin map against the
#                                     docs, and the crossings page against
#                                     the pin map; reports into tmp/; fails
#                                     if any of them does
#   scripts/kicad10.sh images         the schematic as SVG, into images/
#   scripts/kicad10.sh pcb            write rpi-pmod-adapter.kicad_pcb from
#                                     the schematic's netlist and routes.json
#                                     (scripts/make_pcb.py); tmp/pads.json too
#   scripts/kicad10.sh route [args]   write tmp/pads.json afresh, solve
#                                     routes.json from it with CP-SAT
#                                     (scripts/route_pcb.py, on the host;
#                                     --seconds N for the improvement search),
#                                     then run pcb again
#   scripts/kicad10.sh pcb-check      DRC with schematic parity, then
#                                     scripts/check_pcb.py; reports into tmp/
#   scripts/kicad10.sh pcb-images     3D renders top, bottom, iso and side-on,
#                                     into images/
#   scripts/kicad10.sh assembly       3D renders of the board on a simplified
#                                     Pi 4B and Arty A7, into images/
#   scripts/kicad10.sh assembly-tt    3D renders of the board on a simplified
#                                     Pi 4B, its plugs in the real Tiny
#                                     Tapeout demoboard (fetched into tmp/),
#                                     into images/
#   scripts/kicad10.sh gerbers        Gerbers, Excellon drill files, bom.csv and
#                                     positions.csv for a board house, into
#                                     tmp/gerbers/
#   scripts/kicad10.sh crossings [args]  docs/crossings.md and its diagrams
#                                     (scripts/crossings.py, on the host;
#                                     --check to compare, --solve to
#                                     minimise every case afresh)
#   scripts/kicad10.sh py <script>    a script under KiCad's Python
#   scripts/kicad10.sh -- <args...>   any kicad-cli invocation
#
# Everything runs as the calling user so the files it writes are yours.
set -eu
cd "$(dirname "$0")/.."
IMAGE=kicad/kicad:10.0-full
SCH=rpi-pmod-adapter.kicad_sch
PCB=rpi-pmod-adapter.kicad_pcb
#: The front silk carries the text variable ${GIT_DESCRIBE}; every
#: export of the board resolves it from git on the host (scripts/
#: describe.py: git describe, -dirty if anything but images/ is modified).
DESCRIBE="GIT_DESCRIBE=$(uv run --no-project python -I scripts/describe.py)"
#: The image ships KiCad's libraries but no user configuration, so
#: kicad-cli would report every library as missing.  The container's home
#: is tmp/kicad-home, seeded with the default global library tables.
run() {
    mkdir -p tmp/kicad-home/.config/kicad/10.0
    docker run --rm -u "$(id -u):$(id -g)" -e HOME=/work/tmp/kicad-home \
        -v "$PWD":/work -w /work "$IMAGE" sh -c \
        'cp -n /usr/share/kicad/template/sym-lib-table \
               /usr/share/kicad/template/fp-lib-table \
               "$HOME/.config/kicad/10.0/" && exec "$@"' sh "$@"
}
mkdir -p tmp images
case "${1:-}" in
  schematic)
    run python3 scripts/make_schematic.py
    ;;
  check)
    status=0
    run kicad-cli sch erc --severity-all --exit-code-violations \
        -o tmp/erc.txt "$SCH" || { status=$?; echo "ERC reported violations: see tmp/erc.txt"; }
    run kicad-cli sch export netlist --format kicadsexpr -o tmp/netlist.net "$SCH"
    run python3 scripts/check_schematic.py tmp/netlist.net || status=$?
    # The docs check needs no KiCad: the host's Python, since uv is not in the image.
    uv run --no-project python -I scripts/check_pinmap_docs.py || status=$?
    uv run --no-project --with 'ortools==9.15.6755' python -I scripts/crossings.py --check || status=$?
    exit $status
    ;;
  images)
    run kicad-cli sch export svg -o tmp/svg "$SCH"
    mv tmp/svg/rpi-pmod-adapter.svg images/schematic.svg
    rmdir tmp/svg
    ;;
  pcb)
    run kicad-cli sch export netlist --format kicadsexpr -o tmp/netlist.net "$SCH"
    run python3 scripts/make_pcb.py
    ;;
  route)
    shift
    # The pads and the silk as the placement has them now, whatever
    # routes.json holds: the routes are about to be replaced.
    run kicad-cli sch export netlist --format kicadsexpr -o tmp/netlist.net "$SCH"
    run python3 scripts/make_pcb.py --pads-only
    uv run --no-project --with 'ortools==9.15.6755' python -I scripts/route_pcb.py "$@"
    run python3 scripts/make_pcb.py
    ;;
  crossings)
    shift
    uv run --no-project --with 'ortools==9.15.6755' python -I scripts/crossings.py "$@"
    ;;
  gerbers)
    # The nine layers a two-layer board is made from, then the drills,
    # plated and unplated apart, with a Gerber X2 map of each.  The
    # front silk's ${GIT_DESCRIBE} resolved as for the DRC and the renders.
    rm -rf tmp/gerbers
    run kicad-cli pcb export gerbers -D "$DESCRIBE" \
        -l F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts \
        -o tmp/gerbers/ "$PCB"
    run kicad-cli pcb export drill --excellon-separate-th --generate-map --map-format gerberx2 \
        -o tmp/gerbers/ "$PCB"
    # The parts list and the placement list, for an assembly service.
    run python3 scripts/make_fab.py
    ;;
  pcb-check)
    # DRC's exit code is not used: the unrouted connections count as
    # violations, and check_pcb.py reads the report and judges it.
    run kicad-cli sch export netlist --format kicadsexpr -o tmp/netlist.net "$SCH"
    run kicad-cli pcb drc --severity-all --schematic-parity -D "$DESCRIBE" -o tmp/drc.txt "$PCB"
    cp "${PCB%.kicad_pcb}.kicad_pro" tmp/regen.kicad_pro
    run python3 scripts/make_pcb.py --out tmp/regen.kicad_pcb
    uv run --no-project python -I scripts/check_pcb.py
    ;;
  pcb-images)
    # The top with the plug edge up, the way its silk reads.
    run kicad-cli pcb render --side top --rotate 0,0,180 -w 1600 -h 900 --quality high -D "$DESCRIBE" \
        --floor --background opaque -o images/pcb-top.png "$PCB"
    run kicad-cli pcb render --side bottom -w 1600 -h 900 --quality high -D "$DESCRIBE" \
        --floor --background opaque -o images/pcb-bottom.png "$PCB"
    run kicad-cli pcb render --rotate -35,0,30 --perspective -w 1600 -h 900 -D "$DESCRIBE" \
        --quality high --floor --background opaque -o images/pcb-iso.png "$PCB"
    # Side-on is looking along the header, plug edge nearest: it shows
    # the plugs under the board and the parts on top.
    run kicad-cli pcb render --rotate -90,0,0 -w 1600 -h 900 --quality high -D "$DESCRIBE" \
        --floor --background opaque -o images/pcb-side.png "$PCB"
    ;;
  assembly)
    # The board on a simplified Pi 4B and Arty A7: the models from the
    # host's CadQuery, the copy of the board from pcbnew, the renders.
    uv run --no-project --with 'cadquery==2.8.0' python -I scripts/make_models.py
    run python3 scripts/render_assembly.py
    A=tmp/assembly/rpi-pmod-adapter.kicad_pcb
    # No floor: KiCad lays it at the board's underside, and the Pi and
    # the Arty are below that.
    run kicad-cli pcb render --rotate -35,0,30 --perspective --zoom 0.6 -w 1600 -h 1000 \
        --quality high --background opaque -D "$DESCRIBE" -o images/assembly-iso.png "$A"
    run kicad-cli pcb render --side top --zoom 0.38 -w 1600 -h 1000 --quality high \
        --background opaque -D "$DESCRIBE" -o images/assembly-top.png "$A"
    # Along the header from the pin-1 end: the Pi, the adapter and the
    # Arty stacked, plugs into hosts.
    run kicad-cli pcb render --rotate -90,0,-90 --zoom 0.75 -w 1600 -h 600 --quality high \
        --background opaque -D "$DESCRIBE" -o images/assembly-end.png "$A"
    # From over the Arty, looking back at the plugs going into its hosts.
    run kicad-cli pcb render --rotate -50,0,180 --perspective --zoom 0.8 -w 1600 -h 900 \
        --quality high --background opaque -D "$DESCRIBE" -o images/assembly-plugs.png "$A"
    ;;
  assembly-tt)
    # The board on a simplified Pi 4B with its plugs in the Tiny Tapeout
    # demoboard: the demoboard's KiCad files fetched at a pinned commit,
    # exported as VRML (which keeps its silk) and hung on the copy of
    # the board as a model.
    uv run --no-project python -I scripts/fetch_tt_demo.py
    uv run --no-project --with 'cadquery==2.8.0' python -I scripts/make_models.py
    run python3 scripts/render_assembly_tt.py --prepare
    # In tenths of an inch, the unit KiCad reads a VRML model in, from
    # the demoboard file's own origin.
    run kicad-cli pcb export vrml --units tenths --user-origin 0x0mm --force \
        -o tmp/assembly-tt/tt-demo.wrl tmp/assembly-tt/demo/tinytapeout-demo.kicad_pcb
    run python3 scripts/render_assembly_tt.py
    A=tmp/assembly-tt/rpi-pmod-adapter.kicad_pcb
    # No floor, as for the Arty.  The pivot is moved off the adapter's
    # middle so the three boards are in the frame.
    # From over the Pi, the demoboard's silk the right way up.
    run kicad-cli pcb render --rotate -40,0,160 --perspective --zoom 0.42 --pivot 0,1.2,0 \
        -w 2000 -h 1400 --quality high --background opaque -D "$DESCRIBE" \
        -o images/assembly-tt-iso.png "$A"
    # From above, turned half a turn so the demoboard's silk reads.
    run kicad-cli pcb render --rotate 0,0,180 --zoom 0.36 --pivot 0,-2.4,0 \
        -w 2000 -h 2000 --quality high --background opaque -D "$DESCRIBE" \
        -o images/assembly-tt-top.png "$A"
    # From over the demoboard, the adapter's silk the right way up: the
    # plugs in the demoboard's hosts.
    run kicad-cli pcb render --rotate -50,0,-25 --perspective --zoom 0.75 --pivot 0,-1.5,0 \
        -w 2000 -h 1320 --quality high --background opaque -D "$DESCRIBE" \
        -o images/assembly-tt-plugs.png "$A"
    ;;
  py)
    shift
    run python3 "$@"
    ;;
  --)
    shift
    run kicad-cli "$@"
    ;;
  *)
    sed -n '2,/^set -eu/{/^#/p}' "$0"
    exit 2
    ;;
esac
