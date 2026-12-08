# 261205 — Géolocalisation d'émetteur : quasi-directe (QDG) contre 2 étapes

## Objectif
Refaire, pour tester, la méthode de l'exposé EuGRD 2026 de G. Pojani,
« Real-time quasi-direct geolocation of RF sources from LEO »
(vidéo https://www.youtube.com/watch?v=TjIOobZZwgo ; article : Pojani, Tegedor, Fortuny-Guasch,
*Low-Complexity Direct Geolocation of Terrestrial GNSS Jammers from Low Earth Orbit*, arXiv:2606.22751 ;
suite multi-antennes : arXiv:2607.02190).

Principe de l'article :
- un seul récepteur **qui bouge vite** (CubeSat OPS-SAT PRETTY, LEO) et un brouilleur CW fixe au sol
  (Jammertest 2025, 50 W, L5) ;
- I/Q à 5 Méch/s, 27 acquisitions de 1 s toutes les 9 s, 2 antennes patch espacées de 105 mm (0,41 λ) ;
- **TFCT** (fenêtre de Hann, recouvrement 50 %, Δf ≈ 10 Hz, Δt ≈ 52 ms), puis **compression** : on ne garde
  que les cases au-dessus du seuil de bruit (TFC, PFA = 0,001) : 1 Go d'I/Q → 0,76 Mo ;
- **recherche sur une grille de positions** en se servant de la TFCT comme d'une table :
  - 1 antenne : on additionne l'énergie des cases où tombe le Doppler prédit pour chaque point ;
  - 2 antennes : en plus, interférométrie (différence de phase prédite entre les antennes, somme cohérente) ;
- résultat : brouilleur trouvé à moins de 0,5 km² (borne de Cramér-Rao CEP95 ≈ 900 m), en quelques
  dizaines de secondes sur un seul cœur de CPU.

La méthode classique « 2 étapes » mesure d'abord une fréquence d'arrivée (FOA) par trame, puis résout la
position par moindres carrés. La méthode « directe » (DPD) cherche la position à partir des I/Q en une
seule étape ; la QDG en est une version rapide, mais elle ne marche bien que sur les signaux à bande
étroite (CW, chirp, saut de fréquence), pas sur le bruit large bande ni les signaux à étalement de spectre
(donc pas sur les signaux GNSS eux-mêmes).

## 1 voie ou 2 voies ?
- **1 voie suffit** pour la méthode de base (appariement Doppler). C'est le mouvement relatif rapide
  émetteur / récepteur qui porte l'information de position.
- **2 voies** = 2 antennes sur la **même fréquence**, avec le même TCXO (CH1 et CH2 réglées sur le même LO,
  LO en N entier sur CH2) : on ajoute la différence de phase entre antennes (angle d'arrivée). Nos 2 patchs
  sont à ~6 cm (0,33 λ à 1626 MHz, proche des 0,41 λ de l'article). Le décalage de phase entre voies peut
  rester inconnu (il est constant), comme dans l'article.
- Chez nous le récepteur est **fixe au sol** : pour avoir le même problème, on inverse les rôles. Les
  émetteurs qui bougent vite sont les **satellites Iridium** (LEO 780 km, Doppler ±36 kHz), dont on connaît
  la position, et l'inconnue est **notre propre position**. Les équations sont les mêmes (seul le mouvement
  relatif compte).
- Émettre nous-mêmes dans les bandes du MAX2771 est interdit sans licence : pas d'émetteur de test au sol.

## Étapes
| Étape | Données | Statut |
|---|---|---|
| A. Simulation fidèle à l'article (passage LEO, CW au sol, 1 et 2 antennes, QDG contre 2 étapes) | aucune | fait : `qdg_sim.py` |
| B. 2 étapes sur données réelles : FOA des salves Iridium IRA + position des satellites décodée | `data/iridium_tcxo/ira_*.jsonl` (19/10) | fait : `ira_doppler_2step.py` |
| C. QDG contre 2 étapes sur de vrais I/Q Iridium (nous localiser nous-mêmes) | capture du lundi 07/12 au labo (les I/Q Iridium du 19/10 ont été supprimés) | chaîne prête et testée sur simulation ; capture à faire |

## Commandes
Environnement Python : `python3 -m venv --system-site-packages .venv && .venv/bin/pip install sgp4`
(dans ce dossier, non versionné).
```bash
cd experiments/261205_geoloc_qdg
python3 qdg_sim.py 4 --map          # A : Monte-Carlo + carte du coût (qdg_map.png)
.venv/bin/python ira_doppler_2step.py        # B : fichier 12:15 (2 satellites, 600 s)
.venv/bin/python ira_doppler_2step.py ../../data/iridium_tcxo/ira_261019_1239_correction_m19.7ppb.jsonl
```

## Résultats

### A. Simulation (`qdg_sim.py`)
Orbite 780 km, émetteur à 400 km de la trace au sol (élévation ≥ 36°), 27 × 1 s toutes les 9 s,
125 kéch/s, TFCT 12 500 points (Δf 10 Hz, Δt 50 ms), base 6 cm le long de la trace, décalage d'OL connu à
8 Hz près (comme le résidu de l'article). Terre sphérique sans rotation. Un seul passage : l'ambiguïté
gauche / droite de la trace (pic miroir, fig. 3 de l'article) est levée en repliant l'estimation du bon côté.

4 tirages par C/N0, erreur médiane / pire (m) :

| C/N0 (dB-Hz) | cases gardées | QDG 1 antenne | QDG 2 antennes | 2 étapes (FOA + MC) |
|---|---|---|---|---|
| 15 | 0,100 % | **259 / 516** | 260 898 / 281 667 | 315 122 / 328 545 |
| 20 | 0,105 % | **166 / 537** | 289 / 6 041 | 324 165 / 375 343 |
| 25 | 0,116 % | **86 / 166** | 87 / 166 | 138 336 / 187 346 |
| 30 | 0,123 % | 159 / 360 | 160 / 366 | 145 / 345 |
| 40 | 0,133 % | 89 / 180 | 93 / 180 | 90 / 175 |

- Signal fort (≥ 30 dB-Hz) : les trois méthodes donnent ~100–200 m ; la limite est alors l'erreur d'OL
  (8 Hz) et la quantification des cases de 10 Hz, pas le bruit.
- Signal faible : la méthode 2 étapes décroche dès 25 dB-Hz (la case la plus forte d'une trame n'est plus
  le signal, les FOA deviennent du bruit) ; la QDG 1 antenne trouve encore l'émetteur à 15 dB-Hz
  (≈ 250 m), parce qu'elle additionne l'énergie de toutes les trames le long de la courbe Doppler prédite.
- La QDG 2 antennes décroche avant la QDG 1 antenne (20 dB-Hz : 1 tirage à 6 km ; 15 dB-Hz : perdue) :
  la compression est faite antenne par antenne, et le produit Y0·Y1* n'existe que si la case a survécu
  sur **les deux** antennes. Avec une base de 6 cm, l'interférométrie n'apporte presque rien en précision
  (angle d'arrivée ±7° à 1000 km = dizaines de km). Elle sert à lever des ambiguïtés, pas à affiner.
- Compression : on garde 0,10–0,13 % des cases (article : ≈ 0,08 %).

![Carte du coût](qdg_map.png)

Carte à 25 dB-Hz, grille ±300 km : les deux QDG ont un pic net sur l'émetteur (les arcs sont les courbes
d'iso-Doppler des 27 acquisitions) ; le coût 2 étapes est plat car ses FOA sont du bruit.

### B. Données réelles Iridium, 2 étapes (`ira_doppler_2step.py`)
FOA de chaque salve IRA (iridium-toolkit) + position du satellite contenue dans le message IRA. Inconnues :
latitude, longitude et un décalage de fréquence par satellite. Point de départ : centre de la France,
recherche sur ±800 km. Erreur mesurée par rapport à la position RTK de référence (on suppose que
l'enregistrement du 19/10 a été fait au même endroit ; coordonnées non publiées).

| Fichier | Salves | Satellites | Durée | Orbite = positions IRA lissées | Orbite = TLE + décalage temporel |
|---|---|---|---|---|---|
| `ira_261019_1215_sans_correction` | 188 | 2 | 600 s | 18,3 km | **4,0 km** |
| `ira_261019_1239_correction_m19.7ppb` | 41 | 1 | 261 s | 9,8 km | **3,65 km** |
| les deux | 229 | 3 | | 16,5 km | **2,95 km** |

Ce qui a été trouvé en chemin :
- La mesure de fréquence par salve est bonne : d'une salve à la suivante, le résidu ne varie que de ~8 Hz.
- **L'altitude décodée dans les IRA est biaisée de +20,7 km** (convention de rayon d'iridium-toolkit) ; la
  direction (lat/lon) est juste à ~1–2 km près. Avec ce rayon trop grand, la vitesse satellite déduite des
  IRA est trop forte de ~2,7 %, d'où un résidu systématique de ±200 Hz et 10–18 km d'erreur.
- Correction : orbites TLE (SGP4, `tle_orbits.py`) du satellite Iridium NEXT correspondant, retrouvé en
  comparant les directions IRA aux trajectoires TLE, avec un décalage temporel par satellite (la dérive
  d'une vieille TLE est surtout le long de la trace). Correspondances : IRA 3 = IRIDIUM 163, 23 = 165,
  13 = 164, 94 = 154.
- Les décalages de fréquence trouvés sont presque les mêmes pour tous les satellites (+147 à +162 Hz,
  soit ~95 ppb) : c'est notre TCXO ; un seul décalage commun donne le même résultat (3,1–3,7 km).
- Limite restante : les TLE datent du 05/12, soit 47 jours après les données (IRIDIUM 154 : 9 km d'écart
  en travers de la trace, qu'un décalage temporel ne corrige pas). Avec un enregistrement neuf et des TLE
  du jour, on attend mieux (~1 km, à vérifier).

Environnement : `python3 -m venv --system-site-packages .venv && .venv/bin/pip install sgp4`
(le `.venv` n'est pas versionné). TLE : `tle/iridium-NEXT_261205.tle` (Celestrak, groupe iridium-NEXT).

### C. Chaîne I/Q Iridium : QDG contre 2 étapes (testée sur simulation)

Chaîne (`iri_*.py`) :
1. `iri_extract.py` : capture RAW8 24 Méch/s → CH1 décimée à 125 kéch/s autour du canal ring alert
   (1626,270833 MHz), par découpe de la FFT de blocs de 1,1 s. **Les deux sens du spectre** sont écrits
   (`ra_P` : RF = F_LO + f, `ra_M` : RF = F_LO − f), car `raw8.py` dit « spectre inversé » alors que la
   page Iridium de l'appli faisait F_LO + f : le bon sens est choisi après coup (voir 3).
2. `iri_bursts.py` (compression) : les salves simplex Iridium commencent par 2,56 ms de porteuse pure
   (préambule de 64 symboles), un signal à bande étroite, le cas où la QDG marche. Trames de 2,56 ms, pas
   1,28 ms, FFT complétée à 4096 points (30,5 Hz) ; on garde la meilleure trame de chaque salve et ses cases
   au-dessus du seuil (PFA 10⁻³). Résultat : 0,06 % des octets du flux.
3. `iri_solve.py` : satellites par TLE, pas de décodage ni d'association salve → satellite.
   - QDG : somme, sur les salves et les satellites en vue, du SNR à la case du Doppler prédit (table
     élargie aux niveaux grossiers, puis ±1 case ; moyenne du bruit retirée).
   - 2 étapes : FOA de chaque salve au-dessus de 13 dB, moindres carrés robustes (écart limité), chaque salve
     prise sur le satellite qui l'explique le mieux.
   - Inconnues : latitude, longitude, décalage de fréquence b (TCXO) ; recherche du grossier au fin
     (±1200 km → 5 m).
   - Mauvais sens du spectre : le Doppler est retourné, aucune salve ne colle (qualité 2 étapes ≈ 0).
4. `courbe_bruit.py` : on ajoute du bruit au flux (SNR −att dB) et on relance 2 et 3 : la courbe principale.
5. `ref_gps.py` : GPS L1 de CH2 (même TCXO, même fichier) → position de référence (privée) et **heure exacte
   du début du fichier** (le Doppler Iridium varie jusqu'à 300 Hz/s : 0,1 s d'erreur d'heure = 30 Hz).

Tests sur simulation (`sim_iridium.py` : vrais satellites TLE, salves ring alert préambule + QPSK,
b = −154 Hz, C/N0 40–52 dB-Hz, position de test) :

| Test | Résultat |
|---|---|
| RAW8 synthétique 20 s (2 bits, spectre inversé) → extraction → salves | sens M : 53/53 salves, FOA écart médian −0,3 Hz, rms 31 Hz ; sens P : bruit seulement |
| Chaîne complète `traiter.sh` sur RAW8 synthétique 120 s | bon sens choisi seul (qualité 0,93 contre 0) ; 2 étapes 0,40 km, QDG 2,1 km |
| Flux 600 s, 8 satellites, sans bruit ajouté | QDG 0,14 km, 2 étapes 0,10 km, b retrouvé (−151 / −155 Hz) |

Courbe principale (flux 600 s simulé, `courbe_sim.csv`) :

| Bruit ajouté | Salves | Salves > 13 dB | QDG | 2 étapes |
|---|---|---|---|---|
| 0 dB | 4100 | 2620 | 0,14 km | **0,10 km** |
| 6 dB | 2733 | 1044 | 0,67 km | **0,22 km** |
| 10 dB | 1849 | 85 | **1,23 km** | perdu (1185 km) |
| 13 dB | 1421 | 7 | **0,83 km** | perdu |
| 16 dB et plus | ~1300 | 2 | perdu | perdu |

![Courbe simulée](courbe_sim.png)

- Signal fort : les 2 étapes sont un peu plus précises (la FOA interpolée est plus fine que la table à
  30 Hz de la QDG).
- Signal faible : avec un seuil de 13 dB, les 2 étapes décrochent dès 10 dB de bruit ajouté et la QDG tient
  jusqu'à 13 dB.
- **Mais ce gain vient du seuil, pas de la méthode.** Avec un seuil de 10 dB (toutes les salves détectées),
  les 2 étapes tiennent aussi bien que la QDG : 1,19 km à +10 dB, 0,73 km à +13 dB (QDG : 1,23 et 0,83 km).
  Nos 2 étapes font des moindres carrés robustes et rattachent chaque salve au satellite qui l'explique le
  mieux, sans étape d'association à part : elles sont déjà « presque directes ». Le gain de la QDG
  annoncé par l'article est surtout un gain de **calcul et de volume de données** (0,06 % du flux gardé,
  pas de décodage). Pour l'instant, la simulation ne montre pas de gain de sensibilité face à des 2 étapes bien
  réglées. `courbe_bruit.py` trace donc les deux réglages des 2 étapes ; c'est la vraie capture
  qui dira si la différence existe (multitrajets, salves qui se chevauchent, plusieurs satellites sur le
  même canal).

Pièges trouvés en préparant :
- **Le `TIME` des fichiers `.tag` de pocket_dump est en GPST, pas en UTC** (`pocket_dump.c:357`,
  `utc2gpst(timeget())`) : 18 s d'avance. Vérifié sur la capture RTK du 05/12 : horloge du PC − GPS = +2 ms
  une fois corrigé (+18 002 ms avant).
- gr-iridium (`iridium-extractor`) est cassé sur ce PC : compilé pour Python 3.12, le système est en 3.14 ;
  pas utilisé (la FOA vient de notre propre chaîne).
- Disque : 36 Go libres le 05/12 ; 2 voies en INT8X2 à 24 Méch/s = 96 Mo/s (15 min = 86 Go, impossible) →
  RAW8 (`pocket_dump -r`, 24 Mo/s, 10 min = 14,4 Go).

### Test rapide du 06/12 (antennes actuelles, 60 s)
Antenne L1 sur CH1 (en Iridium, conf `elise_IRIDIUM_24MHz`), antenne de CH2 sur GPS L1, carte à l'intérieur
près de la fenêtre. `enreg_lundi.sh 60` puis `traiter.sh` (données : `data/exp_261206_iridium/`, 1,4 Go).
- GPS sur CH2 : 17 fixes (dispersion 4,9 m) → référence et heure exacte ; horloge du PC − GPS = −132 ms
  (d'où l'intérêt de prendre l'heure du GPS).
- **L'antenne L1 reçoit Iridium** : salves à ~30 dB toutes les 4,32 s (rythme des diffusions Iridium) de
  **IRIDIUM 171**, qui se levait à 3–7° d'élévation ; FOA − Doppler TLE = −5 Hz (médiane).
- **Sens du spectre : P (RF = F_LO + f), non inversé.** Le sens M ne colle à aucun satellite.
  Le commentaire de `raw8.py` disait « spectre inversé (f_éch = F_LO − F_RF) » : corrigé le 06/12 avec
  ton accord (CH2 et INT8X2 pas revérifiés).
- Masque d'élévation : le masque nominal Iridium (8,2°) cachait IRIDIUM 171 → `--elmask` (0° par défaut).
- Position (59 s, un seul satellite utile) : **2 étapes 3,26 km** (b = +6 Hz, 65 % des salves expliquées),
  QDG 54,9 km. Avec un seul passage court, la QDG (table à 30 Hz) glisse le long de la vallée de la
  géométrie ; la FOA interpolée des 2 étapes est bien plus fine. Il faut plusieurs satellites et 10 min.

### Capture de 10 min du 06/12 (mêmes antennes)
`acq_complete.sh 600` (données : `data/exp_261206_1342_iridium/`, I/Q de 14,4 Go mis à la corbeille après
traitement ; restent le journal GPS, les salves `b_P.npz` et la courbe).
- 5926 salves de **7 satellites** en 598 s, sens P (le sens M : 2211 salves, erreur 500–1000 km, écarté).
- **2 étapes : 0,54 km** (b = +6 Hz) ; **QDG : 1,27 km** (b = +41 Hz).
- Courbe (`qdg/courbe.csv`) :

| bruit ajouté | salves | QDG | 2 étapes > 13 dB | 2 étapes > 10 dB |
|---|---|---|---|---|
| 0 dB | 5926 | 1,27 km | 0,54 km | 0,56 km |
| 4 dB | 4322 | 1,22 km | 0,51 km | 0,48 km |
| 8 dB | 3216 | 0,60 km | 0,47 km | 0,27 km |
| 10 dB | 2775 | 1,81 km | 0,68 km | 0,47 km |
| 12 dB | 2459 | 0,80 km | 0,74 km | 0,81 km |
| 14 dB | 2173 | 0,87 km | 0,70 km | 0,54 km |
| 16 dB | 1937 | 2,67 km | 0,59 km | 0,40 km |

- Lecture : jusqu'à +16 dB, l'erreur **ne grandit pas avec le bruit** : elle est dominée par un biais
  (orbites TLE, modèle, datation), pas par le bruit. Les salves sont fortes (~50–58 dB dans l'appli),
  la limite de sensibilité est plus loin : il faut prolonger la courbe (+20 à +30 dB) pour la trouver.
- Sur données réelles, **les 2 étapes font mieux que la QDG à tous les niveaux** ; la QDG oscille
  (0,6–2,7 km), signe que sa recherche sur grille tombe sur des plateaux. Contrairement à la simulation,
  rien ici ne montre un avantage de sensibilité de la QDG. *(Courbe faite avec l'ancien solveur : voir
  la correction ci-dessous.)*

### Correction du solveur QDG (06/12, trouvée en portant la chaîne dans l'appli)
Aux niveaux fins, `iri_solve.py` élargissait la table de ±1 case (30 Hz). Le pic du préambule (lobe
principal ±390 Hz, sommet très plat) devient alors un **plateau** : position et décalage b glissent
ensemble le long d'une vallée, et le premier maximum rencontré (un bord du plateau) était gardé.
Sur salves synthétiques (test `IridiumQdgTest` de l'appli), la QDG s'arrêtait à 2,1 km alors que le coût
au vrai point était plus élevé (recherche exhaustive : maximum exactement au vrai point).
Correction : niveaux fins **sans élargissement, interpolation linéaire** entre cases, et en cas
d'égalité le **centre** des points ex aequo. `--legacy` garde l'ancien solveur.

| capture | méthode | ancien (`--legacy`) | corrigé |
|---|---|---|---|
| 10 min, 7 satellites | QDG | 1,27 km (b +41 Hz) | **0,35 km (b +8 Hz)** |
| 10 min, 7 satellites | 2 étapes | 0,54 km (b +6 Hz) | 0,54 km (b +6 Hz) |
| 60 s, 1 passage bas | QDG | 54,9 km | 48,5 km |
| 60 s, 1 passage bas | 2 étapes | 3,26 km | 3,48 km |

Sur la capture de 10 min, **la QDG corrigée fait mieux que les 2 étapes**, et son b rejoint celui des
2 étapes (+8 / +6 Hz). Avec un seul passage court (60 s), aucune méthode ne converge. La courbe contre le
bruit n'a pas été refaite avec le solveur corrigé (I/Q supprimés, corbeille vidée le 06/12).

### QDG en temps réel dans l'appli EliseSDR (06/12)
Page Iridium → panneau « Géolocalisation QDG en temps réel (orbites TLE) », démarré avec « Start
Iridium monitor » (conf `elise_IRIDIUM_24MHz`, CH1 sur Iridium, CH2 sur GPS L1 pour la référence).
- `core/Sgp4.kt` : SGP4 (proche Terre, WGS-72) + passage TEME → ECEF ; écart à la bibliothèque Python
  `sgp4` < 2 m et < 1 cm/s jusqu'à 1,5 jour après l'époque (`Sgp4Test`).
- `core/IridiumQdg.kt` : chaque salve du détecteur natif dans le canal ring alert (±45 kHz) est
  compressée (préambule de 2,56 ms, cases > seuil CFAR, 64 au plus) ; toutes les 30 s, QDG (somme sur
  les satellites, comme l'article) et 2 étapes, même grille grossière → fine que `iri_solve.py` corrigé,
  1200 salves au plus par méthode et par calcul. TLE Iridium NEXT téléchargés chez Celestrak (rafraîchis
  au-delà de 24 h, gardés dans le dossier `iridium` de l'appli).
- Heure des salves : temps Iridium des trames IBC dès qu'il y en a (médiane de l'écart horloge système −
  temps d'émission Iridium ; le satellite est pris à l'instant d'émission), sinon l'horloge du PC.
- Relecture (agent `reviewer`) corrigée : centre du plateau limité à la zone ex aequo **connexe** au
  maximum (et pas de fix si le plateau couvre plus de la moitié de la grille), calcul annulable et sur un
  seul fil, pas de résultat périmé après « Stop », lecture/écriture de `IridiumPpm` synchronisées,
  écriture atomique des TLE et avertissement au-delà de 7 jours. `iri_solve.py` utilise la même
  connexité (résultat réel inchangé : QDG 0,35 km, 2 étapes 0,54 km).
- Affichage : erreur contre le fix GNSS du récepteur (jamais la position, sauf interrupteur « Afficher la
  position »), b, qualité, et courbe de l'erreur en fonction du temps (c'est le « temps réel » de la vidéo).
- Différences avec la chaîne Python : seules les salves vues par le détecteur natif (6 dB dans 23 kHz)
  sont utilisées, le bruit est la médiane de la bande de la salve, la recherche part de (46,5° N ; 2,5° E)
  ±1200 km ou du fix GNSS arrondi à 5°.
- Tests (`IridiumQdgTest`) : compression d'une salve synthétique (préambule + QPSK) → FOA à 8 Hz près ;
  1200 salves synthétiques sur 10 min depuis les vrais TLE → QDG 38 m, 2 étapes 31 m, b à 1 Hz près ;
  ~5 s de calcul QDG sur le PC.

### Deux antennes (PDOA) et trames IRA : vérifications du 06/12

**Orientation par la phase** (`pdoa_test.sh 600` puis `pdoa_solve.py`, `data/exp_261206_1541_pdoa`, 10 min,
antennes à 50 cm, CH1 à droite de CH2 face à une fenêtre orientée à ~260° au téléphone : base attendue ~350°) :

| | Valeur |
|---|---|
| Doppler QDG / 2 étapes | 0,81 km (b +15 Hz) / 1,38 km (b +12 Hz) |
| Salves de phase | 1054 (cohérence ≥ 0,2), 793 attribuées à 4 satellites |
| Azimut CH2 → CH1 | **327,5°**, R = 0,87 (second pic 32°, R = 0,80) ; même valeur au point de référence |
| Phase résiduelle | 32° rms, avec une dérive lente (+50° → −20°) sur le satellite principal et des décalages par satellite |
| Position par la phase seule | 87,7 km : une base de 50 cm donne une direction, pas une position |

- Le pic à ~328° revient sur la capture indépendante de 2 min (4° / 328°) ; le second pic change (4° → 32°).
  Les deux pics sont symétriques par rapport au nord : ambiguïté miroir des passages quasi polaires.
- 327,5° est à 22° des ~350° attendus, mais ces 350° viennent d'une boussole de téléphone à l'intérieur.
- Résidus par satellite (+100°, −50°) et dérive : multitrajets près de la fenêtre, centre de phase des antennes,
  ou base pas tout à fait horizontale. Non résolu.
- Test proposé, indépendant de toute boussole : tourner la base de 90° et vérifier que l'azimut tourne de 90°.

**Trames IRA décodées** (l'appli écrit `~/EliseSDR/iridium/ira_*.jsonl` sans les TMSI ; `verif_ira.py`, avec le
fix GNSS de l'appli comme référence) :
- 17:46, 5 min, 1 satellite : décalage de temps +0,08 s, b +12 Hz (dispersion 5 Hz), association 52/52.
- 17:59, 5 min, 2 satellites : décalages +0,06 et +0,16 s, **b +21 Hz sur les deux** (dispersion 5 et 3 Hz),
  association 18/18. Un même b sur des satellites différents valide le modèle Doppler et les orbites TLE ; la base
  de temps (horloge du PC corrigée par les IBC) est juste à mieux que 0,2 s.
- Centres de faisceau : 37 à 885 km du fix (on reçoit aussi les faisceaux voisins) : pas un contrôle de position.
- b change de 9 Hz entre deux sessions (dérive du TCXO, ~5 ppb) : sans effet, b est estimé à chaque calcul.

### Un TCXO, deux constellations : oscillateurs des satellites Iridium contre le GPS (06/12, `osc_iridium.py`)

Les deux voies de la carte partagent le TCXO : le GNSS (CH2) donne son erreur (pente du biais d'horloge, horloges
atomiques), Iridium (CH1) donne `b`. Écart de porteuse du satellite : `f - F_RA - fd + eps F_LO`. Session de l'appli
17:59–18:56 (carte dehors), 214 trames IRA, 8 satellites ; figure `data/osc_iridium_261206.png`.

| | Résultat |
|---|---|
| TCXO par le GNSS | −13,6 ppb (−12,6 à −15,0 ppb sur 54 min, carte au froid) |
| TCXO par Iridium seul − par le GNSS | −0,4 ppb en médiane, ±4,6 ppb (IQR) par trame (fréquence du démodulateur, ±5 Hz) |
| Décalage d'orbite TLE → positions IRA | +0,04 à +0,18 s, **même signe sur les 8 satellites** : systématique, pas une erreur de TLE |
| Écart des porteuses (orbite à l'heure de la trame) | +0,7 Hz médiane, écart type 3,4 Hz entre satellites |
| Ajustement `écart = c + tau × pente du Doppler` | **tau = −0,059 ± 0,006 s**, c = −4,6 ± 0,8 Hz (−2,8 ppb), résidu 6 Hz |

- **Ce n'est pas l'heure de l'appli** : les 517 salves IRA tombent à 0,8 ms (±1 ms) du début de la trame de 90 ms,
  là où les attend la constante de 59,2 ms d'iridium-toolkit (garde + préambule ; ~63 ms si l'heure était en retard).
- **Ce sont les TLE publics** : avec les éphémérides supplémentaires de Celestrak (données de l'opérateur,
  `tle/iridium-supgp_261206.tle`), sur 245 trames :

  | Éphémérides | tau | Écart des porteuses Iridium / GPS | Résidu |
  |---|---|---|---|
  | GP publics (iridium-NEXT) | −45 ± 7 ms | −1,6 ppb | 6,8 Hz |
  | **SupGP (opérateur)** | **+8 ± 5 ms** | **−0,4 ± 0,4 ppb** | **4,9 Hz** |

  Les GP publics placent les satellites ~400 m en retard le long de la trace (même signe pour tous). L'appli
  télécharge maintenant les SupGP en premier (GP en secours) ; `verif_ira.py` et `osc_iridium.py` les prennent par défaut.
- Résultat : **les porteuses des satellites Iridium s'accordent avec le temps GPS à moins de 1 ppb** (mesure par
  satellite limitée par la fréquence du démodulateur, ±5 Hz par trame).
- **Session complète avec SupGP** (17:59–19:04, 326 trames, 10 satellites, `data/osc_iridium_261206_supgp.png`) :
  écart des porteuses de −4,5 à +0,9 Hz selon le satellite (−2,8 à +0,6 ppb), **médiane −1,2 ppb**, écart type
  entre satellites **1,7 Hz** (3,4 Hz avec les GP publics) ; avec 4 à 8 Hz de dispersion par trame et 3 à 96 trames
  par satellite, cet écart est surtout du bruit de mesure : pas de satellite distinct des autres à ce niveau.
  Le −1 ppb commun peut venir d'Iridium, du TCXO vu par le GNSS ou du tau résiduel (+8 ms) : ±1 ppb.
- **Trois estimateurs de fréquence** (session 19:22, mêmes trames ; l'appli enregistre `freq_hz` démodulateur,
  `freq_qdg_hz` préambule, `freq_fine_hz` raie x⁴ sur toute la salve, interpolée ; `osc_iridium.py --freq`) :
  dispersion par trame 4,7–7,7 Hz (démodulateur, pic de FFT sans interpolation), 12–14 Hz (QDG, 2,56 ms de
  préambule), **1,1–5 Hz (fin)** ; résidu de l'ajustement 2,6 Hz (fin) contre 4,2 Hz (démodulateur).
- **Erreur d'orbite par satellite, même avec les SupGP** : l'écart suit la pente du Doppler le long de chaque passage
  (corrélation 0,74). Modèle `écart = c_s + tau_s × pente du Doppler` : tau_s = +34 à +42 ms (~250–310 m le long de
  la trace) pour IRIDIUM 154, 165, 166 (session 19:22), +8 ms en moyenne sur 10 satellites (session 17:59).
  Ce n'est pas l'heure de l'appli : la correction IBC reste stable à ±5 ms dans chaque session.
- Écart des porteuses, erreur d'orbite retirée : IRIDIUM 165 −0,43 ± 0,53 ppb, 154 +1,06 ± 0,36 ppb, 166 +0,77 ±
  0,32 ppb ; moyenne pondérée +0,68 ppb ; chi2 5,5 pour 2 ddl (p ≈ 0,06) : pas de différence établie entre satellites.
  **Conclusion : les porteuses Iridium suivent le temps GPS à ~1 ppb, sans écart propre à un satellite au-delà de
  ~1 ppb** ; aller plus loin demanderait des orbites meilleures que les SupGP.
- Le décalage des positions IRA (+0,04 à +0,20 s, même avec les SupGP) vient du contenu des trames IRA : position
  annoncée en avance. Ne pas recaler les orbites dessus pour mesurer des fréquences.
- Le principe (référence commune GPS + Iridium au sol) figure dans des brevets du service de temps Iridium
  (EP2754254A1) ; pas trouvé de mesure publiée par satellite avec du matériel bon marché.

## Lundi 07/12 au labo : protocole

Montage : antenne **Iridium du labo sur CH1**, ton **antenne L1 sur CH2**, près d'une fenêtre ou dehors,
appli EliseSDR fermée. Conf `software/configs/pocketsdr/elise_IRIDIUM_24MHz.conf` (existe déjà :
CH1 1621,25 MHz N entier, filtre 16,4 MHz ; CH2 1575,42 MHz N entier).

```bash
cd ~/Desktop/gnss_receiver_max2771
experiments/261205_geoloc_qdg/enreg_lundi.sh 600      # ~17 min : capture 10 min + vérifications (GPS ≤ 5 min)
```
Le script vérifie la carte et la place disque, télécharge les TLE du jour, reconfigure les MAX2771 (`-c`,
jamais l'EEPROM), enregistre, puis vérifie tout de suite :
- GPS sur CH2 : « N GPS fixes … PC clock − GPS = … ms » (sinon : antenne L1 à vérifier) ;
- Iridium sur CH1 : nombre de salves > 20 dB dans les 2 sens (un des deux sens doit en avoir beaucoup plus).

Si les deux vérifications sont bonnes, la capture est valable. Traitement (au labo ou à la maison) :
```bash
experiments/261205_geoloc_qdg/traiter.sh data/exp_261207_iridium       # ~40 min avec la courbe
```
Sorties dans `data/exp_261207_iridium/qdg/` : erreurs QDG et 2 étapes dans les 2 sens, bon sens, `courbe.png`.
Ensuite, avec ton accord, supprimer `if_raw8.bin` (14,4 Go) : tout ce qui sert est dans `qdg/` (~1,2 Go).

## Suite
1. ~~Orbites Iridium par TLE~~ fait (2,95–4,0 km).
2. C : capture du 07/12 au labo, puis `traiter.sh` (chaîne prête, voir ci-dessus).
3. Pistes : utiliser aussi les autres canaux simplex et la partie QPSK des salves (élévation à la puissance 4)
   pour plus d'énergie ; GNU Radio pour la cascade en direct (réparer gr-iridium pour avoir les IRA décodées
   sur la même capture et comparer avec l'étape B).
