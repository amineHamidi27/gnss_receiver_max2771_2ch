#!/bin/bash
# Test de faisabilité de l'interférométrie à 2 antennes (PDOA) sur Iridium.
#   experiments/261205_geoloc_qdg/pdoa_test.sh [DUREE_s=120]
# Antenne 1 sur CH1 (J1), antenne 2 sur CH2 (J4), les deux vers le ciel, écart mesuré (noter écart et
# orientation dans le dossier). Fermer l'appli EliseSDR (elle occupe l'USB).
# - reconfigure les MAX2771 (-c elise_IRIDIUM2_24MHz.conf : les deux voies sur 1621,25 MHz) ; n'écrit JAMAIS l'EEPROM
# - puis : extraction du canal ring alert sur CH1 et CH2, salves sur CH1, phase entre voies (pdoa_check.py)
# - les I/Q bruts partent à la corbeille si l'analyse a réussi (gio trash) ; KEEP_RA=1 garde le canal
#   ring alert extrait des 2 voies (1,2 Go pour 10 min) pour le solveur Doppler + phase
set -e
cd "$(dirname "$0")/../.."
E=experiments/261205_geoloc_qdg
P=third_party/PocketSDR-master/PocketSDR/bin
CONF=software/configs/pocketsdr/elise_IRIDIUM2_24MHz.conf
T=${1:-120}
D=${OUT:-data/exp_$(date -u +%y%m%d_%H%M)_pdoa}
PY=$E/.venv/bin/python
mkdir -p "$D"
lsusb | grep -q "04b4:1004" || { echo "carte non vue (lsusb 04b4:1004) : brancher, fermer l'appli EliseSDR"; exit 1; }
FREE=$(df -m --output=avail "$D" | tail -1); NEED=$(( T * 24 * 11 / 10 ))
[ "$FREE" -gt "$NEED" ] || { echo "pas assez de place : $FREE Mo libres, $NEED Mo nécessaires"; exit 1; }
echo "== capture $T s, CH1 et CH2 sur Iridium -> $D"
$P/pocket_dump -t "$T" -r -q -c "$CONF" "$D/if_raw8.bin"
cp "$CONF" "$D/"
echo "== extraction du canal ring alert (CH1 puis CH2)"
$PY $E/iri_extract.py "$D/if_raw8.bin" "$D/ch1" --ch 1 | tail -1
$PY $E/iri_extract.py "$D/if_raw8.bin" "$D/ch2" --ch 2 | tail -1
echo "== salves sur CH1"
$PY $E/iri_bursts.py "$D/ch1/ra_P.npy" "$D/ch1/ra_meta.json" "$D/ch1/b_P.npz"
echo "== phase entre voies"
$PY $E/pdoa_check.py "$D/ch1" "$D/ch2" "$D/pdoa"
echo "== I/Q à la corbeille (résultats gardés : pdoa.png, pdoa.csv, salves)"
if [ -n "$KEEP_RA" ]; then     # KEEP_RA=1 : garder le canal ring alert des 2 voies (125 kéch/s) pour le solveur
    gio trash "$D/if_raw8.bin" "$D/ch1/ra_M.npy" "$D/ch2/ra_M.npy"
else
    gio trash "$D/if_raw8.bin" "$D/ch1/ra_P.npy" "$D/ch1/ra_M.npy" "$D/ch2/ra_P.npy" "$D/ch2/ra_M.npy"
fi
du -sh "$D"
