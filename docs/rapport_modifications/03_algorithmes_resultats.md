# 03 : Algorithmes, résultats, code de l'application et articles

Projet EliseSDR : carte 2 x MAX2771 + FX2LP, cœur Pocket SDR v0.20, RTKLIB 2.4.3 b34, application Android/Linux.
Ce chapitre suit la règle « preuve d'abord » : chaque chiffre renvoie à un fichier du dépôt, ou au journal de session
quand aucun fichier de résultats n'existe (repère **[J aaaa-mm-jj]**, voir la liste des sources en fin de document).
Aucune coordonnée absolue n'est donnée, seulement des écarts à une référence.
Les modifications du cœur Pocket SDR et de RTKLIB (`pocketsdr/src`, `rtklib/src`, `rtk_engine.c`, `slip_tdcp.c`, harnais
`rtk_replay.c`) sont décrites dans `01_pocketsdr_modifications.md` et `02_rtklib_modifications.md` ; ici on ne montre que
les algorithmes, les résultats et le code côté application.

Conventions :
- **faux fix** = solution FIX à plus de 5 cm (3D) de la référence, comme dans tous les fichiers `RESULTATS*`.
- **nf=1** = L1 seul, **nf=2** = L1 + L2 (ou E5b) ; **cin** = mode cinématique, **stat** = statique.
- **B0** = RTKLIB 2.4.3 d'origine rejoué avec le harnais `app/src/test/native/rtk_replay.c`.
- Statut : **actif par défaut** / **option** (interrupteur dans l'application, désactivé par défaut) / **rejeté** / **ouvert**.

---

## 1. Matériel et chaîne de mesure (bref)

| Élément | Fait mesuré | Source |
|---|---|---|
| Carte | 2 x MAX2771 (CH1 = U1, LNA bande haute ; CH2 = U2, LNA bande basse), TCXO 24 MHz commun, FX2LP en USB 2.0, échantillons 2 bits I/Q | `tools/gen_elise_confs.py:3-8` |
| PLL des MAX2771 | toujours en integer-N : la PLL fractionnaire empêchait toute réception sur CH2 | `tools/gen_elise_confs.py:7` |
| Antennes | deux patchs : J1 (CH1) reçoit L1/E1/B1, J4 (CH2) reçoit L2/E5b. Elles sont à environ 10 cm l'une de l'autre. Vecteur L1 -> L2 mesuré : E +2,5 / N +9,7 / U -3,0 cm | `data/l2_fit_1022/elise.atx` (bloc `ELISE2ANT`, G02 : N 97, E 25, U -30 mm) |
| Bande de l'antenne J4 (balayage du bruit de ciel, AGC coupée) | J4 passe de **1210 à 1250 MHz** (niveau > 0 dB relatif) ; -6,9 dB à 1205, -3,9 dB à 1255, -14,4 dB à 1270 (B3), -15,8 dB à 1280 (E6), -16,4 dB à 1175 (L5). Apport de l'antenne : +20,6 dB à 1225 MHz | `data/ant_sweep/bilan.csv`, outil `tools/ant_sweep.py` |
| Conséquence | E6 (HAS), B3 et L5 ne sont pas reçus avec ces antennes : il faut une antenne multibande | `data/ant_sweep/bilan.csv`, `articles/26_*.md` |
| USB-C | R28 et R29 (5,1 kΩ) sont les résistances des broches CC1/CC2 du connecteur USB-C. Une seule est montée. Avec un câble USB-C <-> USB-C, la carte n'est alimentée que dans un sens (carte invisible pour `lsusb` dans l'autre sens) | `hardware/sdr_board_max2771/kicad/pcb.kicad_sch:13443-13454` (R28 5.1K), `:20602-20613` (R29 5.1K) ; montage d'une seule résistance : [J 2026-10-28] |
| 3 bits contre 2 bits | Le format 3 bits réel fonctionne, mais le C/N0 ne change pas : -0,26 dB en moyenne sur 4 satellites L1, ±0,5 dB en L2C. On garde 2 bits | [J 2026-10-28] (pocket_dump 5 s + pocket_acq) |

### Simulations LTspice (`ltspice_simu/README.md`, `resultats.txt`)

| Simulation | Résultat | Conséquence |
|---|---|---|
| Entrée RF CH1 (L1) | Le schéma KiCad court-circuite C1 par L1, alors que le PCB est correct (C1 470 pF en série). RL 10-12 dB et perte d'environ 0,4-0,5 dB (cas 3, impédance LNA ajustée sur le datasheet) | Corriger le schéma (le PCB est bon) |
| Entrée RF CH2 (L2/L5/E5b/B3I) | Perte vers le LNA de 0,2 à 0,5 dB ; écart L2 / L5 ≤ 0,07 dB | Le réseau d'adaptation n'explique pas le L5 faible ; la cause est l'antenne (confirmé par `ant_sweep`) |
| Bias-tee | 4,964 V à l'antenne pour 20 mA (chute de 36 mV) ; fuite RF -58 à -62 dB | Rien à corriger |
| PLL du synthétiseur | fcomp = 60 kHz : bande de 7,0 kHz, **marge de phase 25,8°** (L1, ICP = 0), de 26 à 41° selon les cas | Proposition : C6 = 4,7 nF (58-65°), à valider en mesure |
| TCXO -> XTAL | 0,792 Vpp, mais 0,398 Vpp si un instrument 50 Ω est branché sur J2 (< 0,5 Vpp requis) | Mesurer J2 avec une sonde 10x |
| Quartz FX2 | +30 à +232 ppm selon la capacité parasite ; mesuré +331 ppm (24,007949 MHz) | Sans effet sur l'USB ; explique une famille de raies parasites |

---

## 2. Problèmes rencontrés et algorithmes utilisés

Chaque fiche suit le schéma : problème -> cause trouvée (avec la mesure) -> algorithme ou solution -> résultat chiffré -> statut.

### 2.1 Décalages fractionnaires L2 par satellite -> décalage d'antenne L2 (PCO à deux antennes)

- **Problème.** En L1+L2, le RTK ne fixe pas ou fixe faux. La double différence (DD) de phase L2 garde un résidu non entier, constant pendant une session et différent pour chaque satellite. En L1, ce résidu est d'environ 0. Exemple : G12 -0,35, G10 +0,35, G23 +0,39 cycle [J 2026-10-21].
- **Cause trouvée, par élimination mesurée :**
  1. La base est hors de cause : trois bases (deux F9P et un UM980) donnent les mêmes décalages, à 0,02 cycle près (G12 : -0,35 / -0,34 / -0,33) [J 2026-10-21] (`tools/l2_ddfrac.py`).
  2. Le logiciel est hors de cause : le même signal brut, traité deux fois avec des départs différents, donne des phases identiques à 0 ou 0,5 cycle près (`data/if_l2test_1022/adrdiff.py`) [J 2026-10-21].
  3. La table de décalages change d'un jour à l'autre (jusqu'à 0,76 cycle sur G28), donc une table fixe est inutilisable [J 2026-10-20].
  4. **Cause : les antennes L1 (J1) et L2 (J4) sont à deux endroits différents.** Chaque satellite voit l'écart sous un angle différent : `ΔΦ_L2 = u·b / λ2`. Quand on échange les antennes, la distance reste la même (9,2 puis 9,5-10 cm) et le sens s'inverse, comme prévu [J 2026-10-22].
- **Algorithme.** `tools/l2_antfit.py` cherche sur une grille le vecteur `b` (ENU) qui ramène tous les résidus DD L2 à un entier. Coût : `Σ 1 - cos(2π résidu)`. Le vecteur est ensuite déclaré à RTKLIB comme offset de centre de phase de l'antenne sur la fréquence 2 (`pcvr[0].off[1]`, voir 02). Dans l'application, ce sont trois champs E/N/U en cm (section 4).
- **Résultat.** `b ≈ E +0,025 N +0,097 U -0,030 m`, ajusté sur 4120 mesures. Le résidu passe de 0,146 à 0,079 cycle rms. En rejeu de la même session de 20 min, le statique passe de **44 % de fix avec 37 faux** (L1+L2 sans correction) à **65 % de fix avec 2 faux**, et le cinématique de 20 % à 29 % [J 2026-10-22]. Le vecteur a été réajusté sur le 27/10 et vaut à peu près la même chose (E +1..+4,5, N +9..+11 cm) (`data/rtk_live_1027/RESULTATS_N2_live.md`). Contrôle indépendant dans l'analyse TEC : avec la correction, l'écart de forme du 25/10 baisse de 0,119 à 0,105 TECU (`data/iono/RESULTATS_iono.md` §4.3).
- **Statut.** **Option, réglée par l'utilisateur** : bouton « Use 2026-10-22 measurement » ; valeur 0/0/0 par défaut (`SettingsStore.kt`). Limite : le vecteur suppose que la plaque ne tourne pas. Il faut le remesurer si les antennes bougent l'une par rapport à l'autre. La table L2 par satellite (`rtkL2Corr`), essayée avant, est conservée en mode expérimental mais remplacée par l'offset dès que celui-ci est non nul (`RtkEngine.kt`).

### 2.2 Sauts de cycle non signalés -> détecteur TDCP

- **Problème.** Faux fix en cinématique L1+L2 le 22/10 : 24 époques > 5 cm, erreur max 0,146 m (`data/l2_fit_1022/RESULTATS_tdcp.md` §4). Le 25/10, un saut de 3 m, puis un faux fix à 25 cm [J 2026-10-25].
- **Cause trouvée.** `tools/slip_audit.py` suit la DD de chaque satellite par rapport à une position connue. Le 22/10, il compte **42 sauts non signalés** dans le bit LLI, dont 16 demi-cycles L2. Pendant une session propre, il n'en trouve qu'un seul [J 2026-10-25]. Le 25/10, `tdcp_slip.py` voit G12 sauter de +7,4 puis +22,8 cycles en L1 à 15:25:32. G12 et G13, presque au zénith, sont faibles : le zénith est masqué à cet emplacement [J 2026-10-25].
- **Algorithme (TDCP, phase différenciée dans le temps, rover seul).** Entre deux époques, `z = λL - ρ + c·dts`, et la différence de `z` vaut `-u·dx + dclk`. On ajuste `dx` et `dclk` sur L1 (au moins 5 satellites), puis on teste L2 avec les mêmes `dx` et `dclk`. Si `|résidu| > 0,05 m`, le code pose `LLI |= 1` et RTKLIB remet l'ambiguïté à zéro. Le **mode 1, « consensus »**, cherche le plus grand sous-ensemble cohérent de satellites (énumération des quadruplets). Il corrige un défaut du mode glouton : à 14:26:50, le fort levier de G15 lui faisait marquer de mauvais satellites (`RESULTATS_tdcp.md` §2). Masque d'élévation abaissé de 15° à 5°, car à 15° il ne restait que 4 satellites le 25/10 et le détecteur ne vérifiait rien [J 2026-10-25]. Prototype : `tools/tdcp_slip.py` ; code C : `slip_tdcp.c` (voir 02).
- **Résultat** (`RESULTATS_tdcp.md` §4). Cinématique nf=2 : 322 fix / **24 faux** -> 288 fix / **3 faux** (seuil 0,05 m) ou 285 / **0 faux** (0,03 m). L'erreur max passe de 14,6 à 4 cm. Statique nf=1 : 617 -> 640 fix, 0 faux. Statique nf=2 : sans effet sur les 3 faux fix de démarrage (voir 2.5). GPS+Galileo dans le même ajustement : résultats mitigés (cinématique nf=2 : 10 faux), donc GPS seul par défaut. Coût : +0,16 s pour 1320 époques.
- **Statut.** **Actif par défaut** (`rtkTdcp = true`, seuil 0,05 m, mode 1 : `RtkEngine.kt`).

### 2.3 Mauvais fichier d'aide à l'acquisition

- **Problème.** Le 22/10, l'application perd les satellites et le C/N0 baisse d'environ 15 dB. Pocket SDR seul, sur le même signal brut, suit G12 et G13 à 47 dB-Hz [J 2026-10-22].
- **Cause trouvée.** `.pocket_navdata.csv` (dernier fix et dérive d'horloge, utilisés pour l'acquisition assistée) contenait un fix faux : position à 351,9 m de la vraie, dérive -1,355e-6. L'aide visait donc environ 1,5 kHz à côté, d'où des accrochages sur des lobes secondaires [J 2026-10-22].
- **Solution.** Le fichier a été mis de côté (`linux_app/elisesdr-desktop/.pocket_navdata.csv.mauvais_fix_20261022_1715`) et l'application repart en recherche complète.
- **Résultat.** Réception normale au redémarrage [J 2026-10-22].
- **Statut.** **Ouvert côté code.** Les protections proposées ne sont pas implémentées : ne pas sauvegarder un fix avec moins de 6 satellites ou |dérive| > 0,5 ppm, et abandonner l'aide si plusieurs satellites aidés décrochent.

### 2.4 Retard de groupe des filtres FI -> calibration du DCB récepteur

- **Problème.** Le DCB récepteur P2-P1 estimé par l'analyse ionosphérique change d'une session à l'autre : +2,8 / -0,3 / **+93,0** / +13,0 ns (`data/iono/RESULTATS_iono.md` §4.1). On a d'abord supposé un décalage aléatoire entre canaux au démarrage.
- **Cause trouvée.** `tools/ch_delay.py` mesure le retard CH2 - CH1 avec les deux canaux sur L1, sur les mêmes satellites C/A. Le retard est stable entre reconfigurations et rebranchements (±7 ns), mais il dépend de la **largeur du filtre FI** (FBW) et de la position du signal dans le filtre (`data/chdelay/*.csv`). Retards par rapport au filtre de 4,2 MHz, signal centré : 8,7 MHz **-74 ns**, 16,4 MHz **-100,3 ns**, 23,4 MHz **-116,2 ns** ; signal décalé : de -94,5 à -116,4 ns (`tools/iono_tec.py:501-507`, `FILTER_DELAY_NS`). La table prédit environ +99 ns pour la conf L1B1 (CH1 16,4 MHz, CH2 4,2 MHz), et le ciel donnait +93 ns : accord à 6 ns près [J 2026-10-26].
- **Algorithme.** `DCB_conf = retard(FBW_CH2, décalage L2) - retard(FBW_CH1, décalage L1)`, en prenant la mesure la plus proche dans la table. La correction est appliquée à la pseudodistance dans le cœur (`sdr_pvt.c`, voir 01). L'application lit FBW dans le fichier de conf (`Signals.confFbw`, section 4).
- **Résultat.** En direct, avec la même conf L1B1, l'écart médian C2S - C1C passe de **+30,8 m** (26/10, sans correction) à **+3,8 m** (27/10, avec correction), pour une correction attendue de -28,6 m [J 2026-10-27]. Dans `iono_tec.py` (méthode C), les confs à signaux centrés donnent +5,0 et -0,7 TECU d'écart au GIM [J 2026-10-26].
- **Statut.** **Actif** (lu automatiquement dans la conf). Le RTK n'est pas touché : le biais se simplifie dans les DD. La combinaison sans ionosphère, elle, l'absorbe dans l'horloge (`data/ppp/RESULTATS_ppp.md` §2).

### 2.5 Faux fix : méthodes tirées des articles (M1, M2, M3), N1, N2, minimum d'ambiguïtés, garde de démarrage

Banc commun : `data/l2_fit_1022` (22 min, 1320 époques) et `data/rtk_valid_1025` (12 min). Toutes les extensions sont **désactivées à zéro** et redonnent exactement RTKLIB 2.4.3 (sorties identiques, md5 identiques : `RESULTATS_N1_N2.md` §5).

| Méthode (article) | Principe | Résultat chiffré (source) | Statut |
|---|---|---|---|
| **M1a** χ² en position (#08) | refuser le fix si `(x_fix-x_float)' Pf⁻¹ (…) > 11,34` | statique nf=2 : 718 -> 42 fix ; les 3 faux à 10,5 m passent quand même (`RESULTATS_methodes_articles.md` §4.2) | **rejeté** (covariance du flottant mal calibrée) |
| **M1b** cohérence sur N = 3 époques (#08) | fix sorti seulement après 3 candidats cohérents | -1 à -3 % de fix ; 2 des 3 faux de démarrage supprimés ; aucun effet sur les épisodes longs (§4.3) | rejeté (redondant avec M1c) |
| **M1c** garde de démarrage 60 s (+ ≥ 6 DD) | pas de fix pendant 60 s | **seule méthode avec un gain net** : supprime le faux fix de 10,5 m de statique nf=2 (14:14:55) pour 3 fix perdus sur 718 ; 120 s = 60 s (§4.1) | voir 2.6 |
| **M2** PAR, ambiguïtés partielles (#08, #10) | retirer des satellites jusqu'à 5 DD (par élévation, résidu ou variance) | **négatif** : cin nf=2 de 24 à 142 faux (par résidu), erreurs de 5 à 12 m ; neutre avec un ratio de 8 sur les sous-ensembles (§4.4) | **rejeté** |
| **M3** modèle à queues lourdes (#11, #09) | résidus DD mesurés : kurtosis phase 2133 (L1) / 1420 (L2), code 8,9 / 5,1 ; σ robuste phase 0,76 cm contre ~6 cm dans le modèle RTKLIB | plus de fix (statique nf=2 : 54 -> 60 %) mais plus de faux en cinématique (nf=2 : 24 -> 60) (§1, §4.5) | rejeté comme défaut |
| Ratio 4 (réglage existant) | seuil `thresar` 4 au lieu de 3 | cin nf=2 : 24 -> 1 faux, mais 24 -> 10 % de fix (§4.6) | option (liste « Ratio threshold ») |
| **N1** exclusion de satellite type demo5 (#25) | essai d'AR sans un satellite quand le fix échoue | faux fix ×2,4 : de 261 à 632 sur 8 scénarios ; nf=2 de 26 à 176 (`RESULTATS_N1_N2.md` §6) | **rejeté** |
| **N2** pondération C/N0 du code (#18, #19) | `var += k·10^(-(C/N0-45)/10)`, avec k = 4,8 (L1) et 2,5 (L2) m², ajustés sur les résidus (R² 0,98-0,99, la phase n'en dépend pas) | sur 8 scénarios : faux de 261 à 166, fix de 2573 à 2715 (`RESULTATS_N1_N2.md` §3). Sur données nouvelles (27/10, 17 min) en L1 seul : **-29 % de faux fix (cin), -40 % (stat)** ; L1+L2 : 1er fix cinématique 357 -> **134 s**, mais 2-3 faux fix de 10-12 cm (`rtk_live_1027/RESULTATS_N2_live.md`, test 2) | **option** (« C/N0 weighting (experimental) », désactivé par défaut) |

**Minimum de 8 ambiguïtés (cause du faux fix de 0,45 m).**
- Le 27/10, en direct, l'application tient un faux fix répété au même endroit : E -0,29 / N -0,07 / U +0,33 m, soit environ 0,45 m. Le rejeu le reproduit, toujours avec **ns = 6** et un ratio de 3,6-3,8.
- On a écarté E5b (même faux fix sans E7I) et l'offset L2 (même faux fix avec 3 vecteurs différents).
- **Cause : résolution d'ambiguïté avec trop peu de DD.**
- Garde `minnb` en statique nf=2, sur la fenêtre 1 du 27/10 : minnb 0 donne 19 fix, tous faux ; minnb 6 donne encore 19 faux ; **minnb 8 donne 0 fix et 0 faux**. Sur la fenêtre 2 : 683 -> 608 fix, toujours 0 faux. Le 22/10 et le 25/10 perdent peu de fix (`rtk_live_1027/RESULTATS_N2_live.md`, dernière section).
- Le 28/10, en rejeu statique (`rtk_live_1028/RESULTATS.md`) :

| Config | fix | faux | max |
|---|---|---|---|
| sans les deux | 89 | 18 | 0,55 m |
| min 8 | 41 | 0 | 0,016 m |
| C/N0 | 235 | 10 | 1,23 m |
| min 8 + C/N0 | 225 | 0 | 0,020 m |

  La combinaison des deux est la meilleure : 5x plus de fix que min 8 seul, sans faux fix.
- **Statut : actif par défaut** (`rtkMinAmb = 8`).

### 2.6 Garde de démarrage (désormais superflue)
- **Algorithme.** Aucun FIX pendant les `fix_guard_s` secondes qui suivent le démarrage du RTK : la solution est rendue en FLOAT (voir 02).
- **Résultat.** La garde supprime le faux fix de démarrage de 10,5 m en rejeu (2.5). Le 28/10 à 14:42, avec la **garde coupée** et min 8 actif : **0 faux fix** sur deux démarrages (`data/rtk_pll5_1028/RESULTATS.md`). Le minimum de 8 ambiguïtés suffit donc.
- **Statut.** **Actif par défaut (60 s)** dans le code (`rtkFixGuardSec = 60.0`), réglable de 0 à 120 s. Mesure du 28/10 : inutile avec min 8, et elle retarde le premier fix de 60 s. Mettre 0 par défaut reste à décider.

### 2.7 Wide-lane d'abord (Melbourne-Wübbena), sans gain
- **Algorithme.** On moyenne le Melbourne-Wübbena par arc. Si la DD WL est proche d'un entier (≤ 0,15 cycle, erreur-type ≤ 0,12), on ajoute la pseudo-observation `N1 - N2 = entier` sur une copie du filtre, puis LAMBDA.
- **Résultat.** Les réglages par défaut ne changent rien : statique dehors 57,4 % contre 57,3 %. Plus on relâche les seuils, pire c'est (statique de 57,4 à 31,2 % ; faux fix cinématique live28 de 69 à 95).
- **Causes mesurées.**
  - Bruit de code d'environ 2 cycles WL par époque : seules 26 offres sur 1592 ont une erreur-type < 0,12.
  - Biais L2C (rover) / L2W (base) propre à chaque satellite : seulement 15 % des fractions sont proches de l'entier, contre 30 % pour une loi uniforme (`rtk_dehors_1028/RESULTATS_widelane.md`).
- **Statut.** **Rejeté** (`wl_mode = 0`, code opt-in conservé).

### 2.8 Galileo E5b (et BeiDou B2b)
- **Constat.** E5b entre déjà dans le RTK sur la fréquence 2, avec l'offset L2 appliqué. Le canal 2 suit B2b-I (code 7D), pas B2I. La base ENSMM n'envoie pas B2 le 28/10, donc B2b n'est pas utilisable en DD. Le `convbin` système jette 7D, il faut celui de l'application. Le harnais lisait mal l'option RINEX (argv[12] au lieu de argv[11]) : corrigé (`rtk_dehors_1028/RESULTATS_E5b_B2.md` §1-2).
- **Résultat** (statique nf=2, rejeu) :

| Session | sans E5b | avec E5b | Effet |
|---|---|---|---|
| live 27/10 | 38,6 % | **60,1 %** | +21 points, 1er fix 383 -> 329 s |
| dehors 28/10 | 61,0 % | 61,3 % | neutre |
| live 28/10 | 24,2 % | 18,8 % (E7I) ou **32,4 %** (E7Q, pilote) | dépend du signal choisi |

  Aucun faux fix sur les 3 jeux (max 4,7 cm). Le 26/10, la conf `elise_L1E1B1_L2E5bB2w_24MHz` a donné **86 % de fix** en direct, 16 min sans interruption [J 2026-10-26].
- **Statut.** **Actif** (E5b-I). Piste ouverte : préférer E5b-Q quand les deux sont suivis (à confirmer sur une session de plus).

### 2.9 Bandes de boucle (DLL, PLL)
- **DLL 0,25 Hz au lieu de 0,5 Hz** (PLL 10, FLL 10/5 ; avant : 15/15/0,5).
  - Bruit rapide du code GPS L1 (`tools/mp_split.py`) : **0,55 -> 0,38 m (-31 %)**, comme le prévoit le facteur √2.
  - RTK statique : **84 % de fix, 0 faux, erreur médiane 0,8 cm**, 1er fix en 74 s (contre 72-78 % et environ 200-210 s le matin) (`data/rtk_loops_1028/RESULTATS.md`).
  - La partie lente du bruit (0,44-1,51 m) ne change pas.
- **PLL 5 Hz contre 10 Hz** : bruit rapide 0,42 m contre 0,38 m, pas de différence nette (`data/rtk_pll5_1028/RESULTATS.md`). Les sauts de cycle n'ont pas été comptés.
- **PLL 5 Hz trop étroite pour un mouvement à la main (calcul).**
  - Modèle : PLL du 2e ordre, ζ = 0,707, `ωn = Bn / 0,53`, erreur statique `θe = 2π (a/λ1) / ωn²`, avec a = 5 m/s² (main qui démarre ou s'arrête).
  - Résultat : 5 Hz -> **106°** (décrochage, la limite pratique est d'environ 45°) ; 10 Hz -> 26,6° ; 15 Hz -> 11,8° (recalculé ici en Python).
  - Mesure cohérente : quand on a bougé le plateau avec la PLL à 5 Hz, le nombre de satellites est passé de 15 à 3 [J 2026-10-28].
- **Statut.** Réglages utilisateur.
  - **INTENT** : le code (`SettingsStore.kt:41-48`) garde par défaut **PLL 20 / FLL 20-10 / DLL 0,5 Hz**, alors que les mesures recommandent DLL 0,25 Hz et PLL 10 Hz. Lequel est juste pour la version livrée ? À trancher par l'auteur.

### 2.10 Échantillonnage 3 bits : aucun gain
Voir §1 : -0,26 dB de C/N0 en moyenne [J 2026-10-28]. Le bruit de code ne vient donc pas de la quantification 2 bits. **Rejeté.**

### 2.11 Multitrajet sidéral : aucun gain
- **Mesure sur la base ENSMM (antenne fixe).** Le multitrajet du code se répète bien d'un jour à l'autre : r lissé médian **0,71** à 1 jour, 8 satellites sur 10 au-dessus de 0,5, contrôle à +300 s proche de 0.
- **Correction SPP.** Gain de 0 à 0,15 m RMS (≤ 2 %), et son signe change selon la paire de jours. Le multitrajet ne pèse qu'environ 0,25 m (1σ), alors que l'erreur SPP est un biais de plusieurs mètres.
- **Sur notre rover.** Impossible à mesurer : aucun recouvrement sidéral entre sessions, et un bruit MP1 de 1,5-3,5 m contre 0,26 m à la base (`data/sidereal_mp/RESULTATS_sidereal.md`).
- **Statut.** **Rejeté** pour l'instant. Le protocole d'enregistrement pour trancher est donné au §6 du même fichier.

### 2.12 PPP hors ligne : 2 à 5 m
- **Méthode.** `tools/ppp_offline.py` : rnx2rtkp avec produits CODE rapides, OSB appliqués avant RTKLIB, offset d'antenne `ELISE2ANT`, combinaison sans ionosphère, mode flottant.
- **Résultat.** En statique : **2,6 / 1,0 m (H/V) le 22/10** et **5,0 / 3,9 m le 25/10** après 15 à 23 min (σ code a priori 3 m). En cinématique, pas de convergence (5 à 130 m). La dispersion d'un essai à l'autre est de 1 à 3 m (`data/ppp/RESULTATS_ppp.md` §3-4).
- **Limite.** Le bruit de code du récepteur (2-4 m), pas les corrections : HAS ne changerait pas ce plafond.
- **Statut.** Analyse hors ligne seulement.

### 2.13 Graphe de facteurs hors ligne : 3,1 / 2,1 m contre 11,9 / 11,8 m
- **Méthode.** `tools/fgo_spp.py` (GTSAM, idée de taroz/gtsam_gnss, article #23), L1/E1, GPS+Galileo. Deux graphes : « PR » (pseudodistances avec Huber) et « FULL » (PR + facteurs TDCP entre époques + Doppler tiré de la phase + modèle de mouvement).
- **Résultat** (`data/fgo/stats_*.json`, RMS horizontal / vertical en m) :

| Jeu | RTKLIB single | FGO PR | **FGO FULL** |
|---|---|---|---|
| l2_fit_1022 (1372 ép.) | 11,90 / 9,40 | 9,64 / 8,31 | **3,11 / 2,14** |
| rtk_valid_1025 (779 ép.) | 11,80 / 14,35 | 11,52 / 14,27 | **2,12 / 3,40** |

- **Réserve.** Le traitement se fait en lot et utilise aussi les époques futures. Le « Doppler » n'est pas indépendant du TDCP (`tools/fgo_spp.py:8-9`).
- **Statut.** Hors ligne. Une version temps réel à fenêtre glissante reste à faire. L'EKF de l'application (2.14) en est l'équivalent causal.

### 2.14 Position simple (SPP) de l'application : Hatch, EKF statique
- **Hatch.** Lissage du code par la phase sur 100 s, appliqué seulement à la copie des observations donnée à `pntpos()`. Sur la capture du 12/10, la dispersion 2D passe de 25,9 à 5,9 m (`hatch_smooth.c:11-12`). Le 26/10, comparé au fix RTK de la même session : EliseSDR multi-constellation + Hatch = **4,2 m (50 %), 11,5 m (95 %)** ; RTKLIB single GPS+GAL+BDS = 5,9 / 15,0 m ; L1/L2 sans ionosphère = 30 m (bruit ×3) [J 2026-10-27, `tools/pos_stats.py`]. Le 28/10, comparé à la référence de 14:02 : **3,54 m RMS horizontal, 7,30 m à 95 %, saut de 1,93 m par époque** [J 2026-10-28].
- **Contrôle de pente du Hatch (nouveau).** Si la pente code - phase dépasse **0,40 m/s sur 40 s**, le lissage du satellite repart à zéro et le drapeau est transmis à l'EKF (`hatch_smooth.h:18-20`). Origine : un satellite (G13) qui dérivait de 0,79 m/s faisait passer l'erreur d'un code Python de 3 à 52 m [J 2026-10-21]. Sur deux captures propres : 0 déclenchement, résultat identique à l'ancien Hatch [J 2026-10-21].
- **EKF statique (nouveau)**, 12 états : position, vitesse, dérive, biais par système. Entrées : pseudodistances σ = 4 m, vitesse tirée de la différence de phase σ = 0,05 m/s, porte à 5σ (`ekf_pvt.h:23-35`). En rejeu hors ligne, le saut d'une seconde à l'autre passe de 4,4 à 0,27 m rms, et l'écart-type de 14,4 à 2,1 m [J 2026-10-21].
- **Statut.** Hatch 100 s **actif par défaut**. EKF et contrôle de pente : **options désactivées** (`pvtEkf`, `pvtSlipCheck`), réglées pour un récepteur immobile. **Pas encore mesurés en direct.**

### 2.15 Ionosphère (TEC)
- **Algorithme** (`tools/iono_tec.py`).
  - Observables géométrie-libre `P4 = P2c - P1` et `L4 = λ1L1 - L2c`, après correction de l'offset d'antenne L2.
  - Sauts de cycle détectés sur L4 (seuil 5 cm) ; phase calée sur le code par arc.
  - DCB satellite : OSB CODE. DCB récepteur par deux méthodes : A, auto-cohérente, ou B, ajustée sur le GIM.
  - Comparaison au GIM CODE rapide ; calcul de ROT et ROTI.
- **Résultats** (`data/iono/RESULTATS_iono.md`).
  - La phase est très précise : bruit 0,02-0,08 TECU, écart de forme au GIM de 0,10-0,29 TECU.
  - Le TEC absolu est limité par le code : 4 à 15 TECU par arc (bruit P4 de 2-8 m, autocorrélation de 0,87-0,97 à 1 s).
  - Méthode B : VTEC moyen à 0,1-1,8 TECU du GIM, mais ce n'est pas une validation indépendante.
  - Méthode A (indépendante) : -5 à +0,3 TECU sur 3 sessions ; échec le 22/10 (+25 TECU).
  - Aucune irrégularité : ROTI médian de 0,11-0,15 TECU/min.
  - Le DCB variable venait des filtres FI (2.4). Après correction (méthode C) : +5,0 et -0,7 TECU pour les confs centrées [J 2026-10-26].
- **Statut.** Analyse hors ligne. La comparaison du 27/10 au GIM reste à faire.

### 2.16 Dérive code - porteuse en L1 (ouvert)
- **Problème.** Sur la CMC (code moins porteuse) de plusieurs satellites, la dérive atteint plusieurs m/min : G13 -6,2, G23 +10,8, G05 -3,1 m/min (`data/drift_1028/RESULTATS_derive_code.md`).
- **Hypothèses rejetées par la mesure :**
  - Hatch / EKF / post-traitement : la dérive se reproduit avec `pocket_trk` brut.
  - Aide par la porteuse : la pente ne suit pas le Doppler.
  - Espacement des corrélateurs : G05 et G13 sont insensibles à 0,1 / 0,25 / 0,5 chip.
  - Intercorrélation G23 -> G13 : on a retiré G23 du signal brut (-10,5 dB), et la pente de G13 n'a pas baissé (-4,4 -> -6,7 m/min). Le modèle théorique prédit d'ailleurs un bruit rapide, pas une rampe.
  - Multitrajet rapide : jugé peu probable.
- **Statut.** **Ouvert.** Pistes, dans l'ordre :
  1. Spectre autour de chaque satellite (interférence à bande étroite).
  2. Modulation lente de l'amplitude P (multitrajet lent).
  3. Retrait de G13 puis suivi de G23.
  4. Même test en L2.

---

## 3. Résultats de synthèse

### 3.1 Sessions RTK en direct, 27-28/10 (application, base ENSMM à environ 200 m, antennes statiques)

| Session | Réglages | Fix | Faux fix > 5 cm | Erreur médiane des fix | 1er fix | Source |
|---|---|---|---|---|---|---|
| 26/10 | L1+E1+B1 / L2+E5b+B2, TDCP, garde 60 s | **86 %** (16 min) | non mesuré séparément | « au centimètre » | - | [J 2026-10-26] |
| 27/10 21:20 | L1+L2, TDCP, garde 60 s, ratio 3, **sans min 8** | 33 % | **faux fix persistant à 0,45 m**, puis décalage de 7-9 cm | - | - | `rtk_live_1027/RESULTATS_N2_live.md` |
| 28/10 12:19 | + min 8 ambiguïtés + C/N0 | **72 %** (1110/1533) | **0** | **1,7 cm** | environ 200 s après le lancement du RTK | `rtk_live_1028/RESULTATS.md` |
| 28/10 14:02 | + PLL 10 / FLL 10-5 / **DLL 0,25** | **84 %** (704/836) | **0** | **0,8 cm** | 74 s (garde de 60 s comprise) | `rtk_loops_1028/RESULTATS.md` |
| 28/10 14:43, démarrage à froid | PLL 5 / FLL 5-2 / DLL 0,25, garde coupée | 43 % (attente comprise) | **0** | 1,2 cm | **157 s** (récepteur + RTK) | `rtk_pll5_1028/RESULTATS.md` |
| 28/10 14:48, démarrage à chaud | idem, RTK relancé pendant une poursuite stable | 71 % | **0** | 1,3 cm | **46 s** | `rtk_pll5_1028/RESULTATS.md` |
| 28/10 14:58, mode cinématique (antennes immobiles) | idem | 17 fix sur 48 époques (ratio de 3,4 à 4,1) | **0** | 2,5 cm | **4 s** (2e époque, ratio 3,6) | [J 2026-10-28] |
| 28/10 15:00, plateau déplacé de 30 cm | PLL 5 Hz | fix perdu, 15 -> 3 satellites | - | - | - | [J 2026-10-28] |

Les références sont indépendantes : rnx2rtkp en statique L1 fix-and-hold sur la fenêtre de la base, avec une dispersion de 1 à 5 mm. Une exception : la référence du 27/10, test 1, fausse de 11 cm, a été écartée (`RESULTATS_N2_live.md`).

### 3.2 Sans RTK

| Méthode | Erreur horizontale | Source |
|---|---|---|
| RTKLIB single (L1/E1) | 11,8-11,9 m RMS | `data/fgo/stats_*.json` |
| Application, Hatch 100 s, multi-constellation | 4,2 m (50 %) / 11,5 m (95 %) le 26/10 ; 3,54 m RMS / 7,30 m (95 %) le 28/10 | [J 2026-10-27], [J 2026-10-28] |
| Graphe de facteurs hors ligne (FULL) | 2,1-3,1 m RMS | `data/fgo/stats_*.json` |
| PPP flottant hors ligne (statique, 15-23 min) | 2,6-5,0 m | `data/ppp/RESULTATS_ppp.md` |

### 3.3 Comparaison avec des classes de récepteurs

Les valeurs « commerciales » sont des **ordres de grandeur approximatifs** (fiches constructeur et littérature de mémoire, **non vérifiés dans ce dépôt**). Seule la colonne EliseSDR est mesurée.

| Critère | EliseSDR (mesuré) | Smartphone bi-fréquence (≈) | Module RTK bas coût bi-fréquence, classe u-blox F9P (≈) | Récepteur géodésique (≈) |
|---|---|---|---|---|
| Position simple | 3,5 m RMS (Hatch) ; 2-3 m en FGO hors ligne | 1-5 m | ≈ 1,5 m CEP | ≈ 1 m |
| Précision RTK fixée (base à 200 m) | 0,8-1,7 cm médiane | (décimétrique, rarement fixé) | ≈ 1 cm + 1 ppm | ≈ 0,8 cm + 1 ppm |
| Taux de fix statique (emplacement contre un mur) | 72-86 % | - | > 95 % en ciel dégagé | > 99 % |
| 1er fix RTK | 157 s à froid, 46 s à chaud, 4 s en cinématique avec poursuite établie | - | ≈ 5-30 s | ≈ quelques s |
| Tenue en mouvement | non démontrée (fix perdu au déplacement) | oui | oui | oui |
| Coût matériel | carte d’environ 50 € [J 2026-10-27] | intégré | ≈ 200 € | > 5 000 € |

Les chiffres EliseSDR viennent de sessions statiques de 10 à 25 min, avec les antennes contre un mur de fenêtre (ciel réduit).

---

## 4. Code côté application ajouté ou modifié

Chemins relatifs à `android_app/elisesdr-android/app/src/main/`. Avant/après tirés de `git diff HEAD` (modifications non commitées le 28/10).

| Fichier | État | Rôle |
|---|---|---|
| `java/.../core/Signals.kt` | modifié (+33/-4) | 8 signaux ajoutés au catalogue (L1CD, E5AQ, E5BQ, E6C, B1CP, B2I, B2BI, B2AP) ; lecture de FBW dans la conf (`confFbw`) |
| `java/.../core/ReceiverEngine.kt` | modifié (+7/-1) | transmet `fbw1`/`fbw2` (correction du retard des filtres FI), `ekf`, `slipchk` ; état RTK dans la trace |
| `java/.../core/RtkEngine.kt` | modifié (+11) | envoie au moteur RTK : offset L2, table L2, TDCP, garde, C/N0, min ambiguïtés |
| `java/.../core/NativeSdr.kt` | modifié (+12 / -42) | 6 nouvelles fonctions JNI RTK. Les -42 lignes retirent des fonctions JNI de modules non GNSS supprimés de l'application (hors périmètre) |
| `java/.../data/SettingsStore.kt` | modifié (+49) | 10 nouveaux réglages persistants (valeurs par défaut au §2) |
| `java/.../ui/screens/RtkSetupScreen.kt` | modifié (+58) | interface : table L2, offset d'antenne (E/N/U ou distance/azimut/haut), TDCP, C/N0, min ambiguïtés, garde |
| `java/.../ui/screens/SettingsScreen.kt` | modifié (+15/-7) | interrupteurs « Position Kalman filter » et « Smoothing slip check » ; retrait d'entrées de menu hors périmètre |
| `cpp/ekf_pvt.c/.h` | **nouveau** (282 + 79 lignes) | EKF statique après `pntpos()` (2.14) |
| `cpp/hatch_smooth.c/.h` | **nouveau** (116 + 36 lignes) | Hatch déplacé hors de `sdr_pvt.c`, avec contrôle de pente code - phase (2.14) |
| `cpp/slip_tdcp.c/.h` | nouveau | détecteur TDCP (2.2), décrit dans 02 |

### 4.1 `Signals.kt` : correction du retard des filtres FI (nouvelle fonction)
AVANT : rien. Seule `confLo()` lisait la conf.
APRÈS :
```kotlin
    fun confFbw(text: String): List<Int> {
        val out = ArrayList<Int>()
        var cur = -2
        for (line in text.lineSequence()) {
            val l = line.substringBefore('#').trim()
            if (l.startsWith("[CH")) { if (cur != -2) out += cur; cur = -1; continue }
            val kv = l.split('=')
            if (cur != -2 && kv.size == 2 && kv[0].trim() == "FBW") cur = kv[1].trim().toIntOrNull() ?: -1
        }
        if (cur != -2) out += cur
        return out
    }
```
Remarque de relecture : la nouvelle fonction a été insérée entre le KDoc de `confLo` (« LO frequency (Hz)… ») et `confLo`. Ce KDoc se retrouve donc au-dessus de `confFbw`. Défaut de documentation seulement.

### 4.2 `ReceiverEngine.kt`
AVANT :
```kotlin
            NativeSdr.nativeSetOption("smooth", settings.codeSmoothSec)
            NativeSdr.nativeSetOption("b_pll", settings.pllBwHz)
...
            val los = if (conf.isNotEmpty()) Signals.confLo(File(conf).readText()) else emptyList()
            val rfch = ...
```
APRÈS :
```kotlin
            NativeSdr.nativeSetOption("smooth", settings.codeSmoothSec)
            NativeSdr.nativeSetOption("ekf", if (settings.pvtEkf) 1.0 else 0.0)
            NativeSdr.nativeSetOption("slipchk", if (settings.pvtSlipCheck) 1.0 else 0.0)
            NativeSdr.nativeSetOption("b_pll", settings.pllBwHz)
...
            val los = if (conf.isNotEmpty()) Signals.confLo(File(conf).readText()) else emptyList()
            // group delay of each IF filter removed from the pseudoranges (L1-L2 code bias of the conf)
            val fbw = if (conf.isNotEmpty()) Signals.confFbw(File(conf).readText()) else emptyList()
            NativeSdr.nativeSetOption("fbw1", (fbw.getOrNull(0) ?: -1).toDouble())
            NativeSdr.nativeSetOption("fbw2", (fbw.getOrNull(1) ?: -1).toDouble())
```
Autre changement : `TrackPoint(..., st.stat)` garde la qualité RTK (FIX/FLOAT) de chaque point de la trace.

### 4.3 `RtkEngine.kt` (avant `nativeRtkStart()`)
AVANT : `nativeRtkStart()` était appelé directement après la configuration RTKLIB.
APRÈS :
```kotlin
        // two-antenna L1+L2: the antenna offset and the L2 table are alternatives, offset wins
        val l2ant = s.rtkFreqs >= 2 && (s.rtkL2AntE != 0.0 || s.rtkL2AntN != 0.0 || s.rtkL2AntU != 0.0)
        NativeSdr.nativeRtkL2Corr(if (s.rtkFreqs >= 2 && !l2ant) s.rtkL2Corr else "")
        if (l2ant) NativeSdr.nativeRtkL2AntOffset(s.rtkL2AntE / 100.0, s.rtkL2AntN / 100.0, s.rtkL2AntU / 100.0)
        else NativeSdr.nativeRtkL2AntOffset(0.0, 0.0, 0.0)
        NativeSdr.nativeRtkTdcp(if (s.rtkTdcp) 1 else 0, 0.05, 1)
        NativeSdr.nativeRtkFixGuard(s.rtkFixGuardSec)
        NativeSdr.nativeRtkCn0Weight(if (s.rtkCn0Weight) 1 else 0, 4.8, 2.5, 45.0)
        NativeSdr.nativeRtkMinAmb(s.rtkMinAmb)
        NativeSdr.nativeRtkStart()
```
Les constantes 0,05 m (mode 1) et 4,8 / 2,5 m² à 45 dB-Hz sont celles mesurées en 2.2 et 2.5.

### 4.4 `NativeSdr.kt` : nouvelles fonctions JNI RTK
```kotlin
    @JvmStatic external fun nativeRtkL2Corr(table: String)
    @JvmStatic external fun nativeRtkL2AntOffset(e: Double, n: Double, u: Double)
    @JvmStatic external fun nativeRtkTdcp(on: Int, thr: Double, mode: Int)
    @JvmStatic external fun nativeRtkFixGuard(sec: Double)
    @JvmStatic external fun nativeRtkCn0Weight(on: Int, kc1: Double, kc2: Double, snr0: Double)
    @JvmStatic external fun nativeRtkMinAmb(n: Int)
```

### 4.5 `SettingsStore.kt` : nouveaux réglages et valeurs par défaut
AVANT : `rtkRatio` était suivi directement de `rtkSystems`, et il n'y avait ni `pvtEkf` ni `pvtSlipCheck`.
APRÈS (extrait) :
```kotlin
    val pvtEkf: Boolean = false,          // static Kalman filter after the point position
    val pvtSlipCheck: Boolean = false,    // Hatch slope check (0.40 m/s over 40 s)
...
    val rtkL2Corr: String = "",
    val rtkL2AntE: Double = 0.0, val rtkL2AntN: Double = 0.0, val rtkL2AntU: Double = 0.0,  // cm
    val rtkTdcp: Boolean = true,
    val rtkFixGuardSec: Double = 60.0,
    val rtkCn0Weight: Boolean = false,
    val rtkMinAmb: Int = 8,
```
Chaque champ est lu et écrit dans les SharedPreferences. Les doubles d'offset sont stockés en `toRawBits()`, comme les coordonnées de base existantes.

### 4.6 `RtkSetupScreen.kt` : interface
AVANT : seuls « Frequencies », « Ratio threshold » et « Constellations ».
APRÈS (extrait) :
```kotlin
    ValueRow("L2 antenna offset (cm) — East / North / Up", "... Measure with tools/l2_antfit.py.", ...)
    ValueRow("L2 antenna as distance / azimuth / up", ...)   // conversion E = d sin(az), N = d cos(az)
    TextButton(onClick = { vm.updateSettings { it.copy(rtkL2AntE = 2.5, rtkL2AntN = 9.7, rtkL2AntU = -3.0) } }) {
        Text("Use 2026-10-22 measurement (E 2.5, N 9.7, U -3.0)") }
    ToggleRow("Cycle-slip detector (TDCP)", ..., s.rtkTdcp)
    ToggleRow("C/N0 weighting (experimental)", ..., s.rtkCn0Weight)
    ValueRow("Minimum ambiguities", ...)   // choix 0 / 6 / 8 / 10
    ValueRow("Start-up guard", ...)        // choix 0 / 30 / 60 / 120 s
```
La table L2 proposée par défaut (`L2_TABLE_20261019`) est **obsolète** : les décalages changent d'un jour à l'autre (2.1). Elle n'est utilisée que si l'offset est nul.

### 4.7 `SettingsScreen.kt`
APRÈS (ajout dans la section Receiver, verrouillé pendant la poursuite) :
```kotlin
    ToggleRow("Position Kalman filter",
        "Static receivers only (a moving one is not followed). Smooths the position, not RTK; keep Code smoothing on",
        s.pvtEkf, enabled = !locked) { v -> vm.updateSettings { it.copy(pvtEkf = v) } }
    ToggleRow("Smoothing slip check (experimental)",
        "Restarts code smoothing of a satellite whose code minus carrier drifts (> 0.4 m/s over 40 s)",
        s.pvtSlipCheck, enabled = !locked) { v -> vm.updateSettings { it.copy(pvtSlipCheck = v) } }
```

### 4.8 `hatch_smooth.c` (nouveau ; avant : `smooth_obs()` statique dans `sdr_pvt.c`)
AVANT (`git show HEAD:.../sdr_pvt.c`, `smooth_obs`) :
```c
        int reset = ns[k] <= 0.0 || (d->LLI[0] & 3) || cs[k] != d->code[0] ||
                    dt <= 0.0 || dt > 1.5 * sdr_epoch + 0.5 ||
                    fabs((d->P[0] - Pr[k]) - dL) > 30.0;
        double P = d->P[0];
        if (reset) { ns[k] = 1.0; Ps[k] = P; }
```
APRÈS (`hatch_smooth.c:72-116`) :
```c
        if (reset) { sn[k] = 0; slipped[k] = 0; }
        slope_push(k, tsec, P - lam * d->L[0]);
        if (!reset && hatch_slip_check) {
            int bad = fabs(slope_get(k)) > HATCH_SLIP_THR;   // 0.40 m/s, fit over 40 s
            if (bad && !slipped[k]) n_slip++;
            slipped[k] = bad;
            if (bad) reset = 1;
        }
```
Avec `hatch_slip_check = 0`, le résultat est identique à l'ancien Hatch. Petite correction au passage : la vérification de l'indice `k` est maintenant faite avant `sat2freq()`, alors qu'elle venait après dans l'ancien code. Le drapeau `slipped[]` est passé à l'EKF (`carrier_bad`).

### 4.9 `ekf_pvt.c` (nouveau)
Port du filtre `FiltreKalman` du récepteur Python, avec deux corrections (`ekf_pvt.h:6-10`) :
- une époque avec moins de 4 mesures dans la porte est sautée ;
- l'ionosphère vient toujours de `pntpos`, jamais d'une estimation aidée par L2.

Mesure : `z = r(sol.rr) + resp + c(dtr0 + dtr_sys)` ; vitesse tirée de la différence de phase entre deux époques. Point d'entrée : `ekf_pvt_step()` (`ekf_pvt.c:247`). Redémarrage si saut > 100 m, trou > 10 s ou 10 rejets consécutifs (`ekf_pvt.h:35-38`).

### 4.10 Outils Python (`tools/`, tous nouveaux, non suivis par git)

| Outil | But | Utilisé en |
|---|---|---|
| `l2_ddfrac.py` | partie fractionnaire des DD de phase par satellite (L1 sert de contrôle) | 2.1, 2.8 |
| `l2_antfit.py` | recherche sur grille de l'offset d'antenne L2 qui ramène les DD L2 à des entiers | 2.1 |
| `slip_audit.py` | sauts de DD contre le bit LLI (sauts non signalés) | 2.2 |
| `tdcp_slip.py` | prototype du détecteur TDCP, rover seul | 2.2 |
| `ant_sweep.py` | bande passante de l'antenne par la puissance de bruit, AGC coupée, LO balayé | 1 |
| `ch_delay.py` | retard CH2 - CH1 sur les mêmes satellites L1, selon FBW et la position du LO | 2.4 |
| `iono_tec.py` | STEC/VTEC, DCB méthodes A/B/C, comparaison au GIM, ROT/ROTI | 2.15 |
| `sidereal_mp.py` | répétabilité sidérale du multitrajet, correction SPP | 2.11 |
| `mp_split.py` | sépare le bruit de code rapide (DLL) du multitrajet lent | 2.9 |
| `ppp_offline.py` | PPP rnx2rtkp + OSB CODE, sortie en écarts seulement | 2.12 |
| `fgo_spp.py` | graphe de facteurs GTSAM (PR et FULL) contre RTKLIB single | 2.13 |
| `gen_elise_confs.py` | génère les confs `elise_*` (integer-N, règles CH1/CH2) | 1 |

---

## 5. Articles utiles (ceux qui ont apporté quelque chose)

Sources : `articles/README.md` et notes `articles/NN_*.md`. Les articles #01 à #05 sont hors du périmètre de ce rapport.

| # | Référence | Ce qu'il a apporté ici (testé ou non) |
|---|---|---|
| 08 | VIO-aided PAR for RTK, *GPS Solutions* 30:34 (2025), doi:10.1007/s10291-025-01992-9 | Idées M1a (contrôle en position), M1b et M2 (élimination itérative). **Testé** : M1a et M2 néfastes sans prédicteur indépendant (2.5) |
| 10 | PAR for single-frequency RTK/INS, *Electronics* 14(13):2712 (2025), doi:10.3390/electronics14132712 | Variantes de PAR M2. **Testé, rejeté** (2.5) |
| 11 | Gaussian overbounding for heavy-tailed errors, PPP-RTK AR, *Adv. Space Res.* 77(7) (2026), lien ScienceDirect S0273117726001602 | M3 : mesure des queues (kurtosis > 1000 sur la phase) et facteurs de surbornage. **Testé** : plus de fix, plus de faux en cinématique |
| 09 | ARAR-t, non-Gaussian AR for urban RTK, *Adv. Space Res.* 78(3) (2026), lien S027311772600654X | Pondération robuste IGG-III (M3b). **Testé** : favorable en statique seulement |
| 25 | RTKLIB demo5 b26a, notes de version (`pos2-mindropsats`) | N1 (exclusion de satellite). **Testé, rejeté** : faux fix ×2,4 |
| 18 | Élévation + C/N0 pour le PPP sur MI8, *Sensors* 22(7):2804 (2022), doi:10.3390/s22072804 | Forme de la pondération C/N0 (N2), coefficients réajustés sur nos résidus (k = 4,8 / 2,5 m²). **Testé, gardé en option** |
| 19 | Modèle stochastique robuste élévation + C/N0 + PLD pour le RTK, *Adv. Space Res.* (2025), doi:10.1016/j.asr.2025.09.039 (non vérifié) | A conforté N2 appliqué aux DD RTK (point d'entrée `varerr`) |
| 17 | Lissage code par phase/Doppler, récepteurs bas coût, *Results in Physics* 19:103574 (2020), doi:10.1016/j.rinp.2020.103574 | A justifié de remettre le Hatch à zéro sur saut (contrôle de pente). **Implémenté en option** |
| 22 | GNSS-RTK FGO with adaptive ambiguity noise, ACC 2025 (MERL TR2025-102) | Idée d'ouvrir la variance d'ambiguïté sur un drapeau de saut : prolongement du TDCP. **Non testé** |
| 23 | Open-source FGO package for GNSS (gtsam_gnss), arXiv:2502.08158 (2025) | Base de `fgo_spp.py`. **Testé hors ligne** : 2,1-3,1 m contre 11,8-11,9 m |
| 24 | 3DMA smartphone, TDCP + FGO, *Satellite Navigation* (2025), doi:10.1186/s43020-025-00185-6 | Le TDCP comme contrainte entre époques (repris dans le FGO FULL) |
| 20 | Filtrage sidéral dans le domaine des observations, *GPS Solutions* 20(1):111-122 (2015), doi:10.1007/s10291-015-0473-1 | Méthode de `sidereal_mp.py`. **Testé** : répétition confirmée à la base, gain SPP ≤ 2 % |
| 21 | MHGM, grille hémisphérique du multitrajet, *Remote Sensing* 12(18):3045 (2020), doi:10.3390/rs12183045 | Carte azimut/élévation dans `sidereal_mp.py grid`. **Testé** : 0 % de variance expliquée sur nos sessions |
| 14 | MAPS, multipath open source, *Meas. Sci. Technol.* 37(4):046306 (2026), doi:10.1088/1361-6501/ae2945 | Combinaisons MP de référence (MP1) ; non utilisé directement |
| 15 | PPP temps réel bas coût avec Galileo HAS, *Remote Sensing* 16(21):4008 (2024), doi:10.3390/rs16214008 | Ordre de grandeur attendu du PPP (décimétrique en dizaines de minutes) ; a montré que E6 est hors bande de J4 |
| 16 | Galileo HAS en conduite urbaine, *Inside GNSS* (déc. 2023) | Attente réaliste de HAS en mouvement ; non testé (E6 non reçu) |
| 26 | PPP urbain avec Pocket SDR, ION GNSS+ 2023 (diapositives) | Même matériel que le nôtre : faisabilité d'une chaîne PPP open source ; masque 15°, 32 dB-Hz comme point de départ ; corrections L6 hors bande de J4 |

Non retenus faute d'apport mesurable ici : #06, #07 (interférences, beamforming), #12 (GRIPP, référence de récepteur SDR), #13 (optimisation génétique des boucles, idée pour régler PLL/DLL automatiquement, non essayée).

---

## 6. Limites et travaux futurs

1. **Mouvement non démontré.** Tous les résultats RTK sont en statique, ou en mode cinématique avec les antennes immobiles. Au déplacement de 30 cm avec la PLL à 5 Hz, le nombre de satellites est passé de 15 à 3 et le fix a été perdu [J 2026-10-28]. Prochain essai :
   - PLL 10 Hz (26,6° d'erreur pour 5 m/s², contre 106° à 5 Hz), FLL 10/5, DLL 0,25 ;
   - plateau glissé sans le tourner ;
   - post-traitement PPK avant/arrière, jamais fait jusqu'ici.
2. **Sessions longues.** Les sessions durent de 10 à 25 min, et les faux fix forment des épisodes corrélés (3 à 10 par configuration). Les écarts N2 sur les faux fix (26 -> 18) ne sont pas statistiquement significatifs (`RESULTATS_N1_N2.md` §6). Il faut des sessions de 1 à 2 h.
3. **Ciel dégagé.** Les antennes sont contre un mur de fenêtre (pire cas pour le multitrajet du code). Bruit MP1 du rover : 1,5-3,5 m, contre 0,26 m à la base. Un essai à 2-3 m de tout mur et avec un plan de masse reste à faire.
4. **Une seule antenne bi-fréquence.** Elle supprime l'offset L1/L2 (2.1) et sa dépendance à l'orientation de la plaque. Si elle est bien choisie, elle couvre aussi E5b, E6 (HAS) et B3. J4 ne passe que de 1210 à 1250 MHz.
5. **Portage FPGA/ARM.** Le cœur tourne aujourd'hui sur PC ou téléphone (application Android/Linux). Un portage embarqué (prétraitement sur FPGA, PVT/RTK sur ARM) n'a pas été commencé ; aucune mesure n'existe.
6. **Dérive code - porteuse en L1** (2.16) : cause racine inconnue. Elle limite la partie lente du bruit de code (0,44-1,51 m), donc le SPP, le PPP et le TEC absolu.
7. **Points restés ouverts dans le code.**
   - Protection du fichier d'aide (2.3).
   - Valeurs par défaut des boucles, toujours 20/20/10/0,5 Hz (INTENT, 2.9).
   - Garde de démarrage, à mettre à 0 par défaut ?
   - Préférer E5b-Q à E5b-I (2.8).
   - EKF et contrôle de pente, à mesurer en direct.
   - Seconde résistance CC de 5,1 kΩ à souder.
   - Condensateur C6 de la PLL à 4,7 nF, à valider en mesure.

---

## Sources

Fichiers de résultats (dépôt `gnss_receiver_max2771/`) :
- `data/l2_fit_1022/RESULTATS_methodes_articles.md`, `RESULTATS_N1_N2.md`, `RESULTATS_tdcp.md`, `elise.atx`
- `data/rtk_live_1027/RESULTATS_N2_live.md` ; `data/rtk_live_1028/RESULTATS.md` ; `data/rtk_loops_1028/RESULTATS.md` ; `data/rtk_pll5_1028/RESULTATS.md`
- `data/rtk_dehors_1028/RESULTATS_widelane.md`, `RESULTATS_E5b_B2.md`
- `data/drift_1028/RESULTATS_derive_code.md` ; `data/sidereal_mp/RESULTATS_sidereal.md` ; `data/ppp/RESULTATS_ppp.md` ; `data/iono/RESULTATS_iono.md`
- `data/fgo/stats_l2_fit_1022.json`, `stats_rtk_valid_1025.json` ; `data/ant_sweep/bilan.csv` ; `data/chdelay/*.csv`
- `ltspice_simu/README.md`, `ltspice_simu/resultats.txt`
- `articles/README.md` et notes `articles/08,09,11,14-26_*.md`
- En-têtes de `tools/*.py` ; `tools/iono_tec.py:501-507` (table `FILTER_DELAY_NS`)
- Code : `git diff HEAD` des fichiers Kotlin cités ; `cpp/ekf_pvt.[ch]`, `cpp/hatch_smooth.[ch]` ; `hardware/sdr_board_max2771/kicad/pcb.kicad_sch` (R28, R29)

Journal de session (mesures faites en direct, sans fichier `RESULTATS` ; à reprendre dans un fichier de résultats si on veut les citer comme preuve) :
- **[J 2026-10-20/21/22]** : diagnostic des décalages L2 (3 bases, double traitement, échange des antennes, `l2_antfit` rms 0,146 -> 0,079 cycle, statique 44 % / 37 faux -> 65 % / 2 faux) ; mauvais `.pocket_navdata.csv` (position à 351,9 m, dérive -1,355e-6) ; EKF et Hatch hors ligne (saut 4,4 -> 0,27 m).
- **[J 2026-10-25]** : 42 sauts non signalés (22/10), saut de G12 de +7,4 / +22,8 cycles, masque TDCP 15° -> 5°.
- **[J 2026-10-26/27]** : 86 % de fix (conf L1E1B1_L2E5bB2w) ; retard des filtres prédit 99 ns contre 93 ns mesurés ; C2S - C1C de +30,8 à +3,8 m ; SPP 4,2 / 11,5 m (`tools/pos_stats.py`).
- **[J 2026-10-28]** : 3 bits contre 2 bits (-0,26 dB) ; R28/R29 et câble USB-C ; SPP 3,54 m RMS ; fix cinématique en 4 s (2,5 cm, 0 faux sur 48 époques) ; perte du fix au déplacement de 30 cm (15 -> 3 satellites).
