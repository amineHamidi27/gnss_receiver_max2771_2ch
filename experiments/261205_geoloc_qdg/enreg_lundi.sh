#!/bin/bash
# Capture Iridium (CH1, antenne Iridium) + GPS L1 (CH2, antenne L1) pour l'étape C, puis vérifications.
#   experiments/261205_geoloc_qdg/enreg_lundi.sh [DUREE_s=600]
# - reconfigure les MAX2771 à chaque fois (-c elise_IRIDIUM_24MHz.conf) ; n'écrit JAMAIS l'EEPROM
# - RAW8 (les 2 voies dans 1 octet) : 24 Mo/s -> 600 s = 14,4 Go
# - télécharge les TLE Iridium NEXT du jour (Celestrak)
# - vérifie : GPS sur CH2 (position de référence + heure exacte), salves Iridium sur CH1 (les 2 sens)
set -e
cd "$(dirname "$0")/../.."
E=experiments/261205_geoloc_qdg
P=third_party/PocketSDR-master/PocketSDR/bin
CONF=software/configs/pocketsdr/elise_IRIDIUM_24MHz.conf
T=${1:-600}
D=${OUT:-data/exp_$(date -u +%y%m%d)_iridium}    # OUT=... pour choisir le dossier
PY=$E/.venv/bin/python
mkdir -p "$D"
[ -e "$D/if_raw8.bin" ] && { echo "$D/if_raw8.bin existe déjà : renomme-le ou supprime-le d'abord"; exit 1; }

echo "== 1. carte"
lsusb | grep -q "04b4:1004" || { echo "carte non vue (lsusb 04b4:1004) : brancher, fermer l'appli EliseSDR"; exit 1; }
echo "== 2. disque"
NEED=$(( T * 24 * 11 / 10 ))                  # Mo, +10 %
FREE=$(df -m --output=avail "$D" | tail -1)
[ "$FREE" -gt "$NEED" ] || { echo "pas assez de place : $FREE Mo libres, $NEED Mo nécessaires"; exit 1; }
echo "   $FREE Mo libres, $NEED Mo nécessaires"
echo "== 3. horloge du PC (l'heure exacte viendra du GPS de CH2)"
timedatectl show -p NTPSynchronized 2>/dev/null || true
echo "== 4. TLE du jour"
TLE=$E/tle/iridium-NEXT_$(date -u +%y%m%d).tle
if [ ! -s "$TLE" ]; then
    curl -sS -m 60 -o "$TLE" "https://celestrak.org/NORAD/elements/gp.php?GROUP=iridium-NEXT&FORMAT=tle" \
        && echo "   $(grep -c '^1 ' "$TLE") satellites -> $TLE" \
        || echo "   ÉCHEC du téléchargement (pas d'internet ?) : le refaire le jour même avant de traiter"
fi

echo "== 5. capture de $T s (CH1 Iridium 1621,25 MHz, CH2 GPS L1 1575,42 MHz)"
date -u +"%Y/%m/%d %H:%M:%S.%N" | cut -c1-23 > "$D/t_debut_utc.txt"
$P/pocket_dump -t "$T" -r -q -c "$CONF" "$D/if_raw8.bin"
ls -l "$D/if_raw8.bin"
cp "$CONF" "$D/"

echo "== 6. GPS sur CH2 (90 premières secondes) : position de référence + heure exacte"
timeout 300 $P/pocket_trk -fmt RAW8 -f 24 -fo 1621.25,1575.42 -IQ 2,2 \
    -sig L1CA -prn 1-32 -rfch 2 -log "$D/gps_ch2.log" "$D/if_raw8.bin" > "$D/gps_ch2.out" 2>&1 || true
$PY $E/ref_gps.py "$D/gps_ch2.log" "$D" || echo "   pas de fix GPS sur CH2 : vérifier l'antenne L1 (heure = horloge du PC)"

echo "== 7. salves Iridium sur CH1 (30 premières secondes, les 2 sens du spectre)"
CK=$D/check30
$PY $E/iri_extract.py "$D/if_raw8.bin" "$CK" --dur 31 | tail -1
for S in P M; do
    $PY $E/iri_bursts.py "$CK/ra_$S.npy" "$CK/ra_meta.json" "$CK/b_$S.npz" | sed "s|^|   sens $S : |"
done
$PY - "$CK" <<'EOF'
import sys, numpy as np
d = sys.argv[1]
for s in "PM":
    z = np.load(f"{d}/b_{s}.npz")
    pk = 10 * np.log10(np.maximum(z["peak"], 1e-9))
    print(f"   sens {s} : {np.sum(pk > 20)} salves à plus de 20 dB (le bon sens en a beaucoup plus ; le 06/12 : sens P)")
EOF
rm -rf "$CK"
echo "== fini. Traitement complet : voir $E/README.md (« Lundi : traitement »)"
