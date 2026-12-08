# 261205 — RTK : causes des fix faux et correction

Suite de [261205_dehors](../261205_dehors/README.md) §4 : RTK temps réel à 8 % de fix, tous faux.
Antennes dehors (L1 sur CH1, L2 sur CH2), base Centipede ENSMM (≈ 200 m), conf `pocket_board_L1L2_24MHz.conf`.

## Données (`data/exp_261205_rtk/`, non versionnées)
| Fichier | Contenu |
|---|---|
| `if_ch1ch2_raw8.bin` (+ `.tag`) | 10 min, CH1 + CH2, `pocket_dump -r` (RAW8 : 1 octet = 2 canaux, 14,4 Go) |
| `base_ensmm.rtcm3`, `base.obs/nav` | base ENSMM enregistrée pendant la capture (str2str) |
| `t_debut_utc.txt`, `pocket_dump.log` | début 11:12:32 UTC, 600 s, débit stable 24,0 Mo/s |
| `<rejeu>/` | rejeu `pocket_trk` : `trk.log`, `rover.rtcm3`, `rov.obs/nav`, `sauts.txt/png`, `pp_*.pos` |
| `reference_llh.npy` | position de référence du rover (fix avant = arrière concordants à 2 cm) |

```bash
pocket_dump -t 600 -r -c software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf data/exp_261205_rtk/if_ch1ch2_raw8.bin
experiments/261205_rtk_sauts_phase/rejeu.sh p5d01 data/exp_261205_rtk/p5d01.opt -sig L2CM -prn 1-32 -rfch 2
python3 experiments/261205_rtk_sauts_phase/sauts_phase.py data/exp_261205_rtk/p5d01      # sauts par satellite
python3 experiments/261205_rtk_sauts_phase/rtk_pp.py data/exp_261205_rtk/p5d01 9 stats-eratio1=300 pos2-arlockcnt=5
```

## Résultat
| Rejeu (même fichier) | Sauts de ½ cycle (10 min) | RTK (conf actuelle) | RTK (eratio1 = 300, arlockcnt = 5) |
|---|---|---|---|
| PLL 30 Hz, DLL 0,5 | ≈ 60 | 18 fix, **tous faux** | 167 fix, **tous faux** |
| PLL 20 Hz, DLL 0,5 (`pocket_trk_bw20.opt`, utilisé jusqu'ici) | 26 | 12 fix, tous faux | 203 fix, **tous faux** |
| PLL 10 Hz, DLL 0,5 | 5 | 38 fix, tous faux | 382 fix, 379 justes, fix stable à 175 s |
| **PLL 5 Hz, DLL 0,1** (`pocket_trk_rtk.opt`) | — | — | **417 fix, 417 justes, 0 faux, fix stable à 137 s** |

« Juste » = à moins de 5 cm de la position de référence ; fix stable = suivi d'au moins 27 fix justes sur 30 s.
Temps comptés depuis la première observation, soit environ 22 s après le lancement de `pocket_trk`.
Dispersion des fix justes : 2 à 6 mm (E/N/U). Toutes les variantes à PLL étroite convergent vers la même position.

## Causes, par ordre d'importance
1. **Coups de phase brefs sur CH1 (matériel).** Les signaux de tous les satellites de CH1 disparaissent ensemble
   pendant 3 à 130 ms (médiane 7 ms) : |P| tombe à 10–30 % sur G10, G12 et G13 **à la même milliseconde**
   (`pll_commun.py`, t = 446,475 / 451,221 / 454,909 s). 179 coups en 9,5 min sur G12, par rafales
   (97 dans la minute entre 270 et 330 s de capture).
   - Pas l'USB ni les données : CH2 est dans les mêmes octets RAW8, et sa raie TCXO 1224 MHz garde amplitude et phase pendant les coups.
   - Pas le TCXO : il est commun à CH2, et la raie FX2 de CH2 (TCXO contre quartz indépendant) ne bouge pas.
     La fréquence d'horloge GNSS varie de 0,1 Hz rms d'une seconde à l'autre, comme pour la base.
   - Pas l'antenne ni le bias-T : le bruit d'antenne domine de 29 dB, et les niveaux ADC (P(|x|=3) par 100 µs) ne
     bougent pas pendant les coups (`niveaux.py`).
   - Pas l'AGC : aucun écart de niveau aux instants des sauts (comparé à des instants pris au hasard).
   - **Hypothèse principale : la PLL du LO de CH1.** Elle compare à 60 kHz (RDIV = 400, NDIV = 26257) : le bruit du
     comparateur est multiplié par N, soit 88 dB, contre 60 dB pour CH2 (RDIV = 20, NDIV = 1023). La raie FX2 de CH1 reste propre à 100 ms :
     la phase revient au même point après chaque coup, comme une PLL entier-N qui glisse puis se re-verrouille.
     Non prouvé : la broche LD (PD5) n'est pas enregistrée.
2. **Bascule de la boucle de Costas (logiciel).** Pendant un coup, la PLL de poursuite perd sa référence. Elle se
   re-verrouille sur 0 ou sur ½ cycle : saut de ½ cycle, **non signalé** (Pocket SDR ne lève le LLI que si l'erreur
   de phase dépasse 0,25 cycle à l'instant de l'époque, `sdr_pvt.c:836`). 3 à 6 s plus tard, la trame de navigation
   révèle la polarité inversée, et le satellite est coupé environ 12 s puis repris corrigé. Entre les deux, RTKLIB reçoit une phase fausse.
   Plus la PLL est large, plus elle suit les coups et plus elle bascule. Les sauts tombent aux mêmes instants à 10, 20 et 30 Hz.
3. **Code bruité (environnement).** Résidus de code DD : 2,5 à 4,9 m rms. Bruit blanc ≈ 1 m (attendu avec DLL 0,5 Hz)
   plus une dérive de ±3 à 6 m en 30 s (multitrajet près de l'antenne). Avec le poids par défaut (eratio1 = 100), les
   ambiguïtés flottantes sont mal estimées.
4. Secondaire : L2CM avec PLL 20 Hz instable (intégration 20 ms, B·T = 0,4 → C/N0 ≈ 25 dB-Hz). Avec 5–10 Hz : G12 à
   44 dB-Hz, G13 à 42 dB-Hz en L2. L1+L2 aide à 10 Hz (fix stable à 149 s) mais pas à 5 Hz : à revoir.

## Correction (fichiers nouveaux, anciens inchangés)
- `software/configs/pocketsdr/pocket_trk_rtk.opt` : b_pll 5, b_dll 0,1 (b_fll inchangés).
- `software/configs/rtklib/rtkrcv_pocket_ensmm_rtk.conf` : copie de `rtkrcv_pocket_ensmm.conf` avec
  `pos2-arlockcnt = 5` et `stats-eratio1 = 300`. Vérifié sur le rejeu : 417 fix, 0 faux.

## Limites et suite
- Validé en rejeu sur une seule capture de 10 min, pas encore en temps réel.
- Objectif « fix dès la 2e minute » : 137 s après la première observation (≈ 2 min 40 après le lancement). Pas encore atteint.
- La cause matérielle reste. Test à faire : LO de CH1 avec une fréquence de comparaison plus haute (par exemple RDIV = 20,
  NDIV = 1313 → 1575,60 MHz, IF = 180 kHz, à corriger dans `-fo`/la conf), puis compter à nouveau les coups avec `pll_commun.py`.
- Enregistrer la broche LD de CH1 (PD5) pendant une capture pour confirmer le décrochage de la PLL.

## Scripts
| Script | Rôle |
|---|---|
| `raw8.py` | lecture RAW8 (CH1 bits 0-3, CH2 bits 4-7) |
| `rejeu.sh` | rejeu `pocket_trk` sur la capture → RTCM → RINEX |
| `sauts_phase.py` | sauts de phase par satellite, sur un récepteur (dérivée seconde, médiane GPS + Galileo retirée) |
| `rtk_pp.py` | RTK `rnx2rtkp` avant/arrière, fix jugés par cohérence |
| `raies_phase.py` | phase des raies internes (TCXO, FX2) sur toute la capture ; `T_BLK=0.1` pour CH1 |
| `niveaux.py` | P(|x|=3) par 10 ms, CH1/CH2 |
| `pll_commun.py` | poursuite Costas à 1 ms de plusieurs satellites : part commune de l'erreur de phase, coups |

Figures : `raies_phase_10ms.png`, `raies_phase_100ms.png`, `niveaux.png`, `pll_commun_442s.png`, `data/exp_261205_rtk/*/sauts.png`.

## Validation en temps réel (12:04–12:11 UTC, `rtk_temps_reel_rtk.sh`, données dans `data/exp_261205_rtk/live_1304/`)
`pocket_trk_rtk.opt` + `rtkrcv_pocket_ensmm_rtk.conf`, 7 min, antenne au même endroit.
- **Phase propre** : aucun saut de ½ cycle (`sauts_phase.py`, bruit de 0,006 à 0,03 cycle sur 11 satellites). Le seul saut,
  commun à tous les satellites à t = 80 s, est le recalage d'horloge de `pocket_trk` au démarrage (« PVT EPOCH ADJUSTED »).
- **RTK non atteint** : 12 fix sur 295 époques, tous faux (0,5 à 4 m de la référence) ; le post-traitement des mêmes
  données ne fait pas mieux, même avec un masque d'élévation de 10°. Float final à 30 cm de la référence.
- Cause : **5,3 satellites utilisés en moyenne** (8 à 11 dans la capture de 11:12). E09 et E14 sont déclarés hors service
  (svh = 0x82, éphémérides de la base aussi), G23, E16 et G10 sont sous 15°. Avec 4 satellites (3 ambiguïtés),
  RTKLIB 2.4.3 fixe faux (ratio jusqu'à 665 sur un fix faux) et n'a pas d'option de nombre minimal de satellites.
- Première position de `pocket_trk` à 122 s (décodage des éphémérides) : il n'envoie aucune observation RTCM avant.
  Le délai jusqu'au fix inclut donc toujours ce démarrage à froid, absent des rejeux.

## Test du LO de CH1 comparé à 1,2 MHz (12:19:53–12:24:53 UTC, `data/exp_261205_rtk/lo1200k/`)
Conf `pocket_board_L1L2_24MHz_LO1200k.conf` (dans ce dossier) : seul changement, CH1 RDIV = 20 / NDIV = 1313 au lieu
de 400 / 26257 → F_LO = 1575,600 MHz, L1 à −180 kHz dans les échantillons (`FI=-180000` pour `pll_commun.py`).
Registres relus avant et après ; carte remise ensuite sur `pocket_board_L1L2_24MHz.conf` (registres seulement).

| | LO 60 kHz (capture de 11:12) | LO 1,2 MHz |
|---|---|---|
| Coups communs (≥ 2 satellites, `coups.py`, 3 satellites GPS) | **127 en 299 s** (25,5/min) | **0 en 269 s** |
| Erreur PLL à 1 ms (tracker 20 Hz) | 10,7 à 12,2° | 6,8 à 10,1° |
| Sauts de ½ cycle, rejeu PLL 20 Hz | ≈ 7 en 275 s (26 en 10 min) | 1 en 275 s (G15, 11° d'élévation) |
| Bruit de phase par satellite, rejeu PLL 20 Hz | 0,023 à 0,075 cycle | 0,009 à 0,044 cycle |

**Cause matérielle confirmée et supprimée** : les coups venaient de la PLL du LO de CH1 avec sa comparaison à 60 kHz.
Le RTK ne fixe pas juste sur cette capture (5,1 satellites utilisés en moyenne, contre 8,4 à 11:12 ; float bloqué entre
0,5 et 1,5 m) : c'est la limite du ciel à cette heure-là, pas la carte.

Conséquences si on adopte ce réglage : IF de −180 kHz (dans le filtre de ±2,1 MHz, E1B un peu près du bord) ;
`pocket_trk` et `pocket_dump` lisent le LO dans les registres (`.tag` : F_LO = 1575.6) ; `pocket_acq` demande `-fi -0.18`.

**Adopté comme conf standard (261205)** : `software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf` passe en CH1
RDIV = 20 / NDIV = 1313 (1575,600 MHz). Vérifié en direct : registres relus, 11 satellites suivis (G32 48,4 dB-Hz,
E06 45,3 dB-Hz) avec `pocket_trk_rtk.opt`. Copie de l'appli Android (`android_app/.../assets/conf/`) pas encore modifiée.

## Validation avec l'appli EliseSDR laptop (12:49–13:07 UTC, conf standard LO 1,2 MHz)
Conf `pocket_board_L1L2_24MHz.conf` importée dans l'appli (copie utilisateur remplacée, ancienne gardée en
`.ancien_LO_261205.bak`) ; registres relus : CH1 1313/20. Appli : PLL 5 Hz, DLL 0,25 Hz, L1CA + L2CM + E1B,
RTK GPS/GAL (2 fréquences demandées), `rtkMinAmb = 6` ; moteur RTK de l'appli : `minlock = 30`, eratio par défaut (100).
Suivi en direct des fichiers `~/EliseSDR/elisesdr_20261205_134935.pos` contre `reference_llh.npy` (antennes non déplacées).
- Float pendant ≈ 12 min (ratio 1–2,5), écart à la référence 1,9 m → 0,5 m ; trace RTK : aucun saut de cycle, aucun rejet.
- **Premier fix 13:01, fix tenu à partir de 13:02:19** : 109 fix sur 834 époques à 13:03:49, **tous à 2–3 cm de la
  référence, aucun faux**.
- Lenteur : seulement 3 GPS utilisables (G25, G29, G32) + 5 Galileo, E09/E14 hors service, résidus de code DD de
  2,5 à 7,9 m (multitrajet). Post-traitement des mêmes données : eratio 100 / minlock 30 → 305 fix faux sans le garde-fou
  `rtkMinAmb` ; eratio 300 → float à 35 cm après 1 min (3,2 m avec eratio 100).
- **Bilan final (arrêt 13:07:28)** : 1053 époques, 266 fix, **265 justes (< 5 cm), 1 faux**. Fix justes : écart moyen
  E/N/U 0,1 / 1,8 / 1,5 cm, écart-type 1,0 / 0,4 / 1,3 cm. Un épisode float vers 13:05 (G28 levant à 9°, saut GF) et
  le seul faux fix : conseil masque d'élévation 15° dans l'appli. Aucun saut de ½ cycle sur 16 min (11 sat. L1, 5 L2).

## Moteur RTK de l'appli : minlock 5 et eratio 300 (`rtk_engine.c`, 261205)
Changement : `popt.minlock = 5` (avant 30) et `popt.eratio[0] = popt.eratio[1] = 300` (avant 100 par défaut).
Testé par rejeu hôte du **code de l'appli lui-même** (`rejeu_moteur_appli/` : `rtk_engine.c` inchangé + RTKLIB patché de
l'appli, petit faux JNI ; rover = RTCM3 sorti par l'appli ou par `pocket_trk`, base = ENSMM enregistrée en même temps).
Réglages de l'appli : statique, L1+L2, masque 15°, ratio 3, antenne L2 décalée 2,5/9,7/−3,0 cm.

| Jeu de données | Ancien (30 / 100) | Nouveau (5 / 300) |
|---|---|---|
| appli 12:54–13:07 (`data/exp_261205_rtk/appli_1349`), minAmb 6 | 303 fix, 0 faux, stable à 460 s | 282 fix, 0 faux, **stable à 375 s** |
| capture 10 min `p5d01` (PLL 5, DLL 0,1), minAmb 6 | **0 fix** | **104 fix, 0 faux, 1er à 139 s** |
| capture LO 1,2 MHz `lo1200k/p5d01` (≈ 5 sat.), minAmb 6 | 0 fix | 0 fix (aucun faux) |
| les 3, **minAmb 0** | `p5d01` : 37 fix tous faux (1,6 m) ; `lo` : 36 faux | `lo` : 43 faux (jusqu'à 73 m) |
| appli, **L1 seul**, minAmb 6, sans garde | 45 fix, 0 faux | 1 faux de 18 m à 2 s → 0 avec garde 60 s |

Précision des fix justes inchangée (écart-type ≈ 1 cm). eratio 300 seul n'accélère pas (stable 460 s) ; minlock 5 seul
donne 375 s ; ensemble ils débloquent la capture `p5d01`. **Condition** : `rtkMinAmb` ≥ 6 et garde de démarrage
(`rtkFixGuardSec`) 60 s dans l'appli, sinon des fix faux passent avec peu de satellites. Le mode cinématique reste nettement
moins bon que le statique sur ces données (antenne fixe).

## Essai BeiDou B1I + Galileo E5b (261205, 14:52–15:02 UTC)
Conf `software/configs/pocketsdr/elise_L1E1B1_L2E5b_RDIV20_24MHz.conf` : CH1 LO 1568,4 MHz (24/20 x 1307, filtre 16,4 MHz,
L1/E1 à +7,0 MHz, B1I à −7,3 MHz), CH2 LO 1218,0 MHz (24/20 x 1015, filtre 23,4 MHz, L2C +9,6 MHz, E5b −10,9 MHz).
Registres relus (pocket_conf), 24,0 Mé/s. Capture RAW8 600 s : `data/exp_261205_beidou/if_raw8.bin`, base
`base_ensmm_1321_1515.rtcm3`, poursuite `rejeu_beidou.sh`.
- Poursuite (≥ 60 s) : GPS L1 5 sat. (40–46 dB-Hz), L2CM 5 (30–43), Galileo E1B 7 (38–42), **BeiDou B1I 6** (C12 C19 C20 C27
  C37 C58, 32–44 dB-Hz), E5b 2 (E05 E16, 32–34 : lobe coupé par le filtre). Le matériel reçoit BeiDou.
- **Gain RTK nul à cette heure** : la base ENSMM envoie C12 C13 C19 C20 C22 C23 C27 C28 mais **pas C37 (78°) ni C58** ;
  les BeiDou communs sont bas (C12 6°, C19 9°, C20 3°) : seul C27 (19°) passe le masque de 15°. Rejeu (moteur de l'appli) :
  aucun fix en ~8 min, avec ou sans BeiDou (capture trop courte, peu concluant).
- Hypothèse écartée : le décalage d'horloge du récepteur (Pocket SDR ne recale ses époques que par pas de 20 ms,
  `sdr_pvt.c:1399`, il reste jusqu'à ±10 ms) ne dégrade pas rtkpos : corriger les observations de ce décalage dans le
  rejeu donne moins de fix (14:21 : 0 au lieu de 73 ; 14:29 : 406 au lieu de 724).
