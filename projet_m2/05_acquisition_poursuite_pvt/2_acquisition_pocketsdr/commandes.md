# Étape 2 — Acquisition (diapo 3 du cours 5)

**But** : trouver quels satellites sont visibles, avec leur décalage Doppler et leur retard de code
(démarrage à froid : recherche exhaustive sur les 32 PRN et toutes les fréquences plausibles).

## Commandes

```bash
# Outil du prof : pocket_acq.py (Pocket SDR). Différences : -f 12 (notre fs) et -IQ (échantillons complexes).
# run_pocket_acq.py lance pocket_acq.py sans écran et enregistre sa figure (plt.show -> PNG).
cd projet_m2/05_acquisition_poursuite_pvt/2_acquisition_pocketsdr/codes
python3 run_pocket_acq.py ../acquisition_L1CA.png -f 12 -IQ -d 15000 -sig L1CA -prn 1-32 \
        ../../../../data/cours5/ch2_L1_12MHz_90s.bin | tee ../pocket_acq.log

# Notre acquisition (MATLAB/Octave), même fichier, même plage Doppler ±15 kHz
octave-cli --eval "notre_acquisition"      # -> ../notre_acquisition.txt, ../notre_carte_prn.png
```

## Résultats (capture du 2026-10-11, 90 s, CH2, 12 MHz)

[Figure Pocket SDR](acquisition_L1CA.png) (même présentation que la diapo 3 du prof) : bruit ≈ 33–34 dB-Hz,
**7 satellites** au-dessus (en bleu).

| PRN | Pocket SDR : C/N0 | Doppler | Phase de code* | Notre code : Doppler | Phase de code | Métrique |
|---|---|---|---|---|---|---|
| 12 | 44,3 dB-Hz | +2713 Hz | 520,5 chips | +2750 Hz | 520,5 chips | 25,8 |
| 10 | 43,7 | −22 | 41,1 | 0 | 41,0 | 22,6 |
| 13 | 43,2 | +2326 | 267,5 | +2500 | 267,5 | 24,0 |
| 15 | 40,8 | −3083 | 971,8 | −3000 | 971,8 | 14,7 |
| 23 | 40,3 | −2029 | 156,5 | −2000 | 156,5 | 9,4 |
| 32 | 39,8 | +3443 | 137,2 | +3500 | 137,2 | 9,5 |
| 25 | 39,8 | +3583 | — | non détecté | — | — |

\* Pocket SDR donne le décalage de code COFF en ms ; phase IS-GPS = 1023 − COFF × 1023 chips.

- **Même Doppler à ±250 Hz près** (pas de notre recherche) et **même phase de code** : notre acquisition est
  validée par rapport à Pocket SDR (après correction du sens I/Q, voir `experiments/261011_ch1_check`).
- PRN 25 (39,8 dB-Hz) est juste sous notre seuil adaptatif (1,5 × médiane des métriques).
- [Carte fréquence-code du PRN 12](notre_carte_prn.png) : zoom autour du pic et ses deux coupes. Un seul pic
  net à +2750 Hz et 502,5 chips de retard (axe = retard dans le signal ; phase IS-GPS = 1023 − 502,5 = 520,5).
  Coupe en code : pic de largeur ~1 chip au-dessus d'un plancher de bruit uniforme. Coupe en Doppler : lobe
  principal de ~±500 Hz (intégration cohérente 1 ms → largeur ≈ 1/1 ms), lobes secondaires plus faibles.

## Codes utilisés (copiés dans `codes/`)
- `run_pocket_acq.py` : lanceur sans écran de `pocket_acq.py` (Pocket SDR, `third_party/PocketSDR-master/PocketSDR/python`).
- `notre_acquisition.m`, `acquire_l1ca.m` (recherche parallèle en phase de code par FFT, 4 ms non cohérents,
  seuil adaptatif), `gen_ca_code.m` (codes C/A), `read_gnss.m` (lecture I − jQ).
