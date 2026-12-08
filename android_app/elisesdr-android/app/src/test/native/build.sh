#!/bin/bash
# Host build of the offline replay: RTKLIB (same defines as the app) + hatch_smooth.c + ekf_pvt.c.
# Usage: build.sh <output dir>   then run <output dir>/replay obs nav ref.pos [sat start slope [skip]]
set -e
D=$(cd "$(dirname "$0")" && pwd); CPP=$D/../../main/cpp; RTK=$CPP/third_party/rtklib/src; OUT=${1:?output dir}
mkdir -p "$OUT"
gcc -O2 -std=gnu99 -w -DTRACE -DELISESDR_ISB_CONSTRAINT -DELISESDR_TGD_FREQ -I"$RTK" -I"$CPP" -o "$OUT/replay" \
  "$D/replay.c" "$CPP/hatch_smooth.c" "$CPP/ekf_pvt.c" \
  $RTK/rtkcmn.c $RTK/tides.c $RTK/rtkpos.c $RTK/geoid.c $RTK/solution.c $RTK/lambda.c $RTK/sbas.c \
  $RTK/stream.c $RTK/rcvraw.c $RTK/rtcm.c $RTK/rtcm2.c $RTK/rtcm3.c $RTK/rtcm3e.c $RTK/preceph.c \
  $RTK/options.c $RTK/pntpos.c $RTK/ppp.c $RTK/ppp_ar.c $RTK/ephemeris.c $RTK/rinex.c $RTK/ionex.c \
  $RTK/convrnx.c $RTK/streamsvr.c $RTK/rcv/binex.c $RTK/rcv/ublox.c $RTK/rcv/novatel.c $RTK/rcv/septentrio.c \
  $CPP/third_party/rtklib/rtklib_wrap.c -lm -lpthread
# Replay harness with the opt-in RTK extensions: RTK_REPLAY=1 build.sh <outdir> [extra gcc flags] -> <outdir>/rtk_replay
# (EXT=0 builds the plain RTKLIB 2.4.3 behaviour without -DELISESDR_RTK_EXT)
if [ -n "$RTK_REPLAY" ]; then
gcc -O2 -std=gnu99 -w -DTRACE -DELISESDR_ISB_CONSTRAINT -DELISESDR_TGD_FREQ ${EXT_FLAG-"-DELISESDR_RTK_EXT"} -I"$RTK" -I"$CPP" -o "$OUT/rtk_replay${RTK_SUFFIX}" \
  "$D/rtk_replay.c" "$CPP/slip_tdcp.c" \
  $RTK/rtkcmn.c $RTK/tides.c $RTK/rtkpos.c $RTK/geoid.c $RTK/solution.c $RTK/lambda.c $RTK/sbas.c \
  $RTK/stream.c $RTK/rcvraw.c $RTK/rtcm.c $RTK/rtcm2.c $RTK/rtcm3.c $RTK/rtcm3e.c $RTK/preceph.c \
  $RTK/options.c $RTK/pntpos.c $RTK/ppp.c $RTK/ppp_ar.c $RTK/ephemeris.c $RTK/rinex.c $RTK/ionex.c \
  $RTK/convrnx.c $RTK/streamsvr.c $RTK/rcv/binex.c $RTK/rcv/ublox.c $RTK/rcv/novatel.c $RTK/rcv/septentrio.c \
  $CPP/third_party/rtklib/rtklib_wrap.c -lm -lpthread
fi
