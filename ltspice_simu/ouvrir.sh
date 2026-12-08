#!/bin/bash
# Ouvre un schema dans l'interface graphique de LTspice (Wine).  Usage : ./ouvrir.sh sim2_rf_ch2_L2L5.asc
cd "$(dirname "$0")"
wine "$HOME/.wine/drive_c/Program Files/LTC/LTspiceXVII/XVIIx86.exe" "$(pwd)/${1:-sim1_rf_ch1_L1.asc}" >/dev/null 2>&1 &
