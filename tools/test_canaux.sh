#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
# Test complet des 2 canaux : firmware, capture, spectre, test LNA de CH2.
#
#   ./tools/test_canaux.sh            # conf L1L2 (CH1 = L1, CH2 = L2)
#   ./tools/test_canaux.sh L1L5       # autre conf de software/configs/pocketsdr/
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PSDR="${PSDR:-$HOME/Desktop/PocketSDR-master/PocketSDR}"
DUMP="$PSDR/app/pocket_dump/pocket_dump"
CONF="$ROOT/software/configs/pocketsdr/pocket_board_${1:-L1L2}_24MHz.conf"
FW="$ROOT/firmware/fx2lp_max2771/build/my_fw.ihx"
OUT="$ROOT/data/raw/test_$(date +%y%m%d_%H%M%S)"
PY="$ROOT/software/signal_processing/python"

load_fw() {
    if lsusb | grep -q 04b4:8613; then cycfx2prog prg:"$FW" run | tail -1
    else cycfx2prog -id=04b4.1004 prg:"$FW" run | tail -1; fi
    sleep 3
}

capture() {
    timeout 30 "$DUMP" -t 3 -q -c "$CONF" "${OUT}_ch1.bin" "${OUT}_ch2.bin" 2>/dev/null
    stat -c %s "${OUT}_ch2.bin" 2>/dev/null || echo 0
}

echo "== 1. Carte"
lsusb | grep 04b4 || { echo "carte absente"; exit 1; }
lsusb | grep -q 04b4:8613 && load_fw

echo "== 2. Capture 3 s ($(basename "$CONF"))"
n=$(capture)
if [ "$n" = 0 ]; then
    echo "capture vide -> rechargement du firmware"
    load_fw
    n=$(capture)
fi
[ "$n" = 0 ] && { echo "toujours 0 octet : débrancher / rebrancher la carte"; exit 1; }
echo "$n octets par canal"
python3 -c "import usb.core; d=usb.core.find(idVendor=0x04b4,idProduct=0x1004); s=d.ctrl_transfer(0xC0,0x40,0,0,6); print('PLL verrouillée CH1 =', s[3], ' CH2 =', s[4])"

echo "== 3. Spectre"
python3 "$PY/check_spectrum.py" "${OUT}_ch1.bin" "${OUT}_ch2.bin" --png "${OUT}_spectre.png" | grep -E "==|déséq|raie|I:"

echo "== 4. Test LNA CH2"
python3 "$PY/lna_test.py" --ch 2

"$PSDR/app/pocket_conf/pocket_conf" "$CONF" >/dev/null 2>&1   # remet la conf normale
echo
echo "Spectre : ${OUT}_spectre.png   (supprimer les .bin quand ils ne servent plus : 140 Mo chacun)"
