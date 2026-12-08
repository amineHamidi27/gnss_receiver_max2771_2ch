# 261206 — Brouillage GPS : Iridium peut-il garder le TCXO à l'heure ?

## Question
Quand le GPS est brouillé, le récepteur perd sa référence de temps et de fréquence. Les satellites Iridium
(bande 1616–1626 MHz) ne sont pas touchés par un brouilleur GPS. Peuvent-ils discipliner notre TCXO pendant
la coupure, mieux que s'il est laissé libre ?

## Méthode (brouillage **numérique**, aucune émission radio)
`run.sh [T=600] [T0=240] [T1=480]`, depuis la racine du dépôt, appli fermée :
1. capture de T s, conf `elise_IRIDIUM_24MHz.conf` : CH1 = Iridium, CH2 = GPS L1 (carte reconfigurée,
   EEPROM non modifiée) ;
2. extraction des salves Iridium ring alert de CH1 (`iri_extract.py`, `iri_bursts.py` de
   [261205_geoloc_qdg](../261205_geoloc_qdg/)) ;
3. `pocket_trk` sur la capture propre : vérité (erreur du TCXO, position) ;
4. `jam_gr.py` (GNU Radio) ajoute un brouilleur CW balayé (±2 MHz en 10 µs) à **CH2 seulement**, entre T0 et
   T1, par paliers de J/N de 0 à 35 dB (30 s par palier), directement dans le fichier ;
5. `pocket_trk` sur la capture brouillée ;
6. `jam_iridium.py` : disponibilité du GNSS, et erreur du TCXO pendant la coupure, libre ou discipliné
   par Iridium ;
7. les I/Q vont à la corbeille (résultats gardés dans `data/exp_261206_2000_brouillage/`, hors Git).

Le décalage de fréquence de chaque salve Iridium donne celui du TCXO, une fois le Doppler du satellite retiré
(orbites TLE, position fixée avant le brouillage). Les décalages propres à chaque satellite sont appris
**avant** le brouillage seulement, contre le GNSS propre.

## Résultats (capture du 06/12, 600 s, brouillage de 240 à 480 s)

**GNSS sous brouillage :** une position par seconde jusqu'à J/N = 5 dB, 0,6 par seconde à 10 dB, plus rien
à partir de 15 dB. Retour environ 1 min après la fin du brouillage.

**Erreur du TCXO pendant les 4 min de brouillage**, comparée à la vérité GNSS :

| Méthode | rms | max | Erreur de temps après 240 s |
|---|---|---|---|
| TCXO laissé libre | **1,11 ppb** | 1,79 ppb | −175 ns |
| Iridium, un seul décalage pour tous les satellites | 5,42 ppb | 8,36 ppb | −903 ns |
| Iridium, fenêtre de 60 Hz, salves ambiguës rejetées | 5,12 ppb | 7,20 ppb | −848 ns |
| **Iridium + décalage propre à chaque satellite** | **2,03 ppb** | 3,17 ppb | **−131 ns** |

- La calibration par satellite divise l'erreur Iridium par 2,7. Les sauts de 5 ppb venaient du passage d'un
  satellite à l'autre (IRIDIUM 108 à −3,0 ppb, 147 à −1,7 ppb, 155 à +1,3 ppb).
- Le résultat ne dépend pas du réglage : avec des fenêtres de 40 à 100 Hz et 5 à 20 salves minimum par
  satellite, le rms reste entre 1,9 et 2,5 ppb.
- **Sur 4 min, le TCXO libre reste meilleur en fréquence.** L'erreur de temps Iridium devient comparable
  (−89 à −234 ns selon le réglage, contre −175 ns), sans être meilleure.

Figures : `data/exp_261206_2000_brouillage/brouillage.png`, `brouillage_cal.png` (hors Git).

## Conclusion
Iridium ne remplace pas encore le GPS pour une coupure courte. La limite est le bruit de fréquence de chaque
salve (±2 à 3 ppb d'une fenêtre de 60 s à l'autre), mesuré sur le seul préambule.

## Suite
- Mesurer la fréquence sur toute la salve (3 à 10 fois moins bruité sur les trames IRA).
- Une coupure plus longue, où la dérive du TCXO libre domine.
