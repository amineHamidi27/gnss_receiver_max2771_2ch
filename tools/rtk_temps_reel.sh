#!/bin/bash
# RTK temps réel sur PC :
#   pocket_trk (carte MAX2771) -> RTCM3 sur TCP :52001 -> rtkrcv
#   base NTRIP Centipede ENSMM -> str2str -> TCP :52002 -> rtkrcv (+ copie dans data/rtk_live)
#   rtkrcv -> solution sur TCP :52010 -> str2str -> data/rtk_live/rtk_*.pos
# Usage : tools/rtk_temps_reel.sh            (depuis la racine du dépôt)
# Console rtkrcv : status, satellite, observ, solution, stream, shutdown.
set -e
cd "$(dirname "$0")/.."
P=third_party/PocketSDR-master/PocketSDR/bin
D=data/rtk_live; T=$(date +%y%m%d_%H%M)
mkdir -p $D

# Rover : L1 C/A + Galileo E1B (le L2 de l'antenne CH2 empêche de fixer, on ne l'utilise pas)
$P/pocket_trk -c software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf \
    -opt software/configs/pocketsdr/pocket_trk_bw20.opt \
    -sig L1CA -prn 1-32 -sig E1B -prn 1-36 \
    -rtcm :52001 > $D/pocket_trk_$T.log 2>&1 &
TRK=$!
trap 'kill $TRK $BASE $REC 2>/dev/null' EXIT
sleep 3
kill -0 $TRK 2>/dev/null || { echo "pocket_trk s'est arrêté :"; tail -20 $D/pocket_trk_$T.log; exit 1; }

# Base : relais NTRIP -> TCP local, avec copie du RTCM pour le post-traitement
str2str -in ntrip://centipede:centipede@caster.centipede.fr:2101/ENSMM \
    -out tcpsvr://:52002 -out file://$D/base_$T.rtcm3 > $D/str2str_base_$T.log 2>&1 &
BASE=$!

# Enregistrement de la solution (se reconnecte tout seul quand rtkrcv ouvre le port 52010)
str2str -in tcpcli://localhost:52010 -out file://$D/rtk_$T.pos > $D/str2str_$T.log 2>&1 &
REC=$!

echo "pocket_trk : $D/pocket_trk_$T.log    solution : $D/rtk_$T.pos"
rtkrcv -s -o software/configs/rtklib/rtkrcv_pocket_ensmm.conf
