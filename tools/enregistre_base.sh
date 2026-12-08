#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
# Enregistre le flux RTCM3 de la base NTRIP utilisée par EliseSDR, pendant une session de mesure.
# Le caster, le point de montage et le compte sont lus dans les réglages de l'appli
# (~/.config/elisesdr/settings.properties), rien n'est écrit en clair dans le dépôt.
#
#   ./tools/enregistre_base.sh data/campagne_1029_statique 30     # 30 minutes
set -euo pipefail
OUT=${1:?dossier de sortie}; MIN=${2:-20}
P="$HOME/.config/elisesdr/settings.properties"
get() { grep -E "^$1=" "$P" | head -1 | cut -d= -f2-; }
HOST=$(get rtkCaster); PORT=$(get rtkPort); MNT=$(get rtkMount); USR=$(get rtkUser); PWD_=$(get rtkPassword)
mkdir -p "$OUT"
date -u +%Y/%m/%d\ %H:%M:%S > "$OUT/debut_base_utc.txt"
echo "base $MNT -> $OUT/base.rtcm3 pendant $MIN min"
timeout $((MIN * 60)) str2str -in "ntrip://$USR:$PWD_@$HOST:$PORT/$MNT" -out "file://$OUT/base.rtcm3" \
    > "$OUT/str2str.log" 2>&1 || true
date -u +%Y/%m/%d\ %H:%M:%S > "$OUT/fin_base_utc.txt"
echo "fini : $(stat -c %s "$OUT/base.rtcm3") octets"
