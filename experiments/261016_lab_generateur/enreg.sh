#!/bin/bash
# Enregistrement lab : capture IF des deux voies (pocket_dump) + une ligne dans le carnet (réglages du générateur).
# Usage : experiments/261016_lab_generateur/enreg.sh NOM [DUREE_s] [CONF | -]
#   NOM   : nom de la mesure (ex. raie1, p-100, ph01)      DUREE : 3 s par défaut
#   CONF  : config de la carte (défaut L1 + L1 à 12 MHz) ; « - » = ne pas reconfigurer la carte (test de phase)
# Les fichiers vont dans data/lab_AAMMJJ/ (ou $LAB_DIR) : NOM_ch1.bin, NOM_ch2.bin et carnet.csv.
set -e
cd "$(dirname "$0")/../.."
P=third_party/PocketSDR-master/PocketSDR/bin
D=${LAB_DIR:-data/lab_$(date +%y%m%d)}
NOM=${1:?usage : enreg.sh NOM [DUREE_s] [CONF | -]}
T=${2:-3}
C=${3:-software/configs/pocketsdr/pocket_board_L1L1_12MHz.conf}
mkdir -p "$D"
[ -e "$D/${NOM}_ch1.bin" ] && { echo "$D/${NOM}_ch1.bin existe déjà : choisis un autre NOM"; exit 1; }

read -r -p "Test (raie / puissance / phase / bruit / autre) : " TEST
read -r -p "Fréquence du générateur (MHz, vide si éteint) : " F
read -r -p "Niveau À L'ENTRÉE DE LA CARTE (dBm, après atténuateurs et séparateur) : " L
read -r -p "Remarque (câbles, inversion, etc.) : " R

OPT=""; [ "$C" != "-" ] && OPT="-c $C"
$P/pocket_dump -t "$T" -q $OPT "$D/${NOM}_ch1.bin" "$D/${NOM}_ch2.bin"

[ -f "$D/carnet.csv" ] || echo "nom,heure,test,f_gen_MHz,niveau_dBm,conf,duree_s,remarque" > "$D/carnet.csv"
echo "$NOM,$(date +%H:%M:%S),$TEST,$F,$L,$(basename "$C"),$T,\"$R\"" >> "$D/carnet.csv"
ls -l "$D/${NOM}_ch1.bin" "$D/${NOM}_ch2.bin"
