#!/bin/bash
# Rejeu de la capture RAW8 avec pocket_trk, puis RTK en post-traitement contre la base ENSMM.
#   experiments/261205_rtk_sauts_phase/rejeu.sh <nom> <fichier.opt|-> [options pocket_trk en plus]
# Sorties dans data/exp_261205_rtk/<nom>/ : trk.log, rover.rtcm3, rov.obs/nav, base.obs/nav, *.pos
set -e
cd "$(dirname "$0")/../.."
P=third_party/PocketSDR-master/PocketSDR/bin
D=${IFDIR:-data/exp_261205_rtk}; N=$1; OPT=$2; shift 2
O=$D/$N; mkdir -p $O
IF=$D/if_ch1ch2_raw8.bin
[ "$OPT" != "-" ] && OPTARG="-opt $OPT" || OPTARG=""
$P/pocket_trk -fmt RAW8 -f 24 -fo 1575.42,1227.60 -IQ 2,2 $OPTARG \
    -sig L1CA -prn 1-32 -rfch 1 -sig E1B -prn 1-36 -rfch 1 "$@" \
    -log $O/trk.log -rtcm $O/rover.rtcm3 $IF > $O/trk.out 2>&1
T=$(head -1 $D/t_debut_utc.txt)
convbin -r rtcm3 -tr $T -o $O/rov.obs -n $O/rov.nav $O/rover.rtcm3 > /dev/null 2>&1
[ -f $D/base.obs ] || convbin -r rtcm3 -tr $T -o $D/base.obs -n $D/base.nav $D/base_ensmm.rtcm3 > /dev/null 2>&1
echo "$N : $(grep -c '^\$POS' $O/trk.log) positions, obs $(grep -c '^>' $O/rov.obs) époques"
