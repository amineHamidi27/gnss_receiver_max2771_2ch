#!/bin/bash
# Traitement complet de l'étape C sur une capture faite par enreg_lundi.sh.
#   experiments/261205_geoloc_qdg/traiter.sh data/exp_AAMMJJ_iridium [TLE]
# 1. extraction du canal ring alert (125 kéch/s), les 2 sens du spectre
# 2. compression (salves) + QDG et 2 étapes dans les 2 sens ; le bon sens = celui où les FOA collent
# 3. courbe d'erreur contre bruit ajouté, dans le bon sens
# Référence : ref_gps_llh.npy (GPS de CH2, privé) ; seules les erreurs sont affichées.
set -e
cd "$(dirname "$0")/../.."
E=experiments/261205_geoloc_qdg
PY=$E/.venv/bin/python
D=${1:?usage : traiter.sh data/exp_AAMMJJ_iridium [TLE]}
TLE=${2:-$(ls -t $E/tle/iridium-NEXT_*.tle | head -1)}
echo "TLE : $TLE"
[ -f "$D/ref_gps_llh.npy" ] || { echo "pas de $D/ref_gps_llh.npy (GPS de CH2) : lancer ref_gps.py d'abord"; exit 1; }
O=$D/qdg; mkdir -p "$O"
[ -f "$O/ra_M.npy" ] || $PY $E/iri_extract.py "$D/if_raw8.bin" "$O"
for S in P M; do
    $PY $E/iri_bursts.py "$O/ra_$S.npy" "$O/ra_meta.json" "$O/b_$S.npz"
    echo "== sens $S"
    $PY $E/iri_solve.py "$O/b_$S.npz" "$TLE" --ref-npy "$D/ref_gps_llh.npy" --save "$O/fix_$S.txt" | tee "$O/solve_$S.txt"
done
# bon sens : part des salves (2 étapes) dont la FOA colle à un satellite au point trouvé, avec un
# décalage b plausible (TCXO ~ +-100 ppb = +-160 Hz ; le 06/12, le mauvais sens donnait b = +1258 Hz)
S=$($PY - "$O" <<'EOF'
import re, sys
q = {}
for s in "PM":
    m = re.search(r"2-step\s*:\s*b\s*([+-]?\d+) Hz, quality\s+([\d.]+)", open(f"{sys.argv[1]}/solve_{s}.txt").read())
    q[s] = float(m.group(2)) if m and abs(float(m.group(1))) < 500 else 0.0
print(max(q, key=q.get))
EOF
)
echo "== bon sens du spectre : $S"
[ -n "$NOCURVE" ] && exit 0
$PY $E/courbe_bruit.py "$O/ra_$S.npy" "$O/ra_meta.json" "$TLE" "$O/courbe" --ref-npy "$D/ref_gps_llh.npy"
echo "fini : $O/courbe.png, $O/courbe.csv"
