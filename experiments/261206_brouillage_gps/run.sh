#!/bin/bash
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# GPS jamming test, digital (no radio emission): does Iridium keep the TCXO on time while GPS is jammed?
#   1. capture T s, CH1 Iridium + CH2 GNSS L1 (elise_IRIDIUM_24MHz.conf, reconfigured, EEPROM untouched)
#   2. Iridium ring-alert bursts of CH1 (iri_extract + iri_bursts)
#   3. pocket_trk on the clean capture (truth: TCXO error, position)
#   4. GNU Radio adds a swept-CW jammer to CH2 between T0 and T1 s (J/N steps), in place
#   5. pocket_trk on the jammed capture
#   6. jam_iridium.py: GNSS availability, TCXO error free-running vs Iridium-disciplined
#   7. the I/Q goes to the trash (results kept)
# Usage (from the repository root, app closed): experiments/261206_brouillage_gps/run.sh [T=600] [T0=240] [T1=480]
set -e
T=${1:-600}; T0=${2:-240}; T1=${3:-480}
P=third_party/PocketSDR-master/PocketSDR/bin
CONF=software/configs/pocketsdr/elise_IRIDIUM_24MHz.conf
E=experiments/261205_geoloc_qdg; J=experiments/261206_brouillage_gps
PY=$E/.venv/bin/python
D=${OUT:-data/exp_$(date +%y%m%d_%H%M)_brouillage}
mkdir -p "$D"
FREE=$(df --output=avail -B1G . | tail -1)
NEED=$(( T * 24 / 1000 + T * 24 / 1000 * (T1 - T0) / T + 3 ))
[ "$FREE" -ge "$NEED" ] || { echo "not enough disk: ${FREE} GB free, ${NEED} GB needed"; exit 1; }
cat > "$D/trk.opt" <<EOF
el_mask = 5
EOF
TRK="$P/pocket_trk -fmt RAW8 -f 24 -fo 1621.25,1575.42 -IQ 2,2 -opt $D/trk.opt -sig L1CA -prn 1-32 -rfch 2 -sig E1B -prn 1-36 -rfch 2"

if [ -f "$D/if_raw8.bin" ] && [ "$(stat -c %s "$D/if_raw8.bin")" -ge $(( (T - 1) * 24000000 )) ] && [ -f "$D/if_raw8.bin.tag" ]; then
    echo "== 1. capture already there, resumed: $D"      # OUT=dir run.sh: restart the processing
    [ -f "$D/brouillage.txt" ] && { echo "capture already jammed (brouillage.txt): start again from a new capture"; exit 1; }
else
    echo "== 1. capture $T s -> $D"
    $P/pocket_dump -t "$T" -r -q -c "$CONF" "$D/if_raw8.bin"
fi
ls -l "$D/if_raw8.bin"
# 2, 3 and 4a only read the capture: run in parallel (12 cores); 4b writes it, after the clean GNSS
step2() {
    while pgrep -f "iri_extract.py $D/if_raw8.bin" > /dev/null; do sleep 2; done   # extraction of an interrupted run
    [ -f "$D/ch1/b_P.npz" ] && return 0
    [ -f "$D/ch1/ra_meta.json" ] || $PY $E/iri_extract.py "$D/if_raw8.bin" "$D/ch1" --ch 1 | tail -1
    $PY $E/iri_bursts.py "$D/ch1/ra_P.npy" "$D/ch1/ra_meta.json" "$D/ch1/b_P.npz" | tail -1
    rm -f "$D/ch1/ra_P.npy" "$D/ch1/ra_M.npy"
}
echo "== 2. Iridium ring-alert bursts (CH1) | 3. GNSS on the clean capture | 4a. GNU Radio jammer segment ($T0-$T1 s)"
step2 > "$D/step2.out" 2>&1 & P2=$!
$TRK -log "$D/gnss_clean.log" "$D/if_raw8.bin" > "$D/gnss_clean.out" 2>&1 & P3=$!
/usr/bin/python3 $J/jam_gr.py "$D/if_raw8.bin" --t0 "$T0" --t1 "$T1" > "$D/jam.out" 2>&1 & P4=$!
wait $P3 || true; echo "   3. clean GNSS: $(grep -c '^\$POS' "$D/gnss_clean.log") fixes"
wait $P4 || { cat "$D/jam.out"; exit 1; }; echo "   4a. segment written"
echo "== 4b. jammed segment copied into the capture"
/usr/bin/python3 $J/jam_gr.py "$D/if_raw8.bin" --t0 "$T0" --t1 "$T1" --apply
echo "== 5. GNSS on the jammed capture"
$TRK -log "$D/gnss_jam.log" "$D/if_raw8.bin" > "$D/gnss_jam.out" 2>&1 || true
echo "   $(grep -c '^\$POS' "$D/gnss_jam.log") fixes"
wait $P2 || { cat "$D/step2.out"; exit 1; }; cat "$D/step2.out"
echo "== 6. analysis"
TLE=$E/tle/iridium-supgp_261206.tle
[ -f "$HOME/EliseSDR/iridium/iridium-supgp.tle" ] && TLE=$HOME/EliseSDR/iridium/iridium-supgp.tle
$PY $J/jam_iridium.py "$D" --tle "$TLE" --t0 "$T0" --t1 "$T1" --save "$D/brouillage"
echo "== 7. I/Q to the trash"
gio trash "$D/if_raw8.bin" "$D/if_raw8.bin.tag" 2>/dev/null || true
du -sh "$D"
