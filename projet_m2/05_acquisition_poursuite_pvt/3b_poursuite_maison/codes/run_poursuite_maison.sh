#!/bin/bash
# Cours 5, etapes 3b et 4 : notre chaine sur la capture de 245 s (CH1, L1, 12 MHz), un processus
# Octave par satellite, puis figures et tableau (fig_poursuite_maison.py), et reference Pocket SDR.
cd "$(dirname "$0")"
F=../../../../data/acq_261012/ch1_L1_12MHz_245s.bin
O=../../../../data/acq_261012/maison
mkdir -p $O
for p in 32 25 10 12 13; do
  octave-cli --eval "poursuite_un_prn('$F', $p, 240, '$O/G$p.mat')" 2>&1 | grep -v -i warning &
done
wait
../../../../third_party/PocketSDR-master/PocketSDR/bin/pocket_trk -sig L1CA -prn 10,12,13,25,32 \
   -opt ../../3_poursuite_pocketsdr/codes/pll20.opt -log ../pocket_trk_ref.log $F > /dev/null 2>&1
python3 fig_poursuite_maison.py
