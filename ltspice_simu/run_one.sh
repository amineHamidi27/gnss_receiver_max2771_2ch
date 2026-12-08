#!/bin/bash
# usage: ./run_one.sh sim1_rf_ch1_L1.asc
# LTspice XVII sous Wine : 1) -netlist exporte la netlist du schema (.net) ; 2) -b simule cette netlist.
# (le -b direct sur .asc a fonctionne au debut mais se bloque parfois sous Wine ; cette methode est fiable.)
cd "$(dirname "$0")"
LT="$HOME/.wine/drive_c/Program Files/LTC/LTspiceXVII/XVIIx86.exe"
b="${1%.asc}"
timeout 60 wine "$LT" -netlist "$b.asc" >/dev/null 2>&1
timeout 900 wine "$LT" -b "$b.net" 2>&1 | grep -v setupapi
