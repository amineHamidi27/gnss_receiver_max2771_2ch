# Cours 3 — Prise en main du MAX2771

PDF : `projetM1_FX2LP_3.pdf`

## Points clés
- **MAX2771** (Maxim / Analog Devices) : front-end bande L, RF → I/Q bande de base sur **2 ou 3 bits**,
  flux parallèle vers l'USB (jusqu'à ~44 MHz).
- Configuration par protocole **« SPI » bit-bangé** (le 8051 de l'EZ-USB n'a pas de SPI matériel),
  sélection de la puce par **CS#**.
- **Deux puces** pour recevoir deux bandes (haute/basse) ou une **CRPA** (deux antennes séparées de λ/2
  pour la mesure d'angle d'arrivée — voir cours 6).
- Peu de composants passifs externes, mais propagation > 1 GHz → **adaptation d'impédance**.
- **Pourquoi un PCB dédié** : une onde carrée génère des harmoniques impaires ; la diaphonie entre
  pistes proches (ex. 21 cm, quelques mm d'écart, 50 Ω) peut déclencher une entrée logique.

## Statut : déjà fait
Le PCB (schéma + routage KiCad) est dans **`hardware/sdr_board_max2771/`** et la configuration des
registres MAX2771 est dans le firmware (`firmware/fx2lp_max2771/max2771.c`).

## Travail
Rien de nouveau côté matériel. La configuration des registres (LO, ADC) est détaillée au cours 3b.
