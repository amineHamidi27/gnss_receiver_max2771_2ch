# 260617 — Scan des PRN GPS avec GNU Radio

## Objectif
Détecter les satellites GPS L1 visibles dans une capture Pocket SDR (`ch1.bin`) avec `gnss_prn_scanner.grc`
et `gnss_gps_receiver.grc`.

## Données
- Capture : `data/raw/now2.bin` (et tags `now1.bin.tag`, `now2.bin.tag`)
- Résultats bruts dans `results/` :
  - `strength_prnXX.dat` — puissance de corrélation par PRN (1 à 8)
  - `doppler_prnXX.dat`, `doppler_shift_measured.dat`, `doppler_shift_evaluated.dat` — Doppler
  - `satellite_positions.dat`, `satellite_velocities.dat`

Note : `*.dat` est dans `.gitignore`. Pour versionner ces résultats (~1 Mo) : `git add -f experiments/260617_gnuradio_prn_scan/results/*.dat`.

## Résultats / conclusion
À compléter. Voir aussi [docs/notes/PLAN_DIAGNOSTIC.md](../../docs/notes/PLAN_DIAGNOSTIC.md)
(acquisition bloquée à Doppler −5000 Hz à cette époque).
