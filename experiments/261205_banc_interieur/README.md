# 261205 — Banc intérieur (avant le test dehors)

Carte dans la maison, 2 antennes branchées (L1 sur CH1, L2 sur CH2), aucun signal GNSS attendu.
But : caractériser la chaîne (quantification, I/Q, filtre IF, raies parasites, USB) avant la validation en extérieur.

## Commandes
```bash
pocket_conf > regs_au_demarrage.txt                         # relecture seule, rien n'est écrit
pocket_dump -t 10 -c software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf \
    data/raw/test_261205_103855_ch1.bin data/raw/test_261205_103855_ch2.bin   # registres seulement, pas l'EEPROM
python3 experiments/261205_banc_interieur/analyse_banc.py data/raw/test_261205_103855_ch{1,2}.bin
pocket_acq -sig L1CA|E1B|L2CM ...                            # acq_*.txt
```

## Résultats (0,5 s à partir de t = 1 s)

| Mesure | CH1 (L1, 1575,42 MHz) | CH2 (L2, 1227,60 MHz) | Attendu |
|---|---|---|---|
| Débit USB | 24,0 Méch/s stable, 10 s sans perte | idem | 24 Méch/s |
| Niveaux ±3 / ±1 (I) | 33,3 % / 66,6 % | 33,5 % / 66,6 % | ≈ 32 % / 68 % (seuil ≈ 1 σ) |
| Asymétrie −1/+1 | I 35,3/31,3 %, Q 33,5/33,3 % | I 31,9/34,7 %, Q 35,4/31,3 % | 50/50 |
| DC | I −0,025, Q +0,014 LSB | I +0,044, Q −0,026 LSB | 0 |
| Déséquilibre I/Q | +0,01 dB, −0,5° | +0,00 dB, +1,1° | < 0,5 dB, < 3° |
| Bande −3 dB | −2,21 … +2,42 MHz | −2,32 … +2,37 MHz | ±2,1 MHz (FBW = 4,2 MHz) |
| Bande / hors bande | 17 dB | 16,5 dB | > 10 dB : le bruit analogique domine la quantification |
| Raie principale | +2,900 MHz (+8,5 dB/bin) → **1572,52 MHz** | +3,196 MHz (+9 dB/bin) → **1224,405 MHz** ; +3,6 MHz → 1224,000 MHz | — |
| Acquisition | aucun PRN (≈ 33 dB-Hz = plancher) | aucun PRN (≈ 29 dB-Hz = plancher) | normal en intérieur |

Raies (spectre Pocket SDR inversé en I/Q, RF = F_LO − f) :
- 1572,52 MHz = 65,5 × 24,00795 MHz et 1224,405 MHz = 51 × 24,00795 MHz : famille du quartz du FX2 (+331 ppm), déjà vue le 261016.
- 1224,000 MHz = 51 × 24 MHz : famille TCXO.
- Effet sur le C/N0 : une raie à +8,5 dB dans un bin de 2,9 kHz vaut −23 dB par rapport au bruit total de la bande de 4 MHz, donc perte < 0,1 dB. Risque restant : un faux pic d'acquisition sur certains couples PRN/Doppler.

Figure : `banc_dsp_niveaux.png`.

## Remarque sur la configuration au démarrage
Relue au démarrage (`regs_au_demarrage.txt`) : CH1 F_LO = 1575,42 MHz en IQ (IF = 0), mais filtre **passe-bande centré sur 6 MHz** (FCEN = 94, FCENX = 1) ; CH2 en L5 (1176,45 MHz), alors que l'antenne n'a pas de bande L5.
Toute capture doit donc passer une conf (`-c ...L1L2_24MHz.conf`). **Décision (261205) : on reconfigure les MAX2771 à chaque utilisation** ; firmware et EEPROM inchangés.

## Centre mesuré du filtre IF (`centre_filtre.py`, 2 s, plancher de quantification retiré)
| | −3 dB | −6 dB | barycentre |
|---|---|---|---|
| CH1 | −2,21 … +2,41 MHz (centre +100 kHz) | −2,72 … +2,96 MHz (+120 kHz) | +129 kHz |
| CH2 | −2,30 … +2,36 MHz (centre +29 kHz) | −2,80 … +2,81 MHz (+6 kHz) | +30 kHz |

Les deux filtres passe-bas (FCENX = 0) sont centrés sur 0 Hz à moins d'un pas de FCEN près (0,355/2 = 0,18 MHz pour FBW = 4,2 MHz).
Rien à régler : LO sur la porteuse (L1 1575,42 / L2 1227,60 MHz), FCENX = 0, FBW = 2 (valeurs de `pocket_board_L1L2_24MHz.conf`).

## Apport de l'antenne sur CH1 (L1) — `apport_antenne_ch1.py`
AGC coupé (AGCMODE = 2), GAININ balayé de 0 à 62, 0,4 s par point, puissance par P(|x|=3) (valide de 2 à 45 %).
Conf gain fixe et captures temporaires, supprimées après chaque point ; résultats dans `mesures_ch1.csv`.

| | GAININ valides | Pente mesurée |
|---|---|---|
| avec antenne | 8 … 22 | 0,66 dB/pas |
| sans antenne (entrée ouverte) | 44 … 54 | 0,90 dB/pas |

Même P(|x|=3) obtenu avec environ 32 à 36 pas de GAININ de moins quand l'antenne est branchée.
**Apport de l'antenne ≈ +29 dB** (ajustement linéaire à GAININ = 21). Fourchette 21 à 36 dB selon la pente du PGA retenue
entre 22 et 44, zone non mesurée. Cohérent avec CH2 en L2 (+26 à +31 dB le 261018) : antenne L1 et bias-T de CH1 fonctionnent.

Limites : la pente du PGA n'est pas de 1 dB/pas (0,66 en bas, 0,90 en haut). Pour réduire la fourchette, refaire « avec »
en ajoutant un atténuateur SMA connu (10 ou 20 dB) entre l'antenne et J1.
Premier essai « sans » invalide : l'antenne de CH1 était encore branchée (mêmes valeurs que « avec »).

## Test du TCXO sans satellite — `tcxo_raies.py` (capture de 10 s, 8 s analysées, blocs de 10 ms)
Suivi en phase de raies internes. Spectre inversé : f_éch = F_LO − F_RF.

| Raie | Attendue | Mesurée | Phase résiduelle | Dont bruit thermique (SNR) |
|---|---|---|---|---|
| CH1 66 × 24 = 1584 MHz (TCXO) | −8,580000 MHz exact | écart **+0,014 Hz** | 11,0° rms | 8,8° (SNR 33,3 dB/Hz) → PLL ≈ 6,6° |
| CH2 51 × 24 = 1224 MHz (TCXO) | +3,600000 MHz exact | écart **−0,011 Hz** | 5,1° rms | 3,3° (SNR 41,9 dB/Hz) → PLL ≈ 3,9° |
| CH1 65,5 × f_FX2 ≈ 1572,52 MHz | — | y = f_FX2/f_TCXO − 1 = **+330,628 ppm** | dérive −18,6 ppb/s | |
| CH2 51 × f_FX2 ≈ 1224,405 MHz | — | y = **+330,628 ppm** | dérive −18,6 ppb/s | |

- Les deux PLL de LO sont verrouillées exactement sur le TCXO (écart < 0,02 Hz) ; bruit de phase ajouté par la PLL de
  l'ordre de 4 à 7° rms à L1/L2 (≈ 2 à 4 mm), cohérent avec les 3 mm de bruit de phase en double différence du 261015.
- CH1 et CH2 voient la même raie FX2 avec le même y (écart 0,00 ppb, corrélation 1,000) : **un seul TCXO pour les deux canaux**
  (LO et ADC), donc canaux cohérents.
- Le quartz du FX2 est à +330,6 ppm du TCXO (+331 ppm le 261016) et dérive de −18,6 ppb/s pendant la capture. Le TCXO
  mesuré par GNSS le 261015 est à −104 ppb avec 17 ppb de fluctuation à 1 s : c'est le **quartz du FX2** qui est hors
  tolérance et qui dérive, pas le TCXO. Sans effet sur la réception (le FX2 n'horloge pas l'échantillonnage : IFCLK = CLKOUT CH1),
  seulement des raies parasites.
- Limite : le bruit propre du TCXO est invisible ici (il est commun à la raie et au LO) et la justesse absolue ne se mesure
  pas sans référence. Les deux se mesurent dehors avec `tools/derive_tcxo.py` (biais d'horloge GNSS) ou avec la référence 10 MHz du labo.
- Premier passage du script (démodulation à fréquence fixe) invalide pour les raies FX2 : leur dérive dépassait ±50 Hz et
  se repliait ; corrigé par un recentrage à chaque seconde.

Figure : `tcxo_raies.png`. Capture `data/raw/test_261205_103855_ch{1,2}.bin` supprimée après analyse.
