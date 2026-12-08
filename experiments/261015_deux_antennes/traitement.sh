#!/bin/bash
# Expérience 2026-10-15 : deux antennes patch identiques côte à côte, CH1 = antenne A, CH2 = antenne B,
# les deux voies en L1 (pocket_board_L1L1_12MHz.conf), même TCXO. Base ENSMM (Centipede) en parallèle.
# Rejoue les captures IF dans pocket_trk, convertit en RINEX et lance les solutions RTKLIB.
# Usage : experiments/261015_deux_antennes/traitement.sh   (depuis la racine du dépôt)
set -e
cd "$(dirname "$0")/../.."
P=third_party/PocketSDR-master/PocketSDR/bin
E=${E:-data/exp_261015_2ant}
X=experiments/261015_deux_antennes
T0=$(cat $E/start_utc.txt)

# 1. Poursuite (les deux voies en parallèle)
for a in A B; do
  f=$E/ch1_A.bin; [ $a = B ] && f=$E/ch2_B.bin
  $P/pocket_trk -fmt INT8X2 -f 12 -sig L1CA -prn 1-32 -sig E1B -prn 1-36 \
    -opt software/configs/pocketsdr/pocket_trk_bw20.opt \
    -log $E/trk_$a.log -rtcm $E/rover_$a.rtcm3 $f > /dev/null 2>&1 &
done
wait

# 2. RINEX 3.04
for s in rover_A rover_B base; do
  $P/convbin -r rtcm3 -tr $T0 -v 3.04 -o $E/$s.obs -n $E/$s.nav $E/$s.rtcm3 > /dev/null 2>&1
done

# 3. Solutions RTKLIB (L1, GPS + Galileo, statique, sortie ECEF -e) ; avant (défaut), arrière (-b), combiné (-c)
C=$X/rnx2rtkp_l1.conf
B_ENSMM="4313726.959 452872.504 4661056.366"   # position ENSMM (RTCM 1005/1006)
NAV="$E/rover_A.nav $E/rover_B.nav $E/base.nav"
# 3a. A et B contre ENSMM
for a in A B; do
  rnx2rtkp -k $C -e    -r $B_ENSMM -o $E/${a}_ensmm_fwd.pos $E/rover_$a.obs $E/base.obs $NAV
  rnx2rtkp -k $C -e -b -r $B_ENSMM -o $E/${a}_ensmm_bwd.pos $E/rover_$a.obs $E/base.obs $NAV
  rnx2rtkp -k $C -e -c -r $B_ENSMM -o $E/${a}_ensmm_cmb.pos $E/rover_$a.obs $E/base.obs $NAV
done
# 3b. Ligne de base courte A -> B (même horloge) ; A placée à sa position combinée (moyenne des époques)
read XA YA ZA < <(awk '!/^%/ {x+=$3; y+=$4; z+=$5; n++} END {printf "%.4f %.4f %.4f\n", x/n, y/n, z/n}' $E/A_ensmm_cmb.pos)
echo "$XA $YA $ZA" > $E/A_ref_xyz.txt
rnx2rtkp -k $C -e    -r $XA $YA $ZA -o $E/AB_fwd.pos $E/rover_B.obs $E/rover_A.obs $NAV
rnx2rtkp -k $C -e -b -r $XA $YA $ZA -o $E/AB_bwd.pos $E/rover_B.obs $E/rover_A.obs $NAV
rnx2rtkp -k $C -e -c -r $XA $YA $ZA -o $E/AB_cmb.pos $E/rover_B.obs $E/rover_A.obs $NAV
# 3c. Positions simples de A (horloge du récepteur, pour le TCXO)
rnx2rtkp -k $C -p 0 -e -o $E/A_single.pos $E/rover_A.obs $NAV
echo fini
