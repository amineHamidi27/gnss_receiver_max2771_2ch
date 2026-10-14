# Étapes 3b et 4 — Notre poursuite et le message de navigation (cours 5, diapos 5–7)

**But** : écrire nous-mêmes la poursuite demandée par le cours (PLL, DLL, correction fine de fréquence,
ajustement parabolique du pic, bits de navigation), sur le modèle de `track_sig()` de Pocket SDR
(`src/sdr_ch.c`), puis décoder le message de navigation (synchro bit, synchro trame, parité), et
comparer avec Pocket SDR sur la même capture.

Capture : `data/acq_261012/ch1_L1_12MHz_60s.bin` (2026-10-12, 14:52:58 UTC, CH1 antenne L1, 12 MHz,
60 s ; voir `experiments/261012_L1L2_12MHz`).

## Commandes

```bash
cd projet_m2/05_acquisition_poursuite_pvt/3b_poursuite_maison/codes
octave-cli run_poursuite_maison.m          # acquisition + poursuite 55 s + navigation, 6 satellites (~12 min)
                                           # -> ../nav_maison.txt, data/acq_261012/poursuite_maison.mat
python3 fig_poursuite_maison.py            # -> ../fig_poursuite_maison.png, ../fig_correlateurs_G23.png
# reference Pocket SDR (meme capture, PLL 20 Hz) :
../../../../third_party/PocketSDR-master/PocketSDR/bin/pocket_trk -sig L1CA -prn 10,12,13,23,25,32 \
    -opt ../../3_poursuite_pocketsdr/codes/pll20.opt -log ../pocket_trk_ref.log \
    ../../../../data/acq_261012/ch1_L1_12MHz_60s.bin
```

## Codes (dans `codes/`, copies de `software/signal_processing/matlab/`)

- **`track_l1ca.m`** — une itération par période de code (1 ms) :
  - corrélateurs **E / P / L à ±0,5 chip** sur la réplique code × porteuse ;
  - **PLL de Costas** 2e ordre, `φ = atan(Q/I)` (insensible aux bits), bande 20 Hz (choix de l'étape 3) ;
    **FLL** (produit croisé / scalaire de deux prompts) pendant les 0,5 premières secondes ;
  - **DLL** avance-retard normalisée `ε = (|E|−|L|)/(|E|+|L|)`, 2 Hz, **aidée par la porteuse**
    (fréquence de code = 1,023 MHz × (1 + Doppler/1575,42 MHz)) ;
  - **correction fine de fréquence** au départ : corrélation cohérente sur 10 ms, pas de 5 Hz, ±300 Hz
    autour du Doppler d'acquisition (condition du cours δf ≪ 1/durée), sur 2 fenêtres (bits) ;
  - **ajustement parabolique** du pic sur (E, P, L) → position fine du maximum ;
  - **C/N0** par les moments (PLL verrouillée) : `A = <|I|>`, `σ² = var(Q)`, `C/N0 = A²/(2σ²T)`.
- **`nav_l1ca.m`** — synchro bit (histogramme des changements de signe de I modulo 20 ms), bits =
  signe de la somme sur 20 ms (`atan2` : le signe compte), préambule `10001011` (deux polarités),
  **parité IS-GPS-200** de chaque mot de 30 bits (avec D29*, D30*), TOW et numéro de sous-trame dans le
  HOW. Un préambule n'est gardé que s'il se répète 300 bits plus loin (un mot de données commençant par
  `10001011` sur une frontière de mot passe aussi la parité : vu sur G25).
- `run_poursuite_maison.m`, `fig_poursuite_maison.py` : lancement et figures.

## Résultats (6 satellites, 55 s)

[Doppler et C/N0, notre code et Pocket SDR](fig_poursuite_maison.png) — les deux chaînes se superposent :

| PRN | C/N0 notre code | C/N0 Pocket SDR | verrou de phase cos 2φ | σ discriminateur PLL |
|---|---|---|---|---|
| G23 | 46,1 | 45,9 | 0,98 | 6,4° |
| G10 | 45,8 | 46,3 | 0,97 | 6,6° |
| G12 | 43,4 | 43,3 | 0,95 | 8,9° |
| G13 | 42,9 | 43,2 | 0,95 | 9,4° |
| G32 | 41,9 | 42,0 | 0,93 | 10,5° |
| G25 | 40,6 | 40,9 | 0,91 | 12,3° |

[Corrélateurs et boucles, G23](fig_correlateurs_G23.png) :
- **constellation** en deux nuages sur l'axe I : la PLL est verrouillée, Q ne contient que du bruit ;
- **bits de navigation** visibles dans I (paliers de 20 ms) ;
- **|E| et |L| ≈ moitié de |P|** à ±0,5 chip : c'est le sommet de la fonction d'autocorrélation
  triangulaire du code C/A (1 − 0,5 = 0,5) ;
- **σ du discriminateur de phase 6,4°** pour C/N0 = 46,1 dB-Hz : théorie `σ ≈ 1/√(2·C/N0·T)` =
  1/√(2 × 40 700 × 0,001) = 0,11 rad = **6,3°** ; le pic parabolique varie de σ = 0,041 chip (12 m) par ms.

[Message de navigation](nav_maison.txt) — **les 6 satellites : synchro bit trouvée, 8 sous-trames
chacun, 480 mots sur 480 à parité juste**, numéros 4-5-1-2-3-4-5-1 et TOW 140004 → 140046 s
(+6 s par sous-trame) identiques pour tous. Vérification de l'heure : début de capture lundi
14:52:58 UTC = 14:53:16 GPST (18 s intercalaires) → TOW 139 996 s au début, sous-trame suivante
à ~7,4 s → 140 003,4 s attendu, **140 004 s décodé**.

Résultats bruts (gros, hors Git) : `data/acq_261012/poursuite_maison.mat`.
