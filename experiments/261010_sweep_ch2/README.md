# 2026-10-10 — Balayage en fréquence de CH2 (antenne L1/L2 sur CH2)

## Objectif
Mesurer la réponse en fréquence de la voie CH2 (MAX2771 U2, LNA bande basse) sur 1150–1620 MHz,
**antenne active L1/L2 branchée sur CH2**.

## Méthode
Script [`software/signal_processing/python/lo_sweep.py`](../../software/signal_processing/python/lo_sweep.py) :
LO de CH2 de 1150 à 1620 MHz par pas de 10 MHz (PLL integer-N), **AGC coupé, gain PGA fixe**,
LNA/mixer bande basse (seule entrée câblée sur U2), filtre FI 4,2 MHz, 0,4 s par point.
La puissance est estimée à partir de la proportion d'échantillons 2 bits à pleine échelle
(valable entre 2 % et 45 %) ; trois passes à des gains différents couvrent toute la dynamique :

```bash
PSDR=$PWD/third_party/PocketSDR-master/PocketSDR \
python3 software/signal_processing/python/lo_sweep.py --ch 2 --start 1150 --stop 1620 --step 10 --gain 50 --lna 1
# idem avec --gain 35 et --gain 20
```

Fichiers : `sweep_ch2.txt` (gain 50), `sweep_ch2_gain35.txt`, `sweep_ch2_gain20.txt`,
figure combinée [`sweep_ch2_combine.png`](sweep_ch2_combine.png) (niveaux ramenés au gain 0,
en supposant ~1 dB par pas de GAININ : valeurs absolues approximatives, forme fiable).

## Résultats

| Bande (F_LO) | Niveau (dB, ramené au gain 0) | Écart au plancher |
|---|---|---|
| 1360–1540 MHz | −48 à −53 (plancher, baisse lente vers 1530) | référence |
| 1190–1200 MHz | −42 à −40 | +8 dB |
| **1210–1250 MHz** (pic **1240**) | **−24 à −19** | **≈ +29 dB** |
| 1260–1290 MHz | −37 à −42 | +7 à +12 dB |
| **1550–1620 MHz** (pic **1610**) | **−41 à −33** | **≈ +12 à +16 dB** |
| 1150–1180, 1300–1350 MHz | non mesurable (entre les plages valides des gains) | — |

![balayage](sweep_ch2_combine.png)

## Interprétation
- **Bosse 1210–1250 MHz (+29 dB, pic 1240)** = **bande L2 de l'antenne** (1227,6 MHz), amplifiée par
  son LNA actif (25–30 dB typique). Largeur ~40 MHz = bande passante du filtre L2 de l'antenne.
- **Bosse 1550–1620 MHz (+12 à +16 dB)** = **bande L1 de l'antenne**, plus faible car CH2 passe par le
  LNA **bande basse** du MAX2771 (seule entrée câblée sur U2), qui atténue L1.
- **1360–1540 MHz** = plancher entre les deux bandes de l'antenne.
- Par rapport au balayage du 2026-10-03 ([261003_spectre_canaux](../261003_spectre_canaux/)), plat
  (« aucune trace de l'antenne »), **CH2 voit maintenant l'antenne** : la chaîne LNA bas → mixer →
  filtre de CH2 fonctionne et CH2 est exploitable en **L2** (L2CM, conf L1/L2).

## À faire
- Acquisition / poursuite **L2CM** sur CH2 (conf `pocket_board_L1L2_24MHz.conf`), antenne dehors.
- Combler 1150–1180 et 1300–1350 MHz avec une passe à gain intermédiaire (≈ 42).
- Pour référence : même balayage avec une charge 50 Ω sur CH2 (plancher sans antenne).
