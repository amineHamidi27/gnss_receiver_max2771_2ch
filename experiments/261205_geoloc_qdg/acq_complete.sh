#!/bin/bash
# Enregistrement + traitement complet + I/Q à la corbeille, d'un seul coup.
#   experiments/261205_geoloc_qdg/acq_complete.sh [DUREE_s=600] [DOSSIER=data/exp_AAMMJJ_HHMM_iridium]
# 1. enreg_lundi.sh : capture RAW8 + vérifications (GPS CH2, salves Iridium CH1)
# 2. traiter.sh     : QDG + 2 étapes dans les 2 sens + courbe d'erreur contre bruit ajouté
# 3. SEULEMENT si 1 et 2 ont réussi : les I/Q (if_raw8.bin et les flux 125 kéch/s ra_P/ra_M.npy) vont à la
#    corbeille (gio trash, récupérables tant que la corbeille n'est pas vidée). On garde : salves compressées
#    (b_*.npz), résultats (solve_*.txt, fix_*.txt), courbe (png/csv), log GPS, référence, .tag, conf.
set -e
cd "$(dirname "$0")/../.."
E=experiments/261205_geoloc_qdg
T=${1:-600}
export OUT=${2:-data/exp_$(date -u +%y%m%d_%H%M)_iridium}
echo "### capture de $T s dans $OUT"
$E/enreg_lundi.sh "$T"
[ -f "$OUT/ref_gps_llh.npy" ] || { echo "pas de fix GPS sur CH2 : traitement impossible, I/Q GARDÉS"; exit 1; }
echo "### traitement"
$E/traiter.sh "$OUT" "$(ls -t $E/tle/iridium-NEXT_*.tle | head -1)"
[ -f "$OUT/qdg/courbe.png" ] || { echo "traitement incomplet : I/Q GARDÉS"; exit 1; }
echo "### I/Q à la corbeille"
for f in "$OUT/if_raw8.bin" "$OUT/qdg/ra_P.npy" "$OUT/qdg/ra_M.npy"; do
    [ -f "$f" ] && gio trash "$f" && echo "   corbeille : $f"
done
du -sh "$OUT"
echo "### fini : résultats dans $OUT/qdg/ (solve_P.txt, solve_M.txt, courbe.png)"
