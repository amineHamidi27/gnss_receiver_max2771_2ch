# Cours 4b — Acquisition (carte fréquence-code) et modulations BOC

PDF : `projetM1_FX2LP_4b.pdf`

## Points clés
- **GPS L1 C/A** : BPSK à **1,023 Mchips/s**. Codes documentés :
  https://github.com/danipascual/GNSS-matlab (MATLAB) et
  https://github.com/pmonta/GNSS-DSP-tools (Python).
- **Acquisition** : chercher toutes les fréquences `df` (pas ≪ 1/T, plage ±4 kHz Doppler + offset LO)
  pour les **32 codes** :
  `xcorr(s, p_i · exp(j2π·df_j·t))` pour i ∈ [1..32], df_j dans la plage.
  → **carte fréquence-code** : la couleur de chaque pixel = maximum de corrélation.
  (L'offset `df` empêche l'accumulation d'énergie si `df ≥ 1/T`, T = durée du code = 1 ms.)
- **Galileo E1 (BOC)** : BPSK de codes de Gold **+ sous-porteuse** (Binary Offset Carrier).
  `E1 = sqrt(10/11)·BOC(1,1) + sqrt(1/11)·BOC(6,1)` ; la sous-porteuse scinde le spectre →
  bande minimale pratique **~8 MHz**. Code primaire E1B = *memory code* (table, pas de registre).
- **Galileo E5 (AltBOC)** : sous-porteuse complexe, spectre décalé (E5a/E5b), vu comme QPSK(10).

## Code
- **Acquisition GPS L1 C/A** (partagée) :
  `software/signal_processing/matlab/acquire_l1ca.m` et `demo_acquisition.m`.
  ```octave
  res = acquire_l1ca(x, fs, 1:32);     % carte Doppler x phase de code dans res(k).caf
  demo_acquisition('capture.bin')      % enchaîne spectre + acquisition + figures
  ```
  Validé : PRN détectés avec Doppler (±pas) et phase de code exacte ; voir le README de ce dossier maths.
- **Sous-porteuse BOC de Galileo E1** :
  **`gen_e1_boc.m`** montre la forme du spectre BOC (deux lobes) comparée au BPSK :
  ```octave
  gen_e1_boc(24e6)
  ```
  Pour acquérir du vrai E1B, remplacer le code aléatoire par `codes_E1B.mat` de GNSS-matlab.

## Travail
- [ ] Générer la **carte fréquence-code** (image) pour chaque PRN sur une capture réelle.
- [ ] Charger les vrais codes (GNSS-matlab) pour GPS L1 et Galileo E1B.
- [ ] Acquérir Galileo E1 (nécessite ~8 MHz de bande).
