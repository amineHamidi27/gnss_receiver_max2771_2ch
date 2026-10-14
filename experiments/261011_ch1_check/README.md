# 2026-10-11 — Vérification des voies : antenne sur CH2, L1 et bande basse

Antenne active L1/L2 **dehors**, branchée sur **CH2**. Captures de 4 s (`data/acq_261011/`, hors Git).

## 1. CH1 sans antenne
Balayage du LO de CH1 1450–1620 MHz (LNA haut, gain 40, `ch1_sweep.log` / `ch1_sweep.png`) :
**plat au plancher (0,5–0,6 %)**, contre 10–34 % le 2026-10-09 avec l'antenne sur CH1. Normal ici :
l'antenne était sur CH2. Une capture de 45 s sur CH1 à 12 MHz ne contenait aucun satellite (supprimée).

## 2. CH2 en L1 (`pocket_board_L1L1_24MHz.conf`)
Notre acquisition (`acquire_l1ca.m`) : 6 GPS, métriques **78.8 / 74.3 / 56.5** (PRN 24, 13, 12),
14.9 / 11.8 / 9.8 (PRN 23, 15, 10). CH1 : bruit seulement (≈ 5.6).

## 3. CH2 en bande basse
| Conf | LO CH2 | GLONASS G2 | GPS L2CM |
|---|---|---|---|
| `pocket_board_L1_L2G2_24MHz.conf` (filtre 23,4 MHz) | 1237.86 MHz | k=0 **43.0**, k=1 **39.0**, k=6 **37.6** dB-Hz (bruit ≈ 33.5) | PRN 24 **42.7**, PRN 12 **37.4** dB-Hz |
| `pocket_board_L1L2_24MHz.conf` (filtre 4,2 MHz) | 1227.60 MHz | — | PRN 24 **41.8**, 12 **41.4**, 13 **40.1**, 10 **39.5** dB-Hz (bruit ≈ 26) |

(`pocket_acq`, L2CM 40 ms, G2CA 10 ms.) **CH2 reçoit GPS L2C et GLONASS G2 en même temps** avec la conf
L2+G2 ; L2 y est au bord du filtre (≈ 4 dB de moins sur PRN 12 que la conf centrée sur L2).

## 4. Signe du Doppler : corrigé dans notre code
Le spectre du MAX2771 est **inversé** : Pocket SDR lit les fichiers `INT8X2` comme **I − jQ**
(`sdr_rcv.c` : « int8 x 2 complex (Q-inverted) » ; en direct, Q décodé avec le signe opposé à I).
Notre code lisait I + jQ, d'où un Doppler de signe opposé (PRN 24/13/12 : −1250/−3250/−3500 Hz
contre +1382/+3233/+3571 Hz chez Pocket SDR).

Corrigé (I − jQ) dans `read_gnss.m`, `lire_spectre.m/.py` et les outils Python `phase_check`,
`iridium_detect`, `check_spectrum`, `live_spectrum`, `diag_gnss`. Les applis Android/Linux ne sont
pas concernées : leurs traitements utilisent les échantillons déjà convertis par Pocket SDR.
Non modifiés : les graphes GNU Radio (`interleaved_char_to_complex`, `software/acquisition/gnuradio`).

| Capture | Notre code (corrigé) | Pocket SDR |
|---|---|---|
| 24 MHz, 2026-10-11 | PRN 24 +1250, 13 +3250, 12 +3500 Hz | +1382, +3233, +3571 Hz |
| 12 MHz, 2026-10-08 | PRN 9 −1750, 11 −250 Hz | −1566, −367 Hz |

**Exception : la conf 4,092 MHz** (diviseur d'horloge fractionnaire, hors spécification de l'IFCLK du
FX2) donne un spectre inversé dans l'autre sens : PRN 9 à +1569 Hz (4,092 MHz, 10:54) puis −1566 Hz
(12 MHz, 11:00), impossible pour un satellite en 6 min. Cette conf n'est plus utilisée.

## 5. Autres corrections de notre code MATLAB
- `acquire_l1ca.m` : seuil **adaptatif** (`max(thr, 1,5 × médiane des métriques)` dès 8 PRN cherchés)
  au lieu de 2,5 fixe. 24 MHz : 6 satellites (les 6 réels) ; 12 et 4 MHz du 08/10 : PRN 9 et 11
  seulement (avant : 27 et 21 « satellites » dans le bruit).
- `codeless_detect.m` : zone exclue autour de 0 Hz portée à ±300 Hz et recherche limitée à
  |df| ≤ 10 kHz. 24 MHz : df = +3240 Hz = PRN 13 (Pocket SDR +3233 Hz). Sur les captures faibles du
  08/10, les pics (+2410, +1627 Hz) ne correspondent à aucun satellite : limite de la méthode (raies
  parasites et leurs images I/Q, élevées au carré).
