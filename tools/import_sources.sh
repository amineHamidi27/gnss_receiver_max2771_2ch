#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
# Copie les anciens dossiers du Bureau dans l'arborescence du projet.
# Les originaux ne sont PAS modifiés ni supprimés.
#
#   ./tools/import_sources.sh        # simulation : affiche ce qui serait copié
#   ./tools/import_sources.sh --run  # copie réellement
set -euo pipefail

DESK="$HOME/Desktop"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DRY="--dry-run"
[[ "${1:-}" == "--run" ]] && DRY=""

RSYNC=(rsync -a --itemize-changes $DRY
       --exclude='venv/' --exclude='ven/' --exclude='__pycache__/' --exclude='.claude/')

copy() {  # copy <source> <destination>
    if [[ -e "$1" ]]; then
        echo ">>> $1  ->  $2"
        mkdir -p "$2"
        "${RSYNC[@]}" "$1" "$2"
    else
        echo "!!! introuvable : $1"
    fi
}

# --- Chip TO2725 (dossier MAX2771) ---
for d in matlab spice xschem magic klayout rtl; do
    copy "$DESK/MAX2771/$d" "$ROOT/asic_to2725/"
done
copy "$DESK/MAX2771/SKY130_SETUP.md"        "$ROOT/asic_to2725/"
copy "$DESK/MAX2771/analyse/"               "$ROOT/asic_to2725/results/"
copy "$DESK/MAX2771/execution dans docker /" "$ROOT/asic_to2725/docker_runs/"
copy "$DESK/MAX2771/README.md"              "$ROOT/asic_to2725/docs/"   # README détaillé TO2725

# --- Traitement du signal (dossier gnss) ---
for f in detect_signal.m extract_gnss_info.m puls.m test_mat.m test_run.m; do
    copy "$DESK/gnss/$f" "$ROOT/software/signal_processing/matlab/"
done
copy "$DESK/gnss/test.py"                   "$ROOT/software/signal_processing/python/"
for f in "$DESK"/gnss/codes_*.mat; do
    copy "$f" "$ROOT/software/signal_processing/codes/"
done
copy "$DESK/gnss/max2771_gps_8MHz.grc"      "$ROOT/software/acquisition/gnuradio/"
for f in "$DESK"/gnss/*.sigmf-*; do
    copy "$f" "$ROOT/data/raw/"
done
for f in "$DESK"/gnss/*.pdf; do
    copy "$f" "$ROOT/docs/references/"
done

# --- Antenne ---
copy "$DESK/antennes/"                      "$ROOT/hardware/antenna/"

# --- Expériences ---
copy "$DESK/data-acq-mysdr-29_spembre.txt"  "$ROOT/experiments/260929_first_fix_pocketsdr/"

if [[ -n "$DRY" ]]; then echo -e "\nSimulation terminée. Relancer avec --run pour copier."; fi
