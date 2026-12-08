#!/bin/bash
# Compile le rejeu hôte du moteur RTK de l'appli (rtk_engine.c tel quel + RTKLIB patché de l'appli).
#   ./build.sh            -> ./replay
#   ./replay rover.rtcm3 base.rtcm3 sortie.pos mode(0 cinématique,1 statique) nf elmask minAmb ratio [fixguard_s]
#   python3 score.py sortie.pos     (fix justes/faux contre data/exp_261205_rtk/reference_llh.npy)
set -e
cd "$(dirname "$0")"
TP=../../../android_app/elisesdr-android/app/src/main/cpp/third_party
RTK=$TP/rtklib/src
SRCS=$(sed -n '/add_library(rtk STATIC/,/rtklib_wrap.c)/p' $TP/../CMakeLists.txt | tr ' ' '\n' | grep '\.c' \
       | sed "s#\${RTK}#$RTK#; s#\${TP}#$TP#; s#)##")
mkdir -p obj
for f in $SRCS; do
  gcc -O2 -w -std=gnu99 -DTRACE -DELISESDR_ISB_CONSTRAINT -DELISESDR_TGD_FREQ -DELISESDR_RTK_EXT -I$RTK -c $f -o obj/$(basename $f .c).o
done
INC="-Istub -I$TP/.. -I$TP/pocketsdr/src -I$RTK"
for f in $TP/../rtk_engine.c $TP/../slip_tdcp.c main.c; do
  gcc -O2 -w -std=gnu99 -DELISESDR_HOOKS -DELISESDR_RTK_EXT $INC -c $f -o obj/x_$(basename $f .c).o
done
gcc -o replay obj/*.o -lm -lpthread
echo "ok : ./replay"
