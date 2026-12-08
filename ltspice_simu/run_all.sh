#!/bin/bash
# Lance les 6 simulations en batch (LTspice sous Wine) puis decode les .log.  Duree ~3 min (sim1/sim2 ~1 min chacune).
cd "$(dirname "$0")"
for f in sim1_rf_ch1_L1 sim1b_bias_dc sim2_rf_ch2_L2L5 sim3_pll_loop sim4_tcxo_distribution sim5_fx2_crystal; do
  echo "== $f"; ./run_one.sh $f.asc
done
python3 summarize.py > resultats.txt 2>&1 && echo "resultats.txt ecrit"
