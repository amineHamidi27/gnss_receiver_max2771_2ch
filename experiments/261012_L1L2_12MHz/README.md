# 2026-10-12 — Capture L1 + L2 à 12 MHz, deux antennes, ciel dégagé

Antenne **L1 sur CH1**, antenne **L1/L2 sur CH2**, à la fenêtre (ciel dégagé, soleil).
Conf [`pocket_board_L1L2_12MHz.conf`](../../software/configs/pocketsdr/pocket_board_L1L2_12MHz.conf) :
CH1 = 1575,42 MHz, CH2 = 1227,60 MHz, 12 MS/s I/Q (24/2, PLL integer-N), filtre 4,2 MHz.
Deux fois moins de données qu'à 24 MHz : 60 s = 2 × 1,44 Go.

## Commandes (depuis la racine du dépôt)

```bash
B=third_party/PocketSDR-master/PocketSDR/bin
D=data/acq_261012                                   # hors Git
$B/pocket_conf software/configs/pocketsdr/pocket_board_L1L2_12MHz.conf
$B/pocket_dump -t 60 $D/ch1_L1_12MHz_60s.bin $D/ch2_L2_12MHz_60s.bin    # debut 14:52:58 UTC

# figures : pocket_acq.py (Pocket SDR) sans ecran, via le lanceur du cours 5
W=projet_m2/05_acquisition_poursuite_pvt/2_acquisition_pocketsdr/codes/run_pocket_acq.py
cd experiments/261012_L1L2_12MHz
python3 ../../$W acq_CH1_L1CA.png -f 12 -IQ -d 5000 -sig L1CA -prn 1-32 ../../$D/ch1_L1_12MHz_60s.bin
python3 ../../$W acq_CH2_L2CM.png -f 12 -IQ -d 4000 -sig L2CM -prn 10,12,13,23,25,32 ../../$D/ch2_L2_12MHz_60s.bin
```

L2CM (code de 20 ms) n'est cherché que sur les PRN trouvés en L1 : la recherche est ~400 fois plus
lourde qu'en L1CA (pas Doppler de 25 Hz au lieu de 500 Hz, code 20 fois plus long).

## Résultats

- `pocket_dump` : 60,0 s, 1 438 646 272 octets par voie, **11 988,5 kS/s** (aucun échantillon perdu).
- **CH1, GPS L1CA** ([figure](acq_CH1_L1CA.png)) : bruit ≈ 33–34 dB-Hz ; **G10 46,4, G23 46,2, G13 43,1,
  G12 42,9, G25 42,4, G32 42,2 dB-Hz**.
- **CH1, Galileo E1B** (`pocket_acq` C, 8 ms) : E25 44,0, E03 41,6, E05 41,3 dB-Hz.
- **CH2, GPS L2CM** ([figure](acq_CH2_L2CM.png)) : les 6 satellites GPS sont aussi reçus en L2C.
  Preuve : pour chacun, le retard de code L2CM (code de 20 ms) retombe, modulo 1 ms, sur celui de
  L1CA à 0,1 µs près (les deux codes partent au même instant du satellite) :

| PRN | L1CA (dB-Hz) | L2CM (dB-Hz, `pocket_acq` C) | retard L1 (ms) | retard L2 (ms) |
|---|---|---|---|---|
| G13 | 43,1 | **45,4** | 0,86475 | 8,86475 |
| G12 | 42,8 | 40,7 | 0,44550 | 10,44542 |
| G23 | 46,1 | 39,5 | 0,77342 | 15,77342 |
| G10 | 46,1 | 36,2 | 0,50700 | 17,50708 |
| G25 | 42,2 | 36,0 | 0,72450 | 17,72442 |
| G32 | 42,4 | 35,3 | 0,74283 | 2,74283 |

Figure CH2 (`pocket_acq.py`, Python, 31 s de calcul) : G13 44,2, G12 39,4, G23 38,8 dB-Hz en bleu
(au-dessus du seuil de l'outil, ~38 dB-Hz) ; G25 36,5, G10 35,9, G32 34,7 dB-Hz en gris, mais réellement
reçus (retard modulo 1 ms identique à L1 : 0,50708 / 0,72450 / 0,74283 ms).

Attention : l'option `-toff` de `pocket_acq` est en **millisecondes** ; avec `-toff 0.5` le retard L2
apparaît décalé de 0,5 ms (piège rencontré pendant ce test).

## Vérifications de la conf 12 MHz
- Les deux voies sont alignées à l'échantillon : conf `pocket_board_CH2_L1_12MHz.conf` (les deux voies
  sur L1), même retard de code sur CH1 et CH2 pour 5 satellites (ex. G12 0,94075 / 0,94083 ms).
- Indispensable pour l'ionosphère (différence L1 − L2) : prochaine étape, calcul du TEC sur ces 6 GPS.
