# Cours 3b — Configuration MAX2771 et lecture du spectre

PDF : `projetM1_FX2LP_3b.pdf`

## Points clés
- **Fréquence LO** : `F_LO = F_XTAL/RDIV × (NDIV + FDIV/2^20)`. Exemple du PDF :
  `24/400 × 26040 = 1562,4 MHz` (INT_PLL=1, NDIV=26040, RDIV=400, FDIV=0).
- **Fréquence ADC** : via le pré-diviseur et REFDIV. Exemple : `24 × 2048/(4096−0+2048) /2 = 4 MHz`
  (PREFRACDIV_SEL=1, REFCLK_L_CNT=2048, REFDIV=2).
- **Format de sortie** : réel (I seul, spectre pair, images à f<0 → nécessite FI + transposition) ou
  **complexe I/Q** (spectre non pair, directement exploitable).
- Flux brut 8 bits (`00/01/10/11`) ou octets signés (deux canaux). Interaction GNU Radio via FIFO.
- Tests à l'onde entretenue (CW) pour valider l'architecture interne du MAX2771.

## Code (traitement du signal)
Reproduit l'exemple du PDF (lecture pocket_dump + spectre) :

- **`lire_spectre.m`** (GNU Octave) :
  ```octave
  lire_spectre('/tmp/1.bin', 4)     % fichier, fs en MHz
  ```
- **`lire_spectre.py`** (NumPy) :
  ```bash
  python3 lire_spectre.py /tmp/1.bin 4
  ```

Les deux lisent le format I/Q 8 bits entrelacé et tracent `|FFT|` en fonction de la fréquence.

## Pour aller plus loin
La version complète (DSP Welch + spectrogramme, lecture du `.tag`) est dans
`software/signal_processing/matlab/` : `read_gnss.m` et `plot_spectrum.m`.

## Enregistrer une capture
```bash
pocket_conf pocket_L1L1_4MHz.conf
pocket_dump -t 4 /tmp/1.bin /dev/null
```
