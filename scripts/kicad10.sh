#!/bin/sh
# Run KiCad 10's command line against this project, in KiCad's own Docker
# image, so the schematic is checked by the KiCad that wrote the format.
#
#   scripts/kicad10.sh schematic      write rpi-pmod-adapter.kicad_sch from
#                                     scripts/pinmap.py (scripts/make_schematic.py)
#   scripts/kicad10.sh check          ERC, the netlist checked against the
#                                     pin map, and the pin map against the
#                                     docs; reports into tmp/; fails if any
#                                     of them does
#   scripts/kicad10.sh images         the schematic as SVG, into images/
#   scripts/kicad10.sh pcb            write rpi-pmod-adapter.kicad_pcb from
#                                     the schematic's netlist (scripts/make_pcb.py)
#   scripts/kicad10.sh pcb-check      DRC with schematic parity, then
#                                     scripts/check_pcb.py; reports into tmp/
#   scripts/kicad10.sh pcb-images     3D renders top, bottom, iso and side-on,
#                                     into images/
#   scripts/kicad10.sh py <script>    a script under KiCad's Python
#   scripts/kicad10.sh -- <args...>   any kicad-cli invocation
#
# Everything runs as the calling user so the files it writes are yours.
set -eu
cd "$(dirname "$0")/.."
IMAGE=kicad/kicad:10.0-full
SCH=rpi-pmod-adapter.kicad_sch
PCB=rpi-pmod-adapter.kicad_pcb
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
  pcb-check)
    # DRC's exit code is not used: the unrouted connections count as
    # violations, and check_pcb.py reads the report and judges it.
    run kicad-cli sch export netlist --format kicadsexpr -o tmp/netlist.net "$SCH"
    run kicad-cli pcb drc --severity-all --schematic-parity -o tmp/drc.txt "$PCB"
    cp "${PCB%.kicad_pcb}.kicad_pro" tmp/regen.kicad_pro
    run python3 scripts/make_pcb.py --out tmp/regen.kicad_pcb
    uv run --no-project python -I scripts/check_pcb.py
    ;;
  pcb-images)
    for side in top bottom; do
      run kicad-cli pcb render --side "$side" -w 1600 -h 900 --quality high \
          --floor --background opaque -o "images/pcb-$side.png" "$PCB"
    done
    run kicad-cli pcb render --rotate -35,0,30 --perspective -w 1600 -h 900 \
        --quality high --floor --background opaque -o images/pcb-iso.png "$PCB"
    # Side-on is looking along the header, plug edge nearest: it shows
    # the plugs under the board and the parts on top.
    run kicad-cli pcb render --rotate -90,0,0 -w 1600 -h 900 --quality high \
        --floor --background opaque -o images/pcb-side.png "$PCB"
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
    sed -n 2,19p "$0"
    exit 2
    ;;
esac
