#!/bin/bash
# mkdir -p /tmp/rtk avant de lancer ; rien n’est écrit dans data/
# RTK temps réel, tout dans $R (rien dans data/) ; durée $1 s
cd "$(dirname "$0")/../.."
P=third_party/PocketSDR-master/PocketSDR/bin; R=/tmp/rtk; DUR=${1:-300}
$P/pocket_trk -c software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf -opt software/configs/pocketsdr/pocket_trk_bw20.opt \
  -sig L1CA -prn 1-32 -sig E1B -prn 1-36 -rtcm :52001 -log $R/trk.log > $R/trk.out 2>&1 &
TRK=$!; sleep 3
str2str -in ntrip://centipede:centipede@caster.centipede.fr:2101/ENSMM -out tcpsvr://:52002 -out file://$R/base.rtcm3 > $R/base.log 2>&1 &
BASE=$!
str2str -in tcpcli://localhost:52001 -out file://$R/rover.rtcm3 > $R/rov.log 2>&1 &
ROV=$!
str2str -in tcpcli://localhost:52010 -out file://$R/rtk.pos > $R/pos.log 2>&1 &
REC=$!
date +%s > $R/t0
( sleep $DUR; echo shutdown; sleep 3 ) | script -qfc "rtkrcv -s -o software/configs/rtklib/rtkrcv_pocket_ensmm.conf" /dev/null > $R/rtkrcv.out 2>&1
kill $TRK $BASE $ROV $REC 2>/dev/null; echo fini
