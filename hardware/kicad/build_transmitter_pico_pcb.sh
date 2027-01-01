#!/bin/bash
# Builds the board of the transmitter unit from its schematic and checks it.
#
#   ./build_transmitter_pico_pcb.sh
#
# Needs KiCad 10 and, for the signal tracks, Java 17 and Freerouting 1.9.0 as tools/freerouting-1.9.0.jar
# (https://github.com/freerouting/freerouting/releases/tag/v1.9.0; the file is not part of this repository).
# Without the jar the router of router.py lays the tracks, which it does less well. Freerouting looks on the
# network for a newer version when it starts. A run takes a few minutes: the generator tries several settings
# of Freerouting until every net is connected.
set -e
cd "$(dirname "$0")"
KICAD=${KICAD:-/Applications/KiCad/KiCad.app/Contents}
CLI=$KICAD/MacOS/kicad-cli
PY=$KICAD/Frameworks/Python.framework/Versions/Current/bin/python3
P=hambird-transmitter-pico/hambird-transmitter-pico
WORK=tools/work
JAR=$PWD/tools/freerouting-1.9.0.jar
mkdir -p $WORK
[ -f "$JAR" ] || { echo "tools/freerouting-1.9.0.jar is missing: the router of router.py lays the tracks"; JAR=; }

"$CLI" sch export netlist --format kicadxml -o $WORK/net.xml $P.kicad_sch > /dev/null
# PYTHONHASHSEED: the router here walks sets, a fixed seed gives the same board on every run
PYTHONHASHSEED=3 HAMBIRD_FREEROUTING=$JAR HAMBIRD_FREEROUTING_DIR=$WORK "$PY" gen_transmitter_pico_pcb.py $WORK/net.xml hambird-logo-silk.json 2>&1 \
    | grep -v "wxApp\|Fontconfig\|^run \|taken up"
"$CLI" pcb drc --refill-zones --save-board --schematic-parity --severity-all -o $WORK/drc.rpt $P.kicad_pcb 2>&1 | grep Found
grep -o "^\[[a-z_]*\]" $WORK/drc.rpt | sort | uniq -c
