#!/bin/bash
# Poursuite de la capture BeiDou (261205) : CH1 L1CA/E1B/B1I, CH2 L2CM/E5BI -> trk.log + rover.rtcm3
#   experiments/261205_rtk_sauts_phase/rejeu_beidou.sh
set -e
cd "$(dirname "$0")/../.."
P=third_party/PocketSDR-master/PocketSDR/bin
D=data/exp_261205_beidou; O=$D/trk; mkdir -p $O
$P/pocket_trk -fmt RAW8 -f 24 -fo 1568.4,1218 -IQ 2,2 -opt software/configs/pocketsdr/pocket_trk_rtk.opt \
    -sig L1CA -prn 1-32 -rfch 1 -sig E1B -prn 1-36 -rfch 1 -sig B1I -prn 1-63 -rfch 1 \
    -sig L2CM -prn 1-32 -rfch 2 -sig E5BI -prn 1-36 -rfch 2 \
    -log $O/trk.log -rtcm $O/rover.rtcm3 $D/if_raw8.bin > $O/trk.out 2>&1
echo "$(grep -c '^\$POS' $O/trk.log) positions"
