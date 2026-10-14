# Cours 4 — Détection sans code (codeless)

PDF : `projetM1_FX2LP_4.pdf`

## Points clés
- Toutes les voies reçoivent la **bande L haute** (centrée 1,57542 GHz) : GPS L1 (BPSK), Galileo E1 (BOC).
- Codage GPS : porteuse 1575,42 MHz, modulée en phase par un code à **1,023 MHz** (identifiant du
  satellite), puis **XOR** avec le message de navigation (**50 bps**). Au récepteur, XOR avec le code
  connu → message (`XOR(x,x)=0`).
- **Signaux ~10 dB sous le bruit thermique** (−174 dBm/Hz + 10log₁₀(B)).
- **Décodage sans code (codeless)** : vérifier qu'on reçoit du GNSS et estimer l'offset LO sans chercher
  les 32 codes. On **élève le signal au carré** : la modulation BPSK (phase 0/π) disparaît
  (`(±1)² = 1`) et l'énergie s'accumule en une **porteuse propre à 2·δf**.
- Immunité au Doppler : `|xcorr(s,s)| = |xcorr(p,p)|` (le Doppler sort en facteur de phase).
- Le carré ajoute **+3 dB** de bruit autour de 2·δf → choisir des **cases FFT assez fines**.

## Code
- **`codeless_detect.m`** :
  ```octave
  [df, snr] = codeless_detect(x, fs);   % x complexe (bande de base), fs en Hz
  ```
  Élève au carré, FFT, cherche le pic à 2·δf, en déduit δf (Doppler + offset LO).

## Validation
Testé sous Octave sur un GPS L1 C/A synthétique : à C/N0 fort (≈ 52 dB-Hz), retrouve
`df = 1850 Hz` exactement. **Limite** : méthode de détection grossière ; à faible C/N0 (signal sous le
bruit), il faut une **longue intégration** et des cases fines, sinon le pic est noyé. Pour l'acquisition
fine satellite par satellite, voir le cours 4b.

**Sur capture réelle (2026-10-11, antenne dehors, 24 MHz)** : df = +3240 Hz, le PRN 13 (+3233 Hz chez
Pocket SDR), SNR 28 dB. Sur des captures faibles (intérieur, 34–38 dB-Hz), le pic peut venir des raies
parasites de la carte et de leurs images I/Q élevées au carré : ne pas s'y fier sans acquisition.

