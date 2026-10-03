# 260929 — Premier fix GPS + Galileo avec PocketSDR

## Objectif
Obtenir une première solution de position avec la chaîne MAX2771 → PocketSDR.

## Données
- `data-acq-mysdr-29_spembre.txt` — sortie NMEA-like de PocketSDR (`$OBS`, `$NAV`, `$POS`, `$SAT`)

## Résultats
- Satellites poursuivis : G03, G04, G06, G19 (L1 C/A) et E07 (E1B/E1C)
- C/N0 : 34 à 41 dB-Hz
- Position calculée : 47.2499° N, 5.9926° E, 342 m (Besançon)

## Suite
- Tracer C/N0 et la dispersion de la position dans le temps
- Comparer avec une référence (récepteur commercial)
