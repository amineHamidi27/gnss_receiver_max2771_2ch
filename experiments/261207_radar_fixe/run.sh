#!/bin/bash
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Radar passif GNSS sur cible fixe : capture des deux voies L1 (conf radar_L1L1_12MHz, MAX2771 reconfiguré à
# chaque fois, jamais d'écriture EEPROM), traitement radar_fixe.py, puis I/Q brutes à la corbeille.
# Fermer l'application avant (elle tient la carte) ; son dernier log sert pour l'azimut / élévation des satellites.
# Usage : run.sh DISTANCE_M AZIMUT_CIBLE_DEG [DUREE_S=90] [REF=ch1|ch2]
#   REF : voie dont l'antenne regarde le ciel (référence) ; l'autre voie regarde la cible (surveillance).
set -euo pipefail
[ $# -ge 2 ] || { echo "usage: $0 DISTANCE_M AZIMUT_DEG [DUREE_S] [REF=ch1|ch2]"; exit 1; }
D=$(cd "$(dirname "$0")" && pwd); R=$D/../..
DUR=${3:-90}
REF=${4:-ch1}
case $REF in ch1) SURV=ch2 ;; ch2) SURV=ch1 ;; *) echo "REF = ch1 ou ch2"; exit 1 ;; esac
OUT=$R/data/exp_261207_radar_fixe; mkdir -p "$OUT"
PD=$R/third_party/PocketSDR-master/PocketSDR/bin/pocket_dump
FREE_GB=$(df -BG --output=avail "$OUT" | tail -1 | tr -dc 0-9)
NEED_GB=$(( DUR * 48 / 1000 + 2 ))                 # 12 MS/s x 2 octets x 2 voies = 48 Mo/s, plus marge
[ "$FREE_GB" -ge "$NEED_GB" ] || { echo "espace disque : ${FREE_GB} Go libres, ${NEED_GB} Go nécessaires"; exit 1; }
LOG=$(ls -t ~/EliseSDR/elisesdr_*.log | head -1)
AGE_MIN=$(( ( $(date +%s) - $(stat -c %Y "$LOG") ) / 60 ))
[ "$AGE_MIN" -le 240 ] || echo "ATTENTION : le log de l'application date de $AGE_MIN min (éphémérides de plus de 4 h : relancer l'appli)"
echo "log satellites : $LOG"
# az / él des satellites : éphémérides GPS diffusées (RTCM 1019 du .rtcm3 de l'appli -> RINEX nav), valables quel
# que soit l'âge du log ; repli sur les lignes $SAT du log si la conversion échoue
NAV=$OUT/nav.rnx; RTCM=${LOG%.log}.rtcm3; NAVOPT=()
if [ -f "$RTCM" ] && convbin -r rtcm3 -n "$NAV" -o /dev/null "$RTCM" >/dev/null 2>&1 && grep -q "^G" "$NAV"; then
    NAVOPT=(--nav "$NAV")
else
    echo "ATTENTION : pas d'éphémérides dans $RTCM : az / él tirés des lignes \$SAT du log"
fi
"$PD" -t "$DUR" -c "$D/radar_L1L1_12MHz.conf" "$OUT/ch1.bin" "$OUT/ch2.bin"
echo "référence (ciel) : $REF, surveillance (cible) : $SURV"
python3 "$D/radar_fixe.py" "$OUT/$REF.bin" "$OUT/$SURV.bin" --dist "$1" --az-tgt "$2" --satlog "$LOG" "${NAVOPT[@]}" \
    --dur $((DUR - 5)) --png "$OUT/radar_fixe" --save "$OUT/radar_fixe.npz" | tee "$OUT/radar_fixe.txt"
# carte (fichier HTML local : contient la position du récepteur, ne pas le diffuser)
python3 "$D/carte_radar.py" "$OUT/radar_fixe.npz" --log "$LOG" --out "$OUT/carte_radar.html" | tee -a "$OUT/radar_fixe.txt"
# I/Q brutes à la corbeille seulement si au moins deux satellites étaient testables (sinon on les garde pour
# refaire le traitement : log manquant, azimut à corriger...)
NT=$(grep -c "TESTABLE$" "$OUT/radar_fixe.txt" || true)
if [ "$NT" -ge 2 ]; then
    gio trash "$OUT/ch1.bin" "$OUT/ch2.bin"
    echo "I/Q brutes mises à la corbeille ; résultat : $OUT/radar_fixe.txt, .png et carte_radar.html"
else
    echo "seulement $NT satellite(s) testable(s) : I/Q brutes GARDÉES dans $OUT (à retraiter ou supprimer)"
fi
