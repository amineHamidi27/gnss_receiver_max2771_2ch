# 261205 — Test dehors (suite du banc intérieur)

Antennes dehors (L1 sur CH1, L2 sur CH2), carte reconfigurée à chaque utilisation avec
`software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf`. Suite de [261205_banc_interieur](../261205_banc_interieur/README.md).

## 1. Acquisition (capture de 20 s, supprimée après analyse)
```bash
pocket_dump -t 20 -c software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf ch1.bin ch2.bin
pocket_acq -sig L1CA -prn 1-32 -tint 10 -toff 1 -fmt INT8X2 -f 24 -fi 0 ch1.bin   # acq_ch1_L1CA.txt
pocket_acq -sig E1B  -prn 1-36 -tint 8  -toff 1 -fmt INT8X2 -f 24 -fi 0 ch1.bin   # acq_ch1_E1B.txt
pocket_acq -sig L2CM -prn 1-32 -tint 20 -toff 1 -fmt INT8X2 -f 24 -fi 0 ch2.bin   # acq_ch2_L2CM.txt
```
Plancher de bruit : ≈ 34–35 dB-Hz (L1, 10 ms), ≈ 30 dB-Hz (L2CM, 20 ms).

- **L1 C/A (CH1)** : PRN 24 (50,2), 23 (44,4), 12 (43,8), 13 (42,8), 10 (38,6), 15 (36,0) dB-Hz.
- **E1B (CH1)** : E06 (41,1), E09 (40,1), E31 (39,1) dB-Hz.
- **L2CM (CH2)** : 6 PRN, tous vus aussi en L1 :

| PRN | C/N0 L1 | C/N0 L2 | Doppler L2 − 0,779 × L1 | Code L1 / L2 (mod 1 ms) |
|---|---|---|---|---|
| 13 | 42,8 | 42,3 | −80 Hz | 0,93479 / 0,93475 |
| 24 | 50,2 | 41,7 | −21 Hz | 0,11796 / 0,11796 |
| 23 | 44,4 | 40,9 | −3 Hz | 0,02300 / 0,02308 |
| 10 | 38,6 | 39,7 | +7 Hz | 0,41629 / 0,41633 |
| 15 | 36,0 | 37,9 | +32 Hz | 0,86075 / 0,86079 |
| 12 | 43,8 | 36,7 | −10 Hz | 0,95108 / 0,95108 |

Phases de code identiques à 0,08 µs près et Doppler dans le rapport 1227,60/1575,42 : CH2 reçoit bien les mêmes satellites
que CH1, avec la même horloge. L'écart de −80 Hz sur PRN 13 reste dans 2 pas de la grille Doppler L1 (50 Hz à 10 ms).

## 2. TCXO par biais d'horloge GNSS (`trk_tcxo.log`, `derive_tcxo.png`)
```bash
pocket_trk -c software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf -opt software/configs/pocketsdr/pocket_trk_bw20.opt \
    -sig L1CA -prn 1-32 -sig E1B -prn 1-36 -log trk_tcxo.log        # 360 s, en direct depuis la carte
python3 tools/derive_tcxo.py trk_tcxo.log --png derive_tcxo.png
```
201 positions (point isolé, 5 à 9 satellites) sur 206 s :

| Mesure | Valeur |
|---|---|
| Erreur de fréquence | **+3,3 ppb** (+0,08 Hz à 24 MHz, +5 Hz de Doppler commun à L1) |
| Dérive | −0,97 ppb/min ; pentes par fenêtre de 60 s : +4, +2, +2 ppb |
| ADEV | 1,3·10⁻⁸ (1 s), 6,2·10⁻⁹ (10 s), 1,8·10⁻⁹ (50 s) |
| Résidu du biais | 36,5 ns rms |

- Le 261015, la même mesure donnait −104 ppb : écart de 107 ppb en 7 semaines (température, vieillissement), bien dans la
  tolérance d'un TCXO (±0,5 à 2 ppm).
- L'ADEV décroît en 1/τ : à court terme c'est le bruit des pseudo-distances (36,5 ns) qui domine, pas le TCXO. Ces valeurs
  sont des majorants.
- Pas de saut de biais : les petits sauts de 50 à 100 ns suivent les changements de satellites utilisés.

## 3. USB pendant le tracking
360 s de streaming en continu sans erreur USB (le log ne contient que des erreurs de navigation normales : PVT avant
les éphémérides, 9 erreurs de parité LNAV, 5 pertes de signal), et la carte est restée sur le même Device (Bus 003 Device 007).
Ce n'est pas encore le test de 10 min prévu, mais rien n'a décroché pendant ces 6 min.

## 4. RTK temps réel (base Centipede ENSMM, `rtk_tmp.sh`, tout dans /tmp)
`pocket_trk` (L1CA + E1B, `pocket_trk_bw20.opt`) → RTCM3 → `rtkrcv` (`rtkrcv_pocket_ensmm.conf`, statique, fix-and-hold,
ratio 3) ; flux rover et base copiés pour le post-traitement. 5 min 10 s (10:53:37 → 10:59:25 UTC).
`rtkrcv` doit avoir un terminal : lancé via `script -qfc` (sinon « console open error »).

| | Fix | Premier fix |
|---|---|---|
| Temps réel (GPS + Galileo) | 24/310 époques (8 %), par paquets de 2 à 6 s | 10:54:24 (≈ 1 min 50 après le lancement) |
| Post-traitement, mêmes options | 28/348 (8 %) | idem |
| GPS seul | 110/321 (34 %) | idem |

**Les fix sont faux** : positions fixées dispersées de 1 à 2,6 m (std E/N/U) et jusqu'à 8 m en horizontal, écart avant/arrière
jusqu'à 15 m. Objectif « fix à la 2e minute » non atteint.

Cause (`dd_phase.py`, GPS, référence G24) :
- Double différence rover/base moins géométrie : **sauts de ±0,5 cycle** (et ±1 cycle) sur toutes les paires, non signalés par le LLI.
- Même calcul sur un seul récepteur (dérivée seconde de la différence entre satellites) : **rover** 0,07 à 0,54 cycle rms avec des
  sauts de ±0,4 à ±1,7 cycle ; **base** 0,015 à 0,028 cycle rms, aucun saut. Les sauts viennent de notre carte.
- Les sauts tombent aux mêmes instants sur plusieurs satellites (t ≈ 10, 155, 180, 246–251, 264 s) : une perturbation commune
  (LO / TCXO / alimentation ?) pousse certains canaux au-delà de ±90°, où la boucle de Costas glisse d'un demi-cycle.
- Pocket SDR ne lève le LLI que si l'erreur de phase dépasse 0,25 cycle **à l'instant** de l'époque, ou pendant les 2 premières
  secondes (`sdr_pvt.c:836`) : un glissement entre deux époques passe inaperçu, et RTKLIB le prend pour une vraie mesure.
- Galileo aggrave (8 % contre 34 %) ; E09 et E14 sont écartés (svh = 0x82, dans les éphémérides de la base aussi).
- G15 (51° d'élévation, et non bas sur l'horizon) : −164 cycles à t = 264 s, code-phase 14 m rms.

Hypothèse principale : perturbation de phase commune côté carte, et non bruit thermique (à 43 dB-Hz, PLL 20 Hz, T = 1 ms, la gigue
thermique vaut ≈ 2°). Cohérent avec les « sauts de phase » du 261003, qui avaient conduit à passer la PLL à 20 Hz.
Test décisif : capture IF de CH1 (2 min = 5,8 Go), puis suivi de la phase de la raie TCXO 1584 MHz (`tcxo_raies.py`) aux instants
des sauts, et rejeu de `pocket_trk` avec plusieurs bandes de PLL.

Suite et causes : [261205_rtk_sauts_phase](../261205_rtk_sauts_phase/README.md).
