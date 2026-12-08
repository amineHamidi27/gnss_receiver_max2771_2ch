#!/bin/bash
P=/home/amine/Desktop/gnss_receiver_max2771/third_party/PocketSDR-master/PocketSDR/bin
CONF=/home/amine/Desktop/gnss_receiver_max2771/software/configs/pocketsdr/pocket_board_L1L1_12MHz.conf
OUT=/home/amine/Desktop/gnss_receiver_max2771/data/radar_$(date +%y%m%d_%H%M%S)
mkdir -p "$OUT"
echo "==> Enregistrement dans : $OUT"
$P/pocket_dump -c "$CONF" -t 60 "$OUT/radar_ref_ch1.bin" "$OUT/radar_surv_ch2.bin"
echo "==> Terminé : $OUT"
