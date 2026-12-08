# EliseSDR : modifications du cœur Pocket SDR et de RTKLIB, algorithmes et résultats

**Récepteur GNSS à deux canaux MAX2771 : rapport final de projet**

- Auteur : Mohamed Amine Hamidi Touati
- Date : 2026-10-28
- Langue : français
- Public : enseignant et jury de projet
- Annexes : `01_pocketsdr_modifications.md`, `02_rtklib_modifications.md`, `03_algorithmes_resultats.md` (conservés tels quels, voir « Annexe B »)

## Résumé

**Le système.** EliseSDR est un récepteur GNSS logiciel. Une carte à deux puces MAX2771 (une par canal radio, avec un TCXO de 24 MHz commun) envoie des échantillons I/Q de 2 bits à un microcontrôleur FX2LP en USB 2.0. Le traitement tourne sur un téléphone Android ou un PC Linux. Il repose sur le cœur Pocket SDR de Tomoji Takasu (version 0.20, commit `03787da`) et sur RTKLIB 2.4.3 b34 de Takasu, dans la variante livrée avec Pocket SDR. Ce n'est **pas** RTKLIB demo5 : aucun code demo5 n'a été trouvé (section 4.2).

**Ce qui a été changé.**
- Cœur Pocket SDR : 5 fichiers modifiés (+218/-8 lignes) pour le portage USB Android, les hooks vers l'application, la stabilité des boucles de poursuite pour les codes longs, l'époque GLONASS seul, le positionnement ponctuel bi-fréquence, le lissage de Hatch, un filtre de Kalman statique et la correction du retard de groupe des filtres FI (section 3).
- RTKLIB : 2 fichiers modifiés (`pntpos.c`, `rtkpos.c`, soit +420/-1 lignes) et 1 fichier ajouté (`rtkext.h`). Toutes les extensions sont sous `#ifdef` et, mises à zéro, redonnent RTKLIB 2.4.3 (section 4).
- Code propre au projet : moteur RTK (`rtk_engine.c`), détecteur de sauts de cycle par TDCP (`slip_tdcp.c`), harnais de rejeu, et 12 outils Python d'analyse (sections 4 et 5).
- Algorithmes retenus après mesure : offset d'antenne L2 (deux antennes), détecteur TDCP, minimum de 8 ambiguïtés DD, correction du retard des filtres FI, bande de DLL à 0,25 Hz. Plusieurs idées tirées d'articles ont été testées puis rejetées (section 2).

**Résultats principaux** (RTK en direct, base à environ 200 m, antennes statiques, session du 28/10 ; détail en section 6) :

| Mesure | Valeur | Source |
|---|---|---|
| Taux de fix RTK en direct | 72 à 84 % (72 % le 28/10 à 12:19, 84 % à 14:02) | `rtk_live_1028/RESULTATS.md`, `rtk_loops_1028/RESULTATS.md` |
| Faux fix (plus de 5 cm de la référence) sur les sessions validées du 28/10 | 0 | idem, `rtk_pll5_1028/RESULTATS.md` |
| Erreur médiane des fix | 0,8 à 1,7 cm | idem |
| Premier fix (TTFF) | 157 s à froid, 46 s à chaud, 4 s en cinématique après redémarrage du RTK avec poursuite établie | `rtk_pll5_1028/RESULTATS.md`, [J 2026-10-28] |
| Position simple (SPP), avec Hatch 100 s | 3,5 m RMS horizontal (3,54 m, 7,30 m à 95 %) | [J 2026-10-28] |

**Réserves.** Tous ces résultats viennent de sessions de 10 à 25 min, antennes immobiles, contre un mur de fenêtre. Le mouvement n'est pas démontré : avec la PLL à 5 Hz, un déplacement à la main de 30 cm fait perdre le fix (15 satellites suivis, puis 3). Un test PPK du 28/10 avec le `rnx2rtkp` d'origine n'a fixé que 1 % des époques sur ces données, ce qui montre que les ajouts d'EliseSDR sont nécessaires ; un essai de mouvement propre reste à faire (section 8). Plusieurs réglages par défaut du code diffèrent des valeurs recommandées par les mesures (annexe A).

Le travail n'est pas entièrement commité (annexe A, point 7).

## Sommaire

1. Système et bases logicielles
2. Problèmes, causes et algorithmes
3. Modifications Pocket SDR
4. Modifications RTKLIB et moteur RTK
5. Code application et outils
6. Résultats de synthèse
7. Articles utiles
8. Limites et travaux futurs
- Annexe A : points ouverts et contradictions
- Annexe B : fichiers annexes
- Sources et affirmations non vérifiées

---

## 1. Système et bases logicielles

### 1.1 Le système

EliseSDR combine une carte RF, un cœur de traitement du signal et une application.

- **Carte** : 2 x MAX2771 (CH1 = U1, LNA bande haute ; CH2 = U2, LNA bande basse), TCXO 24 MHz commun, FX2LP en USB 2.0, échantillons 2 bits I/Q (détail en 1.4).
- **Cœur** : Pocket SDR v0.20 (acquisition, poursuite, décodage de navigation, PVT), compilé avec l'application.
- **RTK** : RTKLIB 2.4.3 b34 (variante Pocket SDR) avec les extensions d'EliseSDR. La base arrive en RTCM3 par NTRIP, le rover vient du PVT de Pocket SDR.
- **Application** : Android et Linux de bureau. Une même bibliothèque native (`libpocketsdr_jni.so`) contient le cœur et RTKLIB.

Aucune coordonnée absolue n'apparaît dans ce rapport : seuls des écarts à une référence sont donnés. Aucun identifiant du serveur NTRIP n'est reproduit.

Chemins abrégés, valables dans tout le rapport :

- `APP` = `android_app/elisesdr-android/app/src/main/cpp/third_party/rtklib/src` (RTKLIB compilé dans l'app)
- `CPP` = `android_app/elisesdr-android/app/src/main/cpp`
- `TEST` = `android_app/elisesdr-android/app/src/test/native`

### 1.2 Bases logicielles et références amont

La règle suivie dans tout le rapport : AVANT désigne la version d'origine (stock), APRÈS la copie de l'application.

#### Pocket SDR

| Élément | Valeur |
|---|---|
| Dépôt | https://github.com/tomojitakasu/PocketSDR.git |
| Commit | `03787da53c65a8eb291eec571b6412ec470aeb17` (2026-08-08, « Fix sat_id() for BeiDou (B1C, B2A, B2I). ») |
| Version de la bibliothèque | `#define SDR_LIB_VER "0.20"` (`src/pocket_sdr.h:52`, identique côté stock et côté app) |
| Source du hash | fichier `android_app/elisesdr-android/app/src/main/cpp/third_party/pocketsdr/UPSTREAM_COMMIT` |
| Récupération | `git init && git fetch --depth 1 origin 03787da5… && git checkout FETCH_HEAD` dans un répertoire temporaire vide. Le dépôt n'a renvoyé aucun tag via `git ls-remote --tags`, d'où l'emploi du hash exact. |

La copie locale `third_party/PocketSDR-master/PocketSDR/src` est **identique** au stock
(`diff -rq -w` sans aucune sortie). Seul `lib/build/` y contient en plus des objets compilés (`*.o`, `*.a`, `*.so`).

Copie analysée : `android_app/elisesdr-android/app/src/main/cpp/third_party/pocketsdr/src` (cœur) et
`.../cpp/third_party/rtklib/` (RTKLIB). Les deux sont compilées par `app/src/main/cpp/CMakeLists.txt`.

#### RTKLIB

| Rôle | Source | Version exacte |
|---|---|---|
| RTKLIB d'origine | `https://github.com/tomojitakasu/RTKLIB.git`, tag `v2.4.3-b34` (`git clone --depth 1 --branch v2.4.3-b34`) | commit `180043ee24b6d2b168f98b64be15f69d50046b1a`, « RTKLIB 2.4.3 b34 », 29/12/2020 |
| RTKLIB de Pocket SDR | `https://github.com/tomojitakasu/PocketSDR.git`, `lib/RTKLIB/src` | commit `03787da53c65a8eb291eec571b6412ec470aeb17` (08/08/2026) |
| Copie dans le dépôt | `third_party/PocketSDR-master/PocketSDR/lib/RTKLIB/src` | `diff -rq` contre le clone Pocket SDR ci-dessus : **aucune différence** |

Les dépôts téléchargés ont été traités comme des données : aucun script n'a été exécuté.

##### Preuves de la version

- `APP/rtklib.h:71` `#define VER_RTKLIB  "2.4.3"` et `APP/rtklib.h:73` `#define PATCH_LEVEL "b34"`. Le stock porte les mêmes valeurs aux lignes 60 et 62. Le décalage de 11 lignes vient de l'en-tête « branch for Pocket SDR ».
- `third_party/rtklib/readme.txt` : « RTKLIB branch for Pocket SDR, based on 2.4.3 b34. https://github.com/tomojitakasu/RTKLIB/tree/rtklib_2.4.3 ».
- En-têtes de fichiers, par exemple `APP/rtklib.h` : `branch for Pocket SDR / 2026/06/01 0.1 add almanac decoder functions` ; `APP/rcvraw.c` : `2024/04/03 0.1 delete receiver dependent functions ... 2026/06/01 0.3 add almanac decoder functions for GLO,GAL,BDS`.

Résumé des deux bases :

| Composant | Version | Référence exacte |
|---|---|---|
| Cœur Pocket SDR | v0.20 (`SDR_LIB_VER "0.20"`) | `https://github.com/tomojitakasu/PocketSDR.git`, commit `03787da53c65a8eb291eec571b6412ec470aeb17` (2026-08-08) |
| RTKLIB | 2.4.3 b34, variante « branch for Pocket SDR » | dans le même commit (`lib/RTKLIB/src`) ; origine : `https://github.com/tomojitakasu/RTKLIB.git`, tag `v2.4.3-b34`, commit `180043ee24b6d2b168f98b64be15f69d50046b1a` (2020-12-29) |
| Dérivé de demo5 | **non** | verdict en 4.2 |

### 1.3 Méthode et statistiques de diff

Toutes les modifications sont mesurées par `diff` contre le stock, jamais d'après la mémoire. Le détail du cœur vient du document 01, celui de RTKLIB du document 02.

#### Cœur Pocket SDR

Commandes (chemins abrégés : STOCK = clone du commit ci-dessus, APP = `.../cpp/third_party`) :

```
diff -rq -w STOCK/src APP/pocketsdr/src
diff -ru -w STOCK/src APP/pocketsdr/src | diffstat
diff -ruN -w STOCK/lib/RTKLIB/src APP/rtklib/src | diffstat
```

Cœur Pocket SDR (`src/`). Le diff est identique avec et sans `-w` :

```
 pocket_sdr.h |    7 ++
 sdr_ch.c     |   12 ++++
 sdr_pvt.c    |  150 ++++++++++++++++++++++++++++++++++++++++++++++++++++++++---
 sdr_rcv.c    |   20 +++++++
 sdr_usb.c    |   37 ++++++++++++++
 5 files changed, 218 insertions(+), 8 deletions(-)
```

Les 13 autres fichiers sont identiques au stock : `sdr_array.c`, `sdr_cmn.c`, `sdr_code.c`, `sdr_code_gal.c`, `sdr_conf.c`,
`sdr_dev.c`, `sdr_fec.c`, `sdr_func.c`, `sdr_ldpc.c`, `sdr_nav.c`, `sdr_nb_ldpc.c`, `sdr_sdev.c` et `sdr_web.c`.
Le cœur n'a ni fichier ajouté ni fichier supprimé. `LICENSE.txt` est identique.

#### RTKLIB livrée avec Pocket SDR, comparée à l'application

RTKLIB (`lib/RTKLIB/src` du stock comparé à `third_party/rtklib/src` de l'app) :

```
 pntpos.c |   62 ++++++++++
 rtkext.h |   48 ++++++++      (fichier ajouté)
 rtkpos.c |  359 ++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++-
 3 files changed, 468 insertions(+), 1 deletion(-)
```

`rtklib_wrap.c` est identique au `lib/build/rtklib_wrap.c` du stock.

#### RTKLIB de l'application comparée au RTKLIB 2.4.3 b34 d'origine

**App contre RTKLIB 2.4.3 b34 d'origine** (`diff -ru -w <stock>/src APP | diffstat`) :

```
 convrnx.c        |   73 +-
 ephemeris.c      |   65 +
 pntpos.c         |   71 +
 ppp.c            |    2
 preceph.c        |    2
 rcv/septentrio.c |   78 +-
 rcv/ublox.c      |  169 ++++
 rcvraw.c         |  353 ++++++++-
 rinex.c          |    2
 rtcm3.c          |   39 -
 rtkcmn.c         |   17
 rtkext.h         | only (app)
 rtklib.h         |   64 +
 rtkpos.c         |  359 +++++++++-
 stream.c         |   24
 + 14 fichiers stock non compilés par l'app (convgpx, convkml, datum, download, gis, postpos, rtksvr, tle, rcv/crescent, javad, nvs, rt17, skytraq, ss2) : "only" côté stock
 29 files changed, 1164 insertions(+), 154 deletions(-)
```

Fichiers identiques au stock (0 ligne) : geoid, ionex, lambda, options, ppp_ar, rtcm, rtcm2, rtcm3e, sbas, solution, streamsvr, tides, rcv/binex, rcv/novatel. Tous les `.c` de `APP` figurent dans `CPP/CMakeLists.txt:51-60`.

**App contre RTKLIB de Pocket SDR** (`diff -ru -w <pocketsdr>/lib/RTKLIB/src APP | diffstat`), c'est-à-dire **la part propre à EliseSDR** :

```
 pntpos.c |   62 +
 rtkext.h |only
 rtkpos.c |  359 +++++++++-
 3 files changed, 420 insertions(+), 1 deletion(-)
```

**Attribution par fichier** (nombre de lignes `<`/`>` de `diff -w`) :

| Fichier | Pocket SDR vs stock | App vs Pocket SDR | Auteur du changement |
|---|---|---|---|
| rcvraw.c | 353 | 0 | Takasu (Pocket SDR) |
| rcv/ublox.c | 169 | 0 | Takasu |
| rcv/septentrio.c | 78 | 0 | Takasu |
| convrnx.c | 73 | 0 | Takasu |
| ephemeris.c | 65 | 0 | Takasu |
| rtklib.h | 64 | 0 | Takasu |
| rtcm3.c | 39 | 0 | Takasu |
| stream.c | 24 | 0 | Takasu |
| rtkcmn.c | 17 | 0 | Takasu |
| ppp.c, preceph.c, rinex.c | 2 chacun | 0 | Takasu |
| pntpos.c | 9 | 62 | Takasu (dérive d'horloge `dtr[5]`, `dtrp=0`) + **EliseSDR** |
| rtkpos.c | 0 | 359 | **EliseSDR** |
| rtkext.h | - | nouveau | **EliseSDR** |

Note de lecture des comptes. Les deux documents annexes n'utilisent pas la même unité. Le document 01 compte des lignes ajoutées et supprimées (`rtkpos.c` : +358/-1 ; au total 468 ajouts, 1 suppression, dont les 48 lignes de `rtkext.h`). Le document 02 compte les lignes changées de `diff -w` (`rtkpos.c` : 359 ; au total 420 + 1, sans `rtkext.h` que `diffstat` classe « only »). Les deux se recoupent : 420 + 48 = 468 ajouts, et 358 + 1 = 359 lignes changées dans `rtkpos.c`.

### 1.4 Matériel et chaîne de mesure

| Élément | Fait mesuré | Source |
|---|---|---|
| Carte | 2 x MAX2771 (CH1 = U1, LNA bande haute ; CH2 = U2, LNA bande basse), TCXO 24 MHz commun, FX2LP en USB 2.0, échantillons 2 bits I/Q | `tools/gen_elise_confs.py:3-8` |
| PLL des MAX2771 | toujours en integer-N : la PLL fractionnaire empêchait toute réception sur CH2 | `tools/gen_elise_confs.py:7` |
| Antennes | deux patchs : J1 (CH1) reçoit L1/E1/B1, J4 (CH2) reçoit L2/E5b. Elles sont à environ 10 cm l'une de l'autre. Vecteur L1 -> L2 mesuré : E +2,5 / N +9,7 / U -3,0 cm | `data/l2_fit_1022/elise.atx` (bloc `ELISE2ANT`, G02 : N 97, E 25, U -30 mm) |
| Bande de l'antenne J4 (balayage du bruit de ciel, AGC coupée) | J4 passe de **1210 à 1250 MHz** (niveau > 0 dB relatif) ; -6,9 dB à 1205, -3,9 dB à 1255, -14,4 dB à 1270 (B3), -15,8 dB à 1280 (E6), -16,4 dB à 1175 (L5). Apport de l'antenne : +20,6 dB à 1225 MHz | `data/ant_sweep/bilan.csv`, outil `tools/ant_sweep.py` |
| Conséquence | E6 (HAS), B3 et L5 ne sont pas reçus avec ces antennes : il faut une antenne multibande | `data/ant_sweep/bilan.csv`, `articles/26_*.md` |
| USB-C | R28 et R29 (5,1 kΩ) sont les résistances des broches CC1/CC2 du connecteur USB-C. Une seule est montée. Avec un câble USB-C <-> USB-C, la carte n'est alimentée que dans un sens (carte invisible pour `lsusb` dans l'autre sens) | `hardware/sdr_board_max2771/kicad/pcb.kicad_sch:13443-13454` (R28 5.1K), `:20602-20613` (R29 5.1K) ; montage d'une seule résistance : [J 2026-10-28] |
| 3 bits contre 2 bits | Le format 3 bits réel fonctionne, mais le C/N0 ne change pas : -0,26 dB en moyenne sur 4 satellites L1, ±0,5 dB en L2C. On garde 2 bits | [J 2026-10-28] (pocket_dump 5 s + pocket_acq) |

#### Simulations LTspice (`ltspice_simu/README.md`, `resultats.txt`)

| Simulation | Résultat | Conséquence |
|---|---|---|
| Entrée RF CH1 (L1) | Le schéma KiCad court-circuite C1 par L1, alors que le PCB est correct (C1 470 pF en série). RL 10-12 dB et perte d'environ 0,4-0,5 dB (cas 3, impédance LNA ajustée sur le datasheet) | Corriger le schéma (le PCB est bon) |
| Entrée RF CH2 (L2/L5/E5b/B3I) | Perte vers le LNA de 0,2 à 0,5 dB ; écart L2 / L5 ≤ 0,07 dB | Le réseau d'adaptation n'explique pas le L5 faible ; la cause est l'antenne (confirmé par `ant_sweep`) |
| Bias-tee | 4,964 V à l'antenne pour 20 mA (chute de 36 mV) ; fuite RF -58 à -62 dB | Rien à corriger |
| PLL du synthétiseur | fcomp = 60 kHz : bande de 7,0 kHz, **marge de phase 25,8°** (L1, ICP = 0), de 26 à 41° selon les cas | Proposition : C6 = 4,7 nF (58-65°), à valider en mesure |
| TCXO -> XTAL | 0,792 Vpp, mais 0,398 Vpp si un instrument 50 Ω est branché sur J2 (< 0,5 Vpp requis) | Mesurer J2 avec une sonde 10x |
| Quartz FX2 | +30 à +232 ppm selon la capacité parasite ; mesuré +331 ppm (24,007949 MHz) | Sans effet sur l'USB ; explique une famille de raies parasites |



### 1.5 Conventions et glossaire

Chaque chiffre renvoie à un fichier du dépôt, ou au journal de session quand aucun fichier de résultats n'existe (repère **[J aaaa-mm-jj]**, liste en fin de rapport).

Conventions :
- **faux fix** = solution FIX à plus de 5 cm (3D) de la référence, comme dans tous les fichiers `RESULTATS*`.
- **nf=1** = L1 seul, **nf=2** = L1 + L2 (ou E5b) ; **cin** = mode cinématique, **stat** = statique.
- **B0** = RTKLIB 2.4.3 d'origine rejoué avec le harnais `app/src/test/native/rtk_replay.c`.
- Statut : **actif par défaut** / **option** (interrupteur dans l'application, désactivé par défaut) / **rejeté** / **ouvert**.

| Terme | Sens dans ce rapport |
|---|---|
| fix / FIX | solution RTK avec ambiguïtés de phase entières validées (test de ratio) |
| float / FLOAT | solution RTK avec ambiguïtés réelles, non fixées |
| faux fix | solution FIX à plus de 5 cm (3D) de la référence ; critère unique du rapport |
| DD | double différence (entre deux satellites et entre rover et base) |
| SD | simple différence (entre rover et base) |
| TDCP | phase porteuse différenciée dans le temps, utilisée pour détecter les sauts de cycle |
| SPP | positionnement ponctuel (sans base) |
| TTFF | délai jusqu'au premier fix |
| AR | résolution des ambiguïtés entières ; LAMBDA est la méthode utilisée |
| FBW | code de largeur du filtre FI d'un MAX2771 dans le fichier de conf |
| ISB | écart d'horloge entre systèmes (ici GPS-Galileo) |
| TGD / BGD / DCB | biais de groupe émetteur (TGD, BGD) ou récepteur et satellite (DCB) |
| M1, M2, M3, N1, N2, W1 | méthodes testées, tirées d'articles (tableau 2.5 et section 7) |

Les références de position sont toujours données comme des écarts en mètres ou en centimètres, jamais comme des coordonnées.

---

## 2. Problèmes, causes et algorithmes

Chaque fiche suit le schéma : problème -> cause trouvée (avec la mesure) -> algorithme ou solution -> résultat chiffré -> statut. Les sous-sections 2.1 à 2.8 concernent le RTK, 2.9 à 2.11 la poursuite et le bruit de code, 2.12 à 2.15 les analyses hors ligne et le positionnement simple, 2.16 un problème resté ouvert.

### 2.1 Décalages fractionnaires L2 par satellite -> décalage d'antenne L2 (PCO à deux antennes)

- **Problème.** En L1+L2, le RTK ne fixe pas ou fixe faux. La double différence (DD) de phase L2 garde un résidu non entier, constant pendant une session et différent pour chaque satellite. En L1, ce résidu est d'environ 0. Exemple : G12 -0,35, G10 +0,35, G23 +0,39 cycle [J 2026-10-21].
- **Cause trouvée, par élimination mesurée :**
  1. La base est hors de cause : trois bases (deux F9P et un UM980) donnent les mêmes décalages, à 0,02 cycle près (G12 : -0,35 / -0,34 / -0,33) [J 2026-10-21] (`tools/l2_ddfrac.py`).
  2. Le logiciel est hors de cause : le même signal brut, traité deux fois avec des départs différents, donne des phases identiques à 0 ou 0,5 cycle près (`data/if_l2test_1022/adrdiff.py`) [J 2026-10-21].
  3. La table de décalages change d'un jour à l'autre (jusqu'à 0,76 cycle sur G28), donc une table fixe est inutilisable [J 2026-10-20].
  4. **Cause : les antennes L1 (J1) et L2 (J4) sont à deux endroits différents.** Chaque satellite voit l'écart sous un angle différent : `ΔΦ_L2 = u·b / λ2`. Quand on échange les antennes, la distance reste la même (9,2 puis 9,5-10 cm) et le sens s'inverse, comme prévu [J 2026-10-22].
- **Algorithme.** `tools/l2_antfit.py` cherche sur une grille le vecteur `b` (ENU) qui ramène tous les résidus DD L2 à un entier. Coût : `Σ 1 - cos(2π résidu)`. Le vecteur est ensuite déclaré à RTKLIB comme offset de centre de phase de l'antenne sur la fréquence 2 (`pcvr[0].off[1]`, voir section 5). Dans l'application, ce sont trois champs E/N/U en cm (section 5).
- **Résultat.** `b ≈ E +0,025 N +0,097 U -0,030 m`, ajusté sur 4120 mesures. Le résidu passe de 0,146 à 0,079 cycle rms. En rejeu de la même session de 20 min, le statique passe de **44 % de fix avec 37 faux** (L1+L2 sans correction) à **65 % de fix avec 2 faux**, et le cinématique de 20 % à 29 % [J 2026-10-22]. Le vecteur a été réajusté sur le 27/10 et vaut à peu près la même chose (E +1..+4,5, N +9..+11 cm) (`data/rtk_live_1027/RESULTATS_N2_live.md`). Contrôle indépendant dans l'analyse TEC : avec la correction, l'écart de forme du 25/10 baisse de 0,119 à 0,105 TECU (`data/iono/RESULTATS_iono.md` §4.3).
- **Statut.** **Option, réglée par l'utilisateur** : bouton « Use 2026-10-22 measurement » ; valeur 0/0/0 par défaut (`SettingsStore.kt`). Limite : le vecteur suppose que la plaque ne tourne pas. Il faut le remesurer si les antennes bougent l'une par rapport à l'autre. La table L2 par satellite (`rtkL2Corr`), essayée avant, est conservée en mode expérimental mais remplacée par l'offset dès que celui-ci est non nul (`RtkEngine.kt`).

### 2.2 Sauts de cycle non signalés -> détecteur TDCP

- **Problème.** Faux fix en cinématique L1+L2 le 22/10 : 24 époques > 5 cm, erreur max 0,146 m (`data/l2_fit_1022/RESULTATS_tdcp.md` §4). Le 25/10, un saut de 3 m, puis un faux fix à 25 cm [J 2026-10-25].
- **Cause trouvée.** `tools/slip_audit.py` suit la DD de chaque satellite par rapport à une position connue. Le 22/10, il compte **42 sauts non signalés** dans le bit LLI, dont 16 demi-cycles L2. Pendant une session propre, il n'en trouve qu'un seul [J 2026-10-25]. Le 25/10, `tdcp_slip.py` voit G12 sauter de +7,4 puis +22,8 cycles en L1 à 15:25:32. G12 et G13, presque au zénith, sont faibles : le zénith est masqué à cet emplacement [J 2026-10-25].
- **Algorithme (TDCP, phase différenciée dans le temps, rover seul).** Entre deux époques, `z = λL - ρ + c·dts`, et la différence de `z` vaut `-u·dx + dclk`. On ajuste `dx` et `dclk` sur L1 (au moins 5 satellites), puis on teste L2 avec les mêmes `dx` et `dclk`. Si `|résidu| > 0,05 m`, le code pose `LLI |= 1` et RTKLIB remet l'ambiguïté à zéro. Le **mode 1, « consensus »**, cherche le plus grand sous-ensemble cohérent de satellites (énumération des quadruplets). Il corrige un défaut du mode glouton : à 14:26:50, le fort levier de G15 lui faisait marquer de mauvais satellites (`RESULTATS_tdcp.md` §2). Masque d'élévation abaissé de 15° à 5°, car à 15° il ne restait que 4 satellites le 25/10 et le détecteur ne vérifiait rien [J 2026-10-25]. Prototype : `tools/tdcp_slip.py` ; code C : `slip_tdcp.c` (voir section 5).
- **Résultat** (`RESULTATS_tdcp.md` §4). Cinématique nf=2 : 322 fix / **24 faux** -> 288 fix / **3 faux** (seuil 0,05 m) ou 285 / **0 faux** (0,03 m). L'erreur max passe de 14,6 à 4 cm. Statique nf=1 : 617 -> 640 fix, 0 faux. Statique nf=2 : sans effet sur les 3 faux fix de démarrage (voir 2.5). GPS+Galileo dans le même ajustement : résultats mitigés (cinématique nf=2 : 10 faux), donc GPS seul par défaut. Coût : +0,16 s pour 1320 époques.
- **Statut.** **Actif par défaut** (`rtkTdcp = true`, seuil 0,05 m, mode 1 : `RtkEngine.kt`).

### 2.3 Mauvais fichier d'aide à l'acquisition

- **Problème.** Le 22/10, l'application perd les satellites et le C/N0 baisse d'environ 15 dB. Pocket SDR seul, sur le même signal brut, suit G12 et G13 à 47 dB-Hz [J 2026-10-22].
- **Cause trouvée.** `.pocket_navdata.csv` (dernier fix et dérive d'horloge, utilisés pour l'acquisition assistée) contenait un fix faux : position à 351,9 m de la vraie, dérive -1,355e-6. L'aide visait donc environ 1,5 kHz à côté, d'où des accrochages sur des lobes secondaires [J 2026-10-22].
- **Solution.** Le fichier a été mis de côté (`linux_app/elisesdr-desktop/.pocket_navdata.csv.mauvais_fix_<date>_<heure>`) et l'application repart en recherche complète.
- **Résultat.** Réception normale au redémarrage [J 2026-10-22].
- **Statut.** **Ouvert côté code.** Les protections proposées ne sont pas implémentées : ne pas sauvegarder un fix avec moins de 6 satellites ou |dérive| > 0,5 ppm, et abandonner l'aide si plusieurs satellites aidés décrochent.

### 2.4 Retard de groupe des filtres FI -> calibration du DCB récepteur

- **Problème.** Le DCB récepteur P2-P1 estimé par l'analyse ionosphérique change d'une session à l'autre : +2,8 / -0,3 / **+93,0** / +13,0 ns (`data/iono/RESULTATS_iono.md` §4.1). On a d'abord supposé un décalage aléatoire entre canaux au démarrage.
- **Cause trouvée.** `tools/ch_delay.py` mesure le retard CH2 - CH1 avec les deux canaux sur L1, sur les mêmes satellites C/A. Le retard est stable entre reconfigurations et rebranchements (±7 ns), mais il dépend de la **largeur du filtre FI** (FBW) et de la position du signal dans le filtre (`data/chdelay/*.csv`). Retards par rapport au filtre de 4,2 MHz, signal centré : 8,7 MHz **-74 ns**, 16,4 MHz **-100,3 ns**, 23,4 MHz **-116,2 ns** ; signal décalé : de -94,5 à -116,4 ns (`tools/iono_tec.py:501-507`, `FILTER_DELAY_NS`). La table prédit environ +99 ns pour la conf L1B1 (CH1 16,4 MHz, CH2 4,2 MHz), et le ciel donnait +93 ns : accord à 6 ns près [J 2026-10-26].
- **Algorithme.** `DCB_conf = retard(FBW_CH2, décalage L2) - retard(FBW_CH1, décalage L1)`, en prenant la mesure la plus proche dans la table. La correction est appliquée à la pseudodistance dans le cœur (`sdr_pvt.c`, voir section 3). L'application lit FBW dans le fichier de conf (`Signals.confFbw`, section 5).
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
- **Algorithme.** Aucun FIX pendant les `fix_guard_s` secondes qui suivent le démarrage du RTK : la solution est rendue en FLOAT (voir section 5).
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
Voir 1.4 : -0,26 dB de C/N0 en moyenne [J 2026-10-28]. Le bruit de code ne vient donc pas de la quantification 2 bits. **Rejeté.**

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

## 3. Modifications Pocket SDR

Cette section décrit tout ce qu'EliseSDR a changé dans le cœur Pocket SDR de Tomoji Takasu et dans la RTKLIB livrée avec lui (`lib/RTKLIB`). Les extraits de code sont copiés des fichiers : AVANT est le stock, APRÈS est la copie de l'application. Les renvois « §3.x » désignent les sous-sections de la présente section.

Type : **P** = portage (build, Android, USB), **I** = interface application/JNI (hooks, options), **A** = algorithmique. « Garde » indique si le code est compilé seulement avec `ANDROID` ou `ELISESDR_HOOKS` (ou une autre macro), ou toujours.

### 3.1 Tableau récapitulatif

| # | Fichier | Fonction / zone | Type | Garde | Raison (résumé) | Lignes ± |
|---|---|---|---|---|---|---|
| 1 | sdr_usb.c, pocket_sdr.h | `sdr_usb_set_android_fd()`, `sdr_usb_open()` | P | `ANDROID` | Pas d'énumération USB sans root : on ouvre le fd fourni par UsbManager | +37 / +3 |
| 2 | sdr_rcv.c | `write_buff()` + `sdr_rcv_ifm_hook` (weak) | I | `ANDROID\|\|ELISESDR_HOOKS` | Atténuation d'interférences (notch, blanking) sur l'IF, dans `ifm.c` | +11 |
| 3 | sdr_pvt.c | `update_pvt()` + `sdr_pvt_epoch_hook` (weak) | I | `ANDROID\|\|ELISESDR_HOOKS` | Moteur RTK de l'app (`rtk_engine.c`) appelé à chaque époque | +11 |
| 4 | pocket_sdr.h, sdr_pvt.c | `sdr_pvt_t.sol_pnt`, `.ekf`, `new/free` | I | toujours | Garder la solution pntpos (pour le RTK) à part de la sortie de l'EKF | +4 / +3 |
| 5 | sdr_rcv.c | `sdr_rcv_setopt()` | I | toujours | Nouvelles options `smooth`, `ekf`, `slipchk`, `fbw1`, `fbw2` | +9 |
| 6 | sdr_pvt.c | `if_filter_delay()`, `sdr_rf_fbw[]`, `gen_prng()` | A (calibration) | **toujours** | Retard de groupe du filtre IF du MAX2771 : biais de code L1-L2 de 95 ns sans correction | +28 |
| 7 | sdr_ch.c | `FLL()`, `PLL()`, `LOOP_BT_MAX` | A (poursuite) | `ANDROID\|\|ELISESDR_HOOKS` | Stabilité des boucles pour les codes longs (L2CM 20 ms) | +11 / -1 |
| 8 | sdr_pvt.c | `init_epoch()` | A (PVT) | `ANDROID\|\|ELISESDR_HOOKS` | Démarrer l'époque avec GLONASS seul (date tirée de l'horloge système) | +33 / -4 |
| 9 | sdr_pvt.c | `update_sol()`, boucle de dédoublonnage | A (PVT) | `ANDROID\|\|ELISESDR_HOOKS` | Satellite suivi seulement en L2/L5 : sa pseudo-distance passe dans la case L1 | +19 |
| 10 | sdr_pvt.c | `update_sol()`, choix IFLC/BRDC | A (PVT) | **toujours** | Bi-fréquence sans iono (IFLC) si tous les satellites sont bi-fréquence, Klobuchar sinon | +15 / -2 |
| 11 | sdr_pvt.c | `smooth_obs()`, `sdr_smooth` | A (lissage) | toujours (désactivé par défaut) | Lissage de Hatch des pseudo-distances avant pntpos | +8 |
| 12 | sdr_pvt.c | `update_sol()`, `sdr_ekf` | A (lissage) | `ANDROID\|\|ELISESDR_HOOKS` (désactivé par défaut) | EKF statique après pntpos | +18 |
| 13 | rtklib/pntpos.c | `prange()` | A (PVT) | `ELISESDR_TGD_FREQ` | TGD mis à l'échelle de la fréquence réelle de la case L1 (conséquence du #9) | +30 |
| 14 | rtklib/pntpos.c | `rescode()`, `estpos()` | A (PVT) | `ELISESDR_ISB_CONSTRAINT` | Contrainte douce sur le décalage GPS-Galileo : un fix avec 4 satellites au lieu de 5 | +32 |
| 15 | rtklib/rtkpos.c, rtkext.h | `varerr()`, `relpos()`, `resamb_ext()`… | A (RTK) | `ELISESDR_RTK_EXT` (tout à zéro = RTKLIB d'origine) | Pondération C/N0 (N2), contrôles de faux fix (M1), PAR (M2), IGG-III (M3), exclusion demo5 (N1), wide-lane (W1) | +358 / -1 |

Les comptes ± viennent de `diff -u -w` fichier par fichier, découpés par bloc de changement.
Totaux par fichier : `pocket_sdr.h +6/-1`, `sdr_ch.c +11/-1`, `sdr_pvt.c +144/-6`, `sdr_rcv.c +20/-0`, `sdr_usb.c +37/-0`,
`pntpos.c +62/-0`, `rtkpos.c +358/-1`.

Macros définies par `CMakeLists.txt` : `ANDROID` (build Android seulement), `ELISESDR_HOOKS` (toujours,
Android et Linux de bureau), `ELISESDR_ISB_CONSTRAINT`, `ELISESDR_TGD_FREQ` et `ELISESDR_RTK_EXT` (cible `rtk`).
Dans l'app, les blocs gardés par `ANDROID||ELISESDR_HOOKS` sont donc **toujours actifs**.


### 3.2 Portage Android (portage seul, aucun effet sur l'algorithme)

#### 3.2.1 Ouverture USB par descripteur de fichier Android — `sdr_usb.c`, `pocket_sdr.h`

**Raison** (commentaire `sdr_usb.c`, app l. 82-84) : « Android: no USB enumeration without root. The app obtains a file
descriptor from UsbManager.openDevice() and hands it over with sdr_usb_set_android_fd() ». Le JNI l'appelle dans
`pocketsdr_jni.c:184` (ouverture, avec le fd) et `:257` (fermeture, avec -1). Ajouté au premier import (commit `4abe3b2`, 2026-10-04).

AVANT (stock `sdr_usb.c`, début de `sdr_usb_open()`, branche libusb) :

```c
    libusb_device **devs;
    struct libusb_device_descriptor desc;
    sdr_usb_t *usb = (sdr_usb_t *)sdr_malloc(sizeof(sdr_usb_t));
    int i, j, ndev, ret;
    
    if ((ret = libusb_init(&usb->ctx))) {
        fprintf(stderr, "libusb_init error (%d)\n", ret);
        sdr_free(usb);
        return NULL;
    }
    if ((ndev = libusb_get_device_list(usb->ctx, &devs)) <= 0) {
```

APRÈS (app `sdr_usb.c:29-41` et `:81-99`, puis l'étiquette avant l'allocation des transferts) :

```c
#ifdef ANDROID
static int android_usb_fd = -1; // USB device fd from Android UsbManager

void sdr_usb_set_android_fd(int fd)
{
    android_usb_fd = fd;
}
#endif
...
#ifdef ANDROID
    // Android: no USB enumeration without root. The app obtains a file
    // descriptor from UsbManager.openDevice() and hands it over with
    // sdr_usb_set_android_fd(). libusb wraps it as an opened device.
    if (android_usb_fd >= 0) {
        libusb_set_option(NULL, LIBUSB_OPTION_NO_DEVICE_DISCOVERY);
        if ((ret = libusb_init(&usb->ctx))) {
            fprintf(stderr, "libusb_init error (%d)\n", ret);
            sdr_free(usb);
            return NULL;
        }
        if ((ret = libusb_wrap_sys_device(usb->ctx, (intptr_t)android_usb_fd,
                &usb->h))) {
            fprintf(stderr, "libusb_wrap_sys_device error (%d)\n", ret);
            libusb_exit(usb->ctx);
            sdr_free(usb);
            return NULL;
        }
        goto alloc_transfers;
    }
#endif
...
#ifdef ANDROID
alloc_transfers:
#endif
    for (int i = 0; i < SDR_MAX_UBUFF; i++) {
```

Prototype ajouté dans `pocket_sdr.h:423-425` (prototype l. 424) :

```c
#ifdef ANDROID
void sdr_usb_set_android_fd(int fd);
#endif
```

Le reste du portage (libusb compilé depuis les sources, NEON/AVX2, `-O3`, une seule `libpocketsdr_jni.so`) se trouve
uniquement dans `CMakeLists.txt`. Les sources du cœur n'ont reçu aucun autre changement de threading ou de build.


### 3.3 Interface application / JNI (hooks et options)

#### 3.3.1 Hook IF par bloc — `sdr_rcv.c`, `write_buff()`

**Raison** : brancher l'atténuation d'interférences de l'app (`ifm.c`) : « adaptive notch filters … pulse detection …
optional pulse blanking » (`ifm.c:5-10`). Le symbole est `weak`, donc le cœur compile aussi sans `ifm.c`. Commit `c40e603`.

AVANT (stock `sdr_rcv.c:952-957`) :

```c
    // apply LPF in batch (in-place) for channels that have it enabled
    for (int k = 0; k < nch_lpf; k++) {
        if (rcv->rfch[k].lpf) {
            sdr_lpf_apply(rcv->rfch[k].lpf, rcv->buff[k]->data + base, rcv->N);
        }
    }
```

APRÈS (app `sdr_rcv.c:870-875` et dans la boucle LPF) :

```c
#if defined(ANDROID) || defined(ELISESDR_HOOKS)
// per-block hook on the IF samples of each RF channel (notch, pulse blanking),
// defined by the Android app; weak so that the core builds without it
extern void sdr_rcv_ifm_hook(int ch, sdr_cpx8_t *data, int n, double fs)
    __attribute__((weak));
#endif
...
    for (int k = 0; k < nch_lpf; k++) {
        if (rcv->rfch[k].lpf) {
            sdr_lpf_apply(rcv->rfch[k].lpf, rcv->buff[k]->data + base, rcv->N);
        }
#if defined(ANDROID) || defined(ELISESDR_HOOKS)
        // interference mitigation of the Android app (ifm.c), optional
        if (sdr_rcv_ifm_hook) sdr_rcv_ifm_hook(k, rcv->buff[k]->data + base, rcv->N, rcv->fs);
#endif
    }
```

#### 3.3.2 Hook par époque PVT et solution pntpos séparée — `sdr_pvt.c`, `pocket_sdr.h`

**Raison** : le moteur RTK de l'app (`rtk_engine.c:348`, `sdr_pvt_epoch_hook()`) reçoit les observations, les éphémérides et
**la solution pntpos brute**. Commentaire à l'appel : « pntpos solution, never the EKF ». Le hook est apparu dans `c40e603`,
`sol_pnt` et `ekf` sont des modifications non commitées.

AVANT (stock `pocket_sdr.h`, `sdr_pvt_t`) :

```c
    nav_t *nav;                 // navigation data
    sol_t *sol;                 // PVT solution
    ssat_t *ssat;               // satellite status
```

APRÈS (app `pocket_sdr.h:298-302`) :

```c
    nav_t *nav;                 // navigation data
    sol_t *sol;                 // PVT solution (EKF position when the ekf option is on and converged)
    sol_t sol_pnt;              // EliseSDR: pntpos solution of the epoch (RTK hook), same as sol without EKF
    void *ekf;                  // EliseSDR: static EKF state (ekf_pvt_t)
    ssat_t *ssat;               // satellite status
```

AVANT (stock `sdr_pvt.c`, `update_pvt()`) :

```c
        // update PVT solution
        update_sol(pvt);
        
        sdr_rcv_array_calib(pvt->rcv, pvt->obs->data, pvt->obs->n,
            pvt->nav, pvt->sol->rr);
```

APRÈS (app `sdr_pvt.c`, déclaration weak l. 749-754 puis appel dans `update_pvt()`) :

```c
#if defined(ANDROID) || defined(ELISESDR_HOOKS)
// per-epoch hook (observations, navigation data, single-point solution),
// defined by the Android app for RTK; weak so that the core builds without it
extern void sdr_pvt_epoch_hook(const obs_t *obs, const nav_t *nav,
    const sol_t *sol) __attribute__((weak));
#endif
...
        // update PVT solution
        update_sol(pvt);
#if defined(ANDROID) || defined(ELISESDR_HOOKS)
        // RTK engine of the Android app (rtk_engine.c), optional
        if (sdr_pvt_epoch_hook) sdr_pvt_epoch_hook(pvt->obs, pvt->nav, &pvt->sol_pnt);   // pntpos solution, never the EKF
#endif
```

`new_pvt()`/`free_pvt()` allouent et libèrent l'état EKF (`sdr_malloc(sizeof(ekf_pvt_t))`, `sdr_free(pvt->ekf)`).
Dans `update_sol()`, `pvt->sol_pnt = *pvt->sol;` est recopié juste après `corr_sol_time()`, ainsi que dans la branche
d'échec de pntpos (voir §3.6.3).

#### 3.3.3 Nouvelles options — `sdr_rcv.c`, `sdr_rcv_setopt()`

**Raison** : réglage depuis l'UI. `ReceiverEngine.kt:158-160` envoie `smooth`, `ekf` et `slipchk`, et `:213-214` envoie
`fbw1`/`fbw2` (codes FBW lus dans la conf du front-end).

AVANT (stock `sdr_rcv.c:1968-1970`) :

```c
    else if (!strcmp(opt, "bump_jump"  )) sdr_bump_jump = (int)value;
    else if (!strcmp(opt, "max_acq"    )) sdr_max_acq     = value;
    else fprintf(stderr, "sdr_rcv_setopt error opt=%s\n", opt);
```

APRÈS (app `sdr_rcv.c`, fin de `sdr_rcv_setopt()`) :

```c
    extern double sdr_smooth;
    extern int sdr_ekf;
    extern int hatch_slip_check;
    extern int sdr_rf_fbw[2];
...
    else if (!strcmp(opt, "max_acq"    )) sdr_max_acq     = value;
    else if (!strcmp(opt, "smooth"     )) sdr_smooth      = value;   // EliseSDR: Hatch filter (s)
    else if (!strcmp(opt, "ekf"        )) sdr_ekf         = (int)value; // EliseSDR: static EKF (0/1)
    else if (!strcmp(opt, "slipchk"    )) hatch_slip_check = (int)value; // EliseSDR: Hatch slope check (0/1)
    else if (!strcmp(opt, "fbw1"       )) sdr_rf_fbw[0]   = (int)value; // EliseSDR: IF filter of RF CH1 (-1: no delay correction)
    else if (!strcmp(opt, "fbw2"       )) sdr_rf_fbw[1]   = (int)value; // EliseSDR: IF filter of RF CH2
    else fprintf(stderr, "sdr_rcv_setopt error opt=%s\n", opt);
```

Les options `sp_corr`, `b_pll`, `b_fll_w`, `b_fll_n`, `b_dll` etc. qu'utilise l'app (`ReceiverEngine.kt:161-167`) existent
**déjà dans le stock**. Seules les cinq lignes ci-dessus sont nouvelles.


### 3.4 Calibration matériel — retard de groupe du filtre IF du MAX2771

`sdr_pvt.c`, `if_filter_delay()` + `sdr_rf_fbw[]` + correction de `tau` dans `gen_prng()`. Code **non gardé**
(compilé dans toutes les configurations), inactif tant que `sdr_rf_fbw[k] == -1` (valeur par défaut).

**Raison** (commentaire app `sdr_pvt.c:792-797`) : « group delay of the MAX2771 IF filter, so that the code of two RF
channels with different filters (or a signal far from the filter centre) is aligned. Relative to the 4.2 MHz filter
with the signal at the centre; measured on 2026-10-27 (tools/ch_delay.py, conf L1/L1, 3-5 satellites, scatter ~5 ns).
Without it the L1-L2 code bias of a conf reached 95 ns (28 m in the iono-free combination). » `data/drift_1028/RESULTATS_derive_code.md:25`
la décrit comme « une constante par FBW, sans variation temporelle ». Modification non commitée.

AVANT (stock `sdr_pvt.c`, fin de `gen_prng()`) :

```c
    if (tau < -0.02 || tau > 0.167) {
        sdr_log(3, "$LOG,%.3f,%s,%s,%d,PSEUDORANGE OUT OF RANGE (%.6f)",
            ch->time, ch->sat, ch->sig, ch->prn, tau);
        return 0.0;
    }
    // for debug
    trace(3, "%s %-5s %3d %4d %10.3f %10.3f %12.9f %12.9f\n", ch->sat, ch->sig,
        ch->prn, ch->week, tow, ch->tow * 1e-3, ch->coff, tau);
    
    return CLIGHT * (tau + 0.5 * ch->T * ch->fd / ch->fc);
```

APRÈS (app `sdr_pvt.c:797-816` et `gen_prng()`) :

```c
int sdr_rf_fbw[2] = {-1, -1};

static double if_filter_delay(int fbw, double fi)
{
    static const struct { int fbw; double off_mhz, dly_ns; } tbl[] = {
        {2, 0.0, 0.0}, {1, 0.0, -74.0},
        {7, 0.0, -100.3}, {7, 7.14, -95.5}, {7, -7.14, -94.5},
        {3, 0.0, -116.2}, {3, 7.14, -111.8}, {3, 10.26, -99.1}, {3, -10.26, -116.4}
    };
    double best = 1e9, dly = 0.0;

    for (int i = 0; i < (int)(sizeof(tbl) / sizeof(tbl[0])); i++) {
        double d = fabs(tbl[i].off_mhz - fi * 1e-6);
        if (tbl[i].fbw == fbw && d < best) {
            best = d;
            dly = tbl[i].dly_ns;
        }
    }
    return dly * 1e-9; // unknown filter (no entry): 0
}
...
    if (tau < -0.02 || tau > 0.167) {
        ...
        return 0.0;
    }
    if (ch->rf_ch >= 0 && ch->rf_ch < 2 && sdr_rf_fbw[ch->rf_ch] >= 0) {
        tau -= if_filter_delay(sdr_rf_fbw[ch->rf_ch], ch->fi);
    }
```

Remarques : la table ne sert qu'aux deux premiers canaux RF (`rf_ch < 2`). Pour un FBW présent, elle prend l'entrée dont
le décalage IF est le plus proche, sans interpolation. Une valeur FBW absente de la table donne 0.


### 3.5 Poursuite — limitation de la bande des boucles FLL/PLL (`LOOP_BT_MAX`)

`sdr_ch.c`, `FLL()` et `PLL()`, garde `ANDROID||ELISESDR_HOOKS`. Commit `c40e603`.

**Raison** (commentaire app `sdr_ch.c:671-673`) : « a PLL updated every dt is unstable above Bn*dt ~ 0.25: a 20 Hz PLL that
suits the L1 C/A (dt 1 ms) diverges on L2CM (dt 20 ms) and the channel is lost after 2-3 s ». `LOOP_BT_MAX = 0.2`.
La clamp n'agit pas à T = 1 ms : en L1 C/A, la limite vaut 200 Hz (`RESULTATS_derive_code.md:26` : « inactifs a T=1 ms »).
Elle a été ajoutée parce que l'app permet de régler `b_pll` à chaud (`ReceiverEngine.kt:161`, `AlgoLab.kt:77`).

AVANT (stock `sdr_ch.c:650-654` et `661-671`) :

```c
        if (dot != 0.0) {
            double B = ch->lock * ch->T < T_FPULLIN_W ? sdr_b_fll_w : sdr_b_fll_n;
            double err_freq = ch->costas ? atan(cross / dot) : atan2(cross, dot);
            ch->fd -= B / 0.25 * err_freq / DPI;
        }
...
static void PLL(sdr_ch_t *ch, double IP, double QP, double dt, int costas)
{
    if (IP != 0.0 || (!costas && QP != 0.0)) {
        double err_phas = (costas ? atan(QP / IP) : atan2(QP, IP)) / DPI;
        double W = sdr_b_pll / 0.7845;
        ch->trk->phas_acc += W * W * W * err_phas * dt;
```

APRÈS (app `sdr_ch.c:60`, `652-657`, `665-675`) :

```c
#define LOOP_BT_MAX 0.2     // max loop band-width x update interval (EliseSDR)
...
        if (dot != 0.0) {
            double B = ch->lock * ch->T < T_FPULLIN_W ? sdr_b_fll_w : sdr_b_fll_n;
#if defined(ANDROID) || defined(ELISESDR_HOOKS)
            B = MIN(B, LOOP_BT_MAX / ch->T); // long codes (L2CM 20 ms): keep the loop stable
#endif
            double err_freq = ch->costas ? atan(cross / dot) : atan2(cross, dot);
            ch->fd -= B / 0.25 * err_freq / DPI;
        }
...
static void PLL(sdr_ch_t *ch, double IP, double QP, double dt, int costas)
{
    if (IP != 0.0 || (!costas && QP != 0.0)) {
        double err_phas = (costas ? atan(QP / IP) : atan2(QP, IP)) / DPI;
        double B = sdr_b_pll;
#if defined(ANDROID) || defined(ELISESDR_HOOKS)
        // a PLL updated every dt is unstable above Bn*dt ~ 0.25: a 20 Hz PLL that suits the
        // L1 C/A (dt 1 ms) diverges on L2CM (dt 20 ms) and the channel is lost after 2-3 s
        B = MIN(B, LOOP_BT_MAX / dt);
#endif
        double W = B / 0.7845;
        ch->trk->phas_acc += W * W * W * err_phas * dt;
```

La DLL est identique au stock. Le cœur ne contient pas de « loop tuner » : le réglage en ligne de `b_pll` est fait côté
Kotlin (`ReceiverEngine.kt:172-275`) à travers l'option `b_pll`, qui existe déjà dans le stock.


### 3.6 PVT

#### 3.6.1 Initialisation de l'époque avec GLONASS seul — `sdr_pvt.c`, `init_epoch()`

Garde `ANDROID||ELISESDR_HOOKS`. Commit `c40e603`.

**Raison** (commentaire app `sdr_pvt.c:763-768`) : « GLONASS alone gives only the time of day (no week), so the epoch never
started without a GPS/Galileo/BeiDou satellite. Take the date from the system clock (NTP, error << 12 h) and the time
from GLONASS. »

AVANT (stock `sdr_pvt.c:743-751`) :

```c
static void init_epoch(sdr_pvt_t *pvt, int64_t ix, sdr_ch_t *ch)
{
    if (!ch->week) return;
    double tow = floor(ch->tow * 1e-3 / sdr_epoch) * sdr_epoch + sdr_epoch;
    pvt->time = gpst2time(ch->week, tow);
    pvt->ix = ix + ROUND((tow - ch->tow * 1e-3 - 0.07) / SDR_CYC);
    pvt->ix = (pvt->ix / 20) * 20; // round by 20 ms
}
```

APRÈS (app `sdr_pvt.c:756-789`) :

```c
static void init_epoch(sdr_pvt_t *pvt, int64_t ix, sdr_ch_t *ch)
{
    int week = ch->week;
    double tow_ch = ch->tow * 1e-3; // signal time of the channel (s, GPST time of week)
    
    if (!week) {
#if defined(ANDROID) || defined(ELISESDR_HOOKS)
        // EliseSDR: GLONASS alone gives only the time of day (no week), ...
        if (ch->sat[0] != 'R' || ch->tow_v <= 0 || ch->tow < 0 || ch->nav->fsync <= 0) {
            return;
        }
        gtime_t now_gpst = utc2gpst(timeget()); // system clock (UTC) -> GPST
        double tow_now = time2gpst(now_gpst, &week);
        double tod = fmod(tow_ch - 10800.0 + 86400.0, 86400.0);
        tow_ch = floor(tow_now / 86400.0) * 86400.0 + tod;
        if (tow_ch - tow_now >  43200.0) tow_ch -= 86400.0; // around midnight
        if (tow_ch - tow_now < -43200.0) tow_ch += 86400.0;
        if (tow_ch < 0.0) {week--; tow_ch += 604800.0;}
        if (tow_ch >= 604800.0) {week++; tow_ch -= 604800.0;}
        sdr_log(3, "$LOG,%.3f,%s,%s,%d,EPOCH FROM GLONASS (week %d, tow %.3f)",
            ch->time, ch->sat, ch->sig, ch->prn, week, tow_ch);
#else
        return;
#endif
    }
    double tow = floor(tow_ch / sdr_epoch) * sdr_epoch + sdr_epoch;
    pvt->time = gpst2time(week, tow);
    pvt->ix = ix + ROUND((tow - tow_ch - 0.07) / SDR_CYC);
    pvt->ix = (pvt->ix / 20) * 20; // round by 20 ms
}
```

#### 3.6.2 Satellites suivis seulement en L2/L5 — `sdr_pvt.c`, `update_sol()`

Garde `ANDROID||ELISESDR_HOOKS`. Commit `c40e603`.

**Raison** (commentaire app) : « a satellite tracked only on L2/L5 (e.g. GLONASS G2 or GPS L2C on a low-band RF channel) has
no L1 pseudorange; use its first available frequency in the L1 slot, with its signal code so that RTKLIB takes the right
carrier frequency … Without this, the low band alone gave no position. » Sans le correctif TGD de RTKLIB (#13, §3.7.1),
ce changement introduirait un biais de groupe.

AVANT (stock `sdr_pvt.c:1097-1103`) :

```c
    // delete duplicated L1 obs data
    for (int i = 0; i < pvt->obs->n && nobs < MAXSAT; i++) {
        int sat = pvt->obs->data[i].sat;
        if (pvt->obs->data[i].P[0] == 0.0 || mask[sat-1]) continue;
        obs[nobs++] = pvt->obs->data[i];
        mask[sat-1] = 1;
    }
```

APRÈS (app `sdr_pvt.c:1174-1200`) :

```c
    for (int i = 0; i < pvt->obs->n && nobs < MAXSAT; i++) {
        int sat = pvt->obs->data[i].sat;
#if defined(ANDROID) || defined(ELISESDR_HOOKS)
        const obsd_t *d = pvt->obs->data + i;
        int f = 0;
        while (f < NFREQ && d->P[f] == 0.0) f++;
        if (f >= NFREQ || mask[sat-1]) continue;
        obs[nobs] = *d;
        if (f > 0) {
            obs[nobs].P[0] = d->P[f];   obs[nobs].L[0] = d->L[f];
            obs[nobs].D[0] = d->D[f];   obs[nobs].SNR[0] = d->SNR[f];
            obs[nobs].LLI[0] = d->LLI[f]; obs[nobs].code[0] = d->code[f];
            obs[nobs].P[f] = 0.0; obs[nobs].L[f] = 0.0; obs[nobs].D[f] = 0.0f;
        }
        nobs++;
#else
        if (pvt->obs->data[i].P[0] == 0.0 || mask[sat-1]) continue;
        obs[nobs++] = pvt->obs->data[i];
#endif
        mask[sat-1] = 1;
    }
```

#### 3.6.3 Positionnement ponctuel bi-fréquence sans iono (IFLC), sinon Klobuchar — `sdr_pvt.c`, `update_sol()`

Code **non gardé**. Modification non commitée.

**Raison** (commentaire app `sdr_pvt.c:1202-1203`) : « dual-frequency iono-free (L1/L2) only if every sat is dual-frequency
(RTKLIB IFLC drops single-frequency sats), else broadcast Klobuchar with all sats ». Le stock fait toujours un pntpos
L1 seul avec `opt.ionoopt = IONOOPT_BRDC` (stock `sdr_pvt.c:1086`). Depuis cette modification, l'app copie aussi `P[1]`
dans le tableau passé à pntpos : c'était déjà le cas dans le stock (`obs[nobs++] = pvt->obs->data[i]`), mais IFLC ne
s'en servait pas.

AVANT (stock `sdr_pvt.c:1104-1108`) :

```c
    // point positioning with L1 pseudorange
    if (pntpos(obs, nobs, pvt->nav, &opt, pvt->sol, NULL, pvt->ssat, msg)) {
        
        // correct solution time
        corr_sol_time(pvt->sol);
```

APRÈS (app `sdr_pvt.c:1200-1225`) :

```c
    if (sdr_smooth > 0.0) smooth_obs(obs, nobs, pvt->nav);

    // point positioning: dual-frequency iono-free (L1/L2) only if every sat is dual-frequency
    // (RTKLIB IFLC drops single-frequency sats), else broadcast Klobuchar with all sats
    int n_dual = 0;
    for (int i = 0; i < nobs; i++) {
        if (obs[i].P[0] > 0.0 && obs[i].P[1] > 0.0) n_dual++;
    }
    int fix_ok = 0;
    if (n_dual >= 4 && n_dual == nobs) {
        opt.ionoopt = IONOOPT_IFLC;
        fix_ok = pntpos(obs, nobs, pvt->nav, &opt, pvt->sol, NULL, pvt->ssat, msg);
    }
    if (!fix_ok) {
        opt.ionoopt = IONOOPT_BRDC;
        fix_ok = pntpos(obs, nobs, pvt->nav, &opt, pvt->sol, NULL, pvt->ssat, msg);
    }
    if (fix_ok) {
        
        // correct solution time
        corr_sol_time(pvt->sol);
        
        // single-point solution as given by pntpos(), kept for the RTK hook
        pvt->sol_pnt = *pvt->sol;
```

En cas d'échec (branche `else`), une seule ligne est ajoutée : `pvt->sol_pnt = *pvt->sol;` après `pvt->sol->ns = 0;`.

#### 3.6.4 Lissage de Hatch — `sdr_pvt.c`, `smooth_obs()` (+ `hatch_smooth.c`, fichier de l'app)

Code non gardé, mais **désactivé par défaut** (`double sdr_smooth = 0.0;`). Le test de pente, lui, est réglé par
`int hatch_slip_check = 0;` (`hatch_smooth.c`) : « off by default until field-tested (reviewer 2026-10-21: false alarms
possible on weak signals) ». Modification non commitée.

**Raison** (en-tête de `hatch_smooth.c`) : « Applied only to the copy of the observations given to pntpos(): the raw
observations (log, RTCM, RTK) are not changed. … Test on the capture of 2026-10-12: 2D spread 25.9 m -> 5.9 m (own
solver, 100 s) ». Le bruit de code y est désigné comme le point faible (`data/ppp/RESULTATS_ppp.md:86`).

AVANT (stock) : aucune fonction de lissage. `pntpos()` est appelé directement sur `obs` (extrait du §3.6.3).

APRÈS (app `sdr_pvt.c`) :

```c
#include "hatch_smooth.h"   // EliseSDR, in app/src/main/cpp
#include "ekf_pvt.h"
...
double sdr_smooth    = 0.0;       // EliseSDR: code smoothing by carrier (Hatch filter), length (s), 0 = off
int    sdr_ekf       = 0;         // EliseSDR: static EKF after pntpos (ekf_pvt.c), 0 = off (default)
...
// carrier smoothing of the L1 pseudoranges used for the point position (EliseSDR) ----
// Hatch filter with a code-minus-carrier slope check, see hatch_smooth.c. Applied only to the copy
// of the observations given to pntpos(): the raw observations (log, RTCM, RTK) are not changed.
static void smooth_obs(obsd_t *obs, int n, const nav_t *nav)
{
    hatch_smooth_obs(obs, n, nav, sdr_smooth, sdr_epoch);
}
...
    if (sdr_smooth > 0.0) smooth_obs(obs, nobs, pvt->nav);
```

#### 3.6.5 EKF statique après pntpos — `sdr_pvt.c`, `update_sol()` (+ `ekf_pvt.c`, fichier de l'app)

Garde `ANDROID||ELISESDR_HOOKS`, **désactivé par défaut** (`sdr_ekf = 0`). Modification non commitée.

**Raison** (commentaire app) : « optional static EKF smoothing of the position (off by default). The pntpos solution is used
when the filter has not converged or rejects the epoch. » L'EKF est réinitialisé quand le Hatch détecte un saut de cycle :
« the state took the drift of an undetected slip ».

AVANT (stock) : après `corr_sol_time()`, le stock enregistre directement le dernier fix (`pvt->last_time = …`).

APRÈS (app `sdr_pvt.c`, entre `sol_pnt` et la sauvegarde du dernier fix) :

```c
#if defined(ANDROID) || defined(ELISESDR_HOOKS)
        // EliseSDR: optional static EKF smoothing of the position (off by default). The pntpos
        // solution is used when the filter has not converged or rejects the epoch.
        if (sdr_ekf && pvt->ekf) {
            static int last_slip = 0;
            ekf_pvt_t *ekf = (ekf_pvt_t *)pvt->ekf;
            double rr[3];
            if (hatch_slip_count() != last_slip) {   // the state took the drift of an undetected slip
                last_slip = hatch_slip_count();
                ekf_pvt_reset(ekf);
            }
            if (ekf_pvt_step(ekf, obs, nobs, pvt->nav, pvt->sol, pvt->ssat,
                (sdr_smooth > 0.0) ? hatch_slip_flags() : NULL, rr)) {
                pvt->sol->rr[0] = rr[0]; pvt->sol->rr[1] = rr[1]; pvt->sol->rr[2] = rr[2];
            }
        }
#endif
```

Effet de bord : avec l'EKF actif, `pvt->last_rr` (utilisé pour l'acquisition rapide) et les sorties NMEA/log contiennent
la position EKF. Le hook RTK reçoit toujours `sol_pnt`.


### 3.7 RTKLIB livrée avec Pocket SDR (`lib/RTKLIB`)

Ces trois sous-sections donnent la vue côté Pocket SDR. L'analyse complète (statut, raisons, mesures) est en 4.3 (R1 et R2 pour 3.7.1 et 3.7.2 ; R5, R6 et R3 pour 3.7.3). Les blocs de code sont repris ici tels que dans le document 01.

#### 3.7.1 TGD rapporté à la fréquence réelle — `pntpos.c`, `prange()` (`ELISESDR_TGD_FREQ`)

**Raison** (commentaire) : « the L1 slot may hold an L2/L5/G2/E5 pseudorange (Pocket SDR update_sol() uses the first available
frequency). … L2C needs gamma*TGD, not TGD (0.65*TGD, up to ~2 m, of error otherwise). BeiDou B2I/B2a have their own TGD. »
Commit `c40e603`.

AVANT (stock `pntpos.c:139-145`) :

```c
    else { /* single-freq (L1/E1/B1) */
        *var=SQR(ERR_CBIAS);
        
        if (sys==SYS_GPS||sys==SYS_QZS) { /* L1 */
            b1=gettgd(sat,nav,0); /* TGD (m) */
            return P1-b1;
        }
```

APRÈS (app `pntpos.c`) :

```c
    else { /* single-freq (L1/E1/B1) */
        *var=SQR(ERR_CBIAS);
        
#ifdef ELISESDR_TGD_FREQ
        if (sys==SYS_GPS||sys==SYS_QZS||sys==SYS_GLO||sys==SYS_GAL||sys==SYS_CMP) {
            double f=sat2freq(sat,obs->code[0],nav),fr;
            if (sys==SYS_CMP) {
                if (obs->code[0]==CODE_L7I) return P1-gettgd(sat,nav,1); /* TGD_B2I */
                if (obs->code[0]==CODE_L5D||obs->code[0]==CODE_L5P||obs->code[0]==CODE_L5X) {
                    return P1-gettgd(sat,nav,3);                           /* TGD_B2ap */
                }
                if (obs->code[0]==CODE_L6I) return P1;                     /* B3I: reference */
            }
            else {
                fr=sys==SYS_GLO?sat2freq(sat,CODE_L1C,nav):FREQ1;
                if (f>0.0&&fr>0.0&&fabs(f-fr)>1e3) {
                    double s=SQR(fr/f);
                    if (sys==SYS_GLO) {
                        gamma=SQR(FREQ1_GLO/FREQ2_GLO);
                        return P1-s*gettgd(sat,nav,0)/(gamma-1.0);
                    }
                    if (sys==SYS_GAL) { /* E5a: BGD_E1E5a, E5b: BGD_E1E5b */
                        return P1-s*gettgd(sat,nav,fabs(f-FREQ5)<1e3?0:1);
                    }
                    return P1-s*gettgd(sat,nav,0); /* GPS/QZS L2/L5: (f1/f)^2*TGD */
                }
            }
        }
#endif
        if (sys==SYS_GPS||sys==SYS_QZS) { /* L1 */
```

#### 3.7.2 Contrainte douce sur le décalage d'horloge GPS-Galileo — `pntpos.c`, `rescode()` / `estpos()` (`ELISESDR_ISB_CONSTRAINT`)

**Raison** (commentaire) : « soft constraint on the GPS-Galileo receiver clock offset, so that 4 satellites of both systems
give a position instead of 5 (losing one of 5 satellites no longer drops the fix). … held at the last value estimated with
>= 6 satellites, or near 0 … before any. Added only when the satellites are too few to estimate the offset ». Commit `c40e603`.

AVANT (stock `pntpos.c:335-342`) :

```c
    /* constraint to avoid rank-deficient */
    for (i=0;i<NX-3;i++) {
        if (mask[i]) continue;
        v[nv]=0.0;
        for (j=0;j<NX;j++) H[j+nv*NX]=j==i+3?1.0:0.0;
        var[nv++]=0.01;
    }
    return nv;
```

APRÈS (app `pntpos.c`, `rescode()` ; `estpos()` mémorise `isb_gal_hold=x[5]` après `valsol()`) :

```c
#ifdef ELISESDR_ISB_CONSTRAINT
    int nsat=nv,nsys=0;
    for (i=0;i<NX-3;i++) nsys+=mask[i];
#endif
    /* constraint to avoid rank-deficient */
    for (i=0;i<NX-3;i++) {
        if (mask[i]) continue;
        v[nv]=0.0;
        for (j=0;j<NX;j++) H[j+nv*NX]=j==i+3?1.0:0.0;
        var[nv++]=0.01;
    }
#ifdef ELISESDR_ISB_CONSTRAINT
    isb_gal_obs=mask[0]&&mask[2]&&nsat>=4+nsys;
    if (mask[0]&&mask[2]&&nsat<3+nsys) {
        v[nv]=(isb_gal_valid?isb_gal_hold:0.0)-x[5];
        for (j=0;j<NX;j++) H[j+nv*NX]=j==5?1.0:0.0;
        var[nv++]=SQR(isb_gal_valid?ISB_GAL_STD_HOLD:ISB_GAL_STD);
    }
#endif
    return nv;
...
            if ((stat=valsol(azel,vsat,n,opt,v,nv,NX,msg))) {
#ifdef ELISESDR_ISB_CONSTRAINT
                if (isb_gal_obs) {isb_gal_hold=x[5]; isb_gal_valid=1;}
#endif
```

Constantes : `ISB_GAL_STD 10.0` m (a priori), `ISB_GAL_STD_HOLD 3.0` m (valeur mémorisée).

#### 3.7.3 Extensions RTK optionnelles — `rtkpos.c` + `rtkext.h` (`ELISESDR_RTK_EXT`)

Ce bloc est de loin le plus gros (+358 lignes), en grande partie non commité. Le principe est donné en tête de `rtkext.h` :
« All members zero = RTKLIB 2.4.3 behaviour ». L'app n'active que deux de ces options :
- **N2**, pondération C/N0 du code rover (`rtk_engine.c:189-201`, `nativeRtkCn0Weight`). Raison : « L1 false fixes -29 %
  (kinematic) / -40 % (static) » sur le rejeu du 2026-10-27. Voir aussi `data/rtk_live_1027/RESULTATS_N2_live.md`, qui juge
  le résultat « non concluant » sur la session live de 10 min.
- **M1 `minnb`**, pas de FIX avec moins de n ambiguïtés DD (`rtk_engine.c:203-211`). Raison : « the app held a 0.45 m false
  fix with 6 satellites and ratio 3.6-9.8; n = 8 removes it ».

M1 (chi² position, cohérence, `tstart`), M2 (AR partielle), M3 (IGG-III), N1 (exclusion demo5) et W1 (wide-lane d'abord,
Melbourne-Wübbena) sont compilés mais l'app ne les règle pas : ils restent à zéro, donc inactifs.
S'y ajoute un vidage des résidus DD contrôlé par la variable d'environnement `RTK_RESDUMP`.

AVANT (stock `rtkpos.c`, fin de `varerr()` et appel de l'AR dans `relpos()`) :

```c
    return 2.0*(opt->ionoopt==IONOOPT_IFLC?3.0:1.0)*(a*a+b*b/sinel/sinel+c*c)+d*d;
...
    /* resolve integer ambiguity by LAMBDA */
    if (stat!=SOLQ_NONE&&resamb_LAMBDA(rtk,bias,xa)>1) {
```

APRÈS (app `rtkpos.c`) :

```c
    double ex=0.0;
#ifdef ELISESDR_RTK_EXT
    { /* N2: C/N0-dependent variance (rover only; the base is a geodetic receiver) */
        int fi=f%nf; double kk=g_rtkext.n2_k[(f<nf?0:2)+(fi<2?fi:1)],sn=ext_snr[sat-1][fi<NFREQ?fi:0];
        double s0=g_rtkext.n2_snr0>0.0?g_rtkext.n2_snr0:45.0; /* unset reference -> 45 dB-Hz */
        if (sn<=0.0) sn=s0-15.0; /* missing C/N0: weight as a weak signal, never as a strong one */
        if (kk>0.0) ex=kk*pow(10.0,-(sn-s0)/10.0);
    }
#endif
    return 2.0*(opt->ionoopt==IONOOPT_IFLC?3.0:1.0)*(a*a+b*b/sinel/sinel+c*c)+d*d+ex;
...
    /* resolve integer ambiguity by LAMBDA */
#ifdef ELISESDR_RTK_EXT
    if (stat!=SOLQ_NONE&&resamb_ext(rtk,bias,xa)>1) {
#else
    if (stat!=SOLQ_NONE&&resamb_LAMBDA(rtk,bias,xa)>1) {
#endif
```

Autres blocs ajoutés dans `rtkpos.c` (tous sous `#ifdef ELISESDR_RTK_EXT`) :
- l'état statique `ext_snr`, `ext_mw`, `ext_mwep/ext_mwok` et `g_wl_stat` ;
- `wl_accum()` et `wl_constrain()` (W1) ;
- `resamb_ext()`, environ 200 lignes, qui enveloppe LAMBDA avec M1/M2/N1/W1 ;
- dans `relpos()`, le relevé du C/N0 rover et de la combinaison MW par satellite, ainsi que la re-pondération IGG-III (M3)
  suivie d'un second `filter()` ;
- dans `rtkinit()`, la remise à zéro de `ext_st`/`ext_mw`.

La ligne `return` de `varerr()` est modifiée même sans la macro (`+ex`, avec `ex=0.0`), ce qui donne le même résultat
numérique que le stock.


### 3.8 Fichiers ajoutés par l'application (hors cœur Pocket SDR)

Tous se trouvent dans `android_app/elisesdr-android/app/src/main/cpp/`. Aucun n'existe dans le stock.

| Fichier | Lignes | Rôle | Lien avec le cœur |
|---|---|---|---|
| `hatch_smooth.c/.h` | 116 + 36 | Filtre de Hatch avec test de pente code-moins-phase | compilé **dans** la lib `pocketsdr` (CMake), appelé par `smooth_obs()` |
| `ekf_pvt.c/.h` | 282 + 79 | EKF statique après pntpos (pseudo-distances + Doppler) | compilé dans `pocketsdr`, appelé par `update_sol()` |
| `ifm.c` | 183 | Notch adaptatif et blanking d'impulsions | définit `sdr_rcv_ifm_hook()` |
| `rtk_engine.c` | 552 | Moteur RTK (base RTCM, `rtkpos`), réglages `g_rtkext` | définit `sdr_pvt_epoch_hook()` |
| `slip_tdcp.c/.h` | 209 + 38 | Détection de sauts de cycle par TDCP pour le RTK | utilisé par `rtk_engine.c` |
| `pocketsdr_jni.c` | 527 | Pont JNI (options, fd USB, état) | appelle `sdr_rcv_setopt()`, `sdr_usb_set_android_fd()` |
| `third_party/rtklib/src/rtkext.h` | 48 | Structure `rtkext_t` des extensions RTK | inclus par `rtkpos.c` |
| `third_party/pocketsdr/UPSTREAM_COMMIT` | 1 | Hash du commit d'origine | — |

### 3.9 Points vérifiés sans modification

Le diff ne montre **aucun** changement dans :
- les tables de signaux et de codes (`sdr_code.c`, `sdr_code_gal.c`), donc rien sur B2BI, E5BQ, etc. ;
- le décodage de navigation (`sdr_nav.c`), le FEC/LDPC, `sdr_func.c` (corrélateurs, NEON) ;
- la gestion des canaux RF (`sdr_conf.c`, `sdr_dev.c`, `sdr_sdev.c`). `rf_ch` est seulement lu dans `gen_prng()` ;
- la DLL et l'espacement de corrélateur (`sp_corr`, option déjà présente dans le stock) ;
- le multi-antenne (`sdr_array.c`) et le serveur web (`sdr_web.c`).

Aucun fichier du cœur n'a été supprimé. Le portage ne touche ni au threading ni aux mutex du cœur.

### 3.10 Chronologie (git du dépôt EliseSDR)

`git log -- .../cpp/third_party/pocketsdr/src .../rtklib/src` et `git diff --stat HEAD` :

| Étape | Contenu |
|---|---|
| `4abe3b2` (2026-10-04), import | cœur 0.20 + USB Android (`sdr_usb.c`, `pocket_sdr.h`) |
| `c40e603` (2026-10-14) | `LOOP_BT_MAX`, époque GLONASS, case L1 multi-fréquence, hooks RTK/IFM, `pntpos.c` ISB + TGD |
| non commité (au 2026-10-28) | filtre IF (`fbw1/fbw2`), choix IFLC, Hatch, EKF, `sol_pnt`, extensions `rtkpos.c`/`rtkext.h` (`git diff --stat HEAD` : 4 fichiers, +445/-41) |

### 3.11 Remarques et risques

1. **Le cœur modifié ne compile plus seul.** `sdr_pvt.c` inclut `hatch_smooth.h` et `ekf_pvt.h` sans garde, et
   `sdr_rcv_setopt()` référence `hatch_slip_check`, défini dans `hatch_smooth.c`. Un build `pocket_trk` d'origine
   (Makefile du stock) échouerait sans ces deux fichiers.
2. **Changements algorithmiques toujours actifs**, même sans `ANDROID`/`ELISESDR_HOOKS` :
   - le choix IFLC/BRDC (§3.6.3) ;
   - la correction FBW (§3.4), inactive tant que `fbw1/fbw2 = -1`.
   Le lissage de Hatch est lui aussi non gardé, mais désactivé par défaut.
3. Depuis le §3.6.3, avec tous les satellites bi-fréquence, la solution publiée (NMEA, `last_rr`) est une solution IFLC.
   Sa précision dépend donc directement de la calibration du §3.4 : le commentaire cite 28 m de biais IFLC sans correction.
4. Avec l'EKF actif, `pvt->sol` devient la position EKF alors que le RTK reçoit `sol_pnt`. Les deux sorties peuvent
   donc différer.

---

## 4. Modifications RTKLIB et moteur RTK

Cette section recense tout ce qui, dans l'application, diffère de RTKLIB de T. Takasu, ainsi que le code RTK écrit pour le projet (`rtk_engine.c`, `slip_tdcp.c/.h`, `rtkext.h`, harnais de rejeu). Chaque affirmation renvoie à un fichier et à une ligne, ou à la sortie d'un `diff` exécuté le 28/10/2026. Les chemins `APP`, `CPP` et `TEST` sont définis en 1.1.

### 4.1 En bref et tableau de synthèse

1. **Base : RTKLIB 2.4.3 b34 de T. Takasu (branche `rtklib_2.4.3`), dans sa variante « RTKLIB branch for Pocket SDR ».** Ce n'est pas rtklibexplorer/demo5. Aucun code demo5 n'est présent (preuves en 4.2).
2. L'écart total avec le RTKLIB d'origine b34 porte sur 15 fichiers (+1164/-154 lignes, sans les blancs). **La plus grande partie vient de Takasu lui-même** (branche Pocket SDR) : `rcvraw.c`, `rcv/ublox.c`, `rcv/septentrio.c`, `convrnx.c`, `ephemeris.c`, `rtcm3.c`, `rtkcmn.c`, `rtklib.h`, `stream.c`, `ppp.c`, `preceph.c`, `rinex.c`, plus 3 lignes de `pntpos.c`.
3. **EliseSDR n'a modifié que deux fichiers RTKLIB, `pntpos.c` et `rtkpos.c`, et en a ajouté un (`rtkext.h`)**, soit +420/-1 lignes par rapport au RTKLIB de Pocket SDR. Toutes les modifications sont sous `#ifdef ELISESDR_*`.
4. Le mapping BeiDou B2b `"7D"` de `rtcm3.c` **ne vient pas d'EliseSDR** : il est identique dans Pocket SDR (voir 4.4).
5. Ce que l'app active par défaut : contrainte ISB GPS-Galileo et TGD par fréquence (SPP, toujours compilées), `minnb=8` (garde « nombre minimal d'ambiguïtés »), détecteur TDCP, garde de démarrage de 60 s. La pondération C/N0 (N2) est compilée, mais son interrupteur est désactivé par défaut. M1a/M1b/M2/M3/N1/W1 ne servent que dans le harnais et ont été rejetés comme réglages par défaut.

#### Tableau de synthèse

| # | Fichier | Fonction | Changement | Statut dans l'app | Raison (source) |
|---|---|---|---|---|---|
| R1 | `pntpos.c` | `rescode()`, `estpos()` + statiques | Contrainte souple sur le biais d'horloge GPS-Galileo (`ELISESDR_ISB_CONSTRAINT`) | **ON** (CMake l.64) | 4 satellites GPS+GAL suffisent au lieu de 5 (commentaire `pntpos.c:384-392`) |
| R2 | `pntpos.c` | `prange()` | TGD/BGD mis à l'échelle (f_ref/f)² quand le slot L1 contient L2/L5/E5/G2 (`ELISESDR_TGD_FREQ`) | **ON** (CMake l.66) | erreur de 0,65·TGD (jusqu'à ~2 m) sur L2C sinon (`pntpos.c:150-153`) |
| R3 | `rtkext.h` (nouveau) | - | Structure `rtkext_t g_rtkext` des extensions RTK (tout à 0 = RTKLIB d'origine) | compilé (CMake l.68) | support de M1/M2/M3/N1/N2/W1 |
| R4 | `rtkpos.c` | en-tête | `#include "rtkext.h"`, tableaux `ext_snr`, `ext_mw`, `g_wl_stat` | compilé | état des extensions |
| R5 | `rtkpos.c` | `varerr()` | N2 : variance `k·10^(-(C/N0-snr0)/10)` ajoutée, snr0 = 45 par défaut, C/N0 manquant -> snr0-15 | **opt-in** (interrupteur app, OFF par défaut ; k = 4,8 / 2,5 m²) | RESULTATS_N1_N2.md §6, RESULTATS_N2_live.md |
| R6 | `rtkpos.c` | `resamb_ext()` (nouvelle, remplace l'appel à `resamb_LAMBDA()`) | M1 : chi2pos / nconsist / tstart / **minnb** | `minnb` **ON = 8** ; chi2pos, nconsist, tstart : harnais seulement | RESULTATS_methodes_articles.md §4-5 ; RESULTATS_N2_live.md (faux fix à 0,45 m avec 6 sat) |
| R7 | `rtkpos.c` | `resamb_ext()` | M2 : AR partielle (`par`, `parratio`, `parmin`) | **rejeté** (harnais) | augmente les faux fix (24 -> 142), RESULTATS_methodes_articles.md §4.4 |
| R8 | `rtkpos.c` | `resamb_ext()` | N1 : exclusion d'un satellite à tour de rôle, inspirée de demo5 | **rejeté** (harnais) | faux fix ×2,4, RESULTATS_N1_N2.md §6 |
| R9 | `rtkpos.c` | `wl_accum()`, `wl_constrain()`, `resamb_ext()`, `relpos()` | W1 : AR « wide-lane d'abord » (moyenne Melbourne-Wübbena) | **rejeté** (harnais, `wl_mode=0`) | biais L2C/L2W par satellite, RESULTATS_widelane.md |
| R10 | `rtkpos.c` | `relpos()` | M3 : repondération IGG-III des résidus post-ajustement | **rejeté comme défaut** (harnais) | gain en statique, perte en cinématique, RESULTATS_methodes_articles.md §4.5 |
| R11 | `rtkpos.c` | `relpos()` | export des résidus DD (`RTK_RESDUMP`) | debug (variable d'environnement) | mesure des queues (kurtosis), RESULTATS_methodes_articles.md §1 M3 |
| R12 | `rtkpos.c` | `relpos()` | copie du C/N0 de l'époque (`ext_snr`) + MW SD de l'époque | compilé | `ssat[].snr` n'est rempli qu'après le filtre (RESULTATS_N1_N2.md §1) |
| R13 | `rtkpos.c` | `rtkinit()` | remise à zéro de l'état des extensions | compilé | redémarrage propre du filtre |
| - | `rtklib_wrap.c` | - | **aucun** (identique à `PocketSDR/lib/build/rtklib_wrap.c`) | - | - |
| - | `rtcm3.c` | `msm_sig_cmp[]` | « 7D » (B2b) : **modification Pocket SDR, pas EliseSDR** | - | 4.4 |

| # | Fichier propre | Rôle | Statut |
|---|---|---|---|
| P1 | `CPP/rtk_engine.c` (552 l.) | moteur RTK JNI : base RTCM3, remappage des slots rover, table `l2corr`, décalage d'antenne L2, garde de fix, TDCP, N2, minnb | utilisé par l'app |
| P2 | `CPP/slip_tdcp.c/.h` (209 + 38 l.) | détecteur de sauts de cycle par TDCP, mode consensus, ELMIN 5° | **ON** par défaut dans l'app (`rtkTdcp = true`) |
| P3 | `TEST/rtk_replay.c` + `build.sh` | harnais de rejeu RINEX, options `X_*`, correctif argv[11] | hors app |

### 4.2 Quelle RTKLIB ? Verdict demo5

Recherche des symboles propres à demo5 dans `APP` (hors commentaires) :

```
manage_amb_LAMBDA app=0   excsat app=0   prev_ratio2 app=0   arfilter app=0
rcvstds app=0             mindropsats app=0 (code)            minfixsats/minholdsats/varholdamb/gainholdamb : 0
```

`mindropsats` et « demo5 » n'apparaissent que dans des **commentaires** (`rtkext.h:20,26`, `rtkpos.c:1672`), qui décrivent N1 comme une réimplémentation « demo5-style ». `detslp_dop` est présent, mais il existe déjà dans le stock b34 (`stock rtkpos.c:671`). RESULTATS_N1_N2.md §1 le confirme : le code demo5 a été « lu en ligne » et N1 en reprend l'idée avec plusieurs écarts. Aucun fichier n'a été copié.

### 4.3 Changements EliseSDR dans RTKLIB (AVANT stock / APRÈS application)

Flags de compilation, `CPP/CMakeLists.txt:62-68` :

```cmake
target_compile_definitions(rtk PUBLIC SVR_REUSEADDR TRACE)
# single-point positioning: GPS-Galileo offset held near 0 so that 4 satellites suffice (pntpos.c)
target_compile_definitions(rtk PRIVATE ELISESDR_ISB_CONSTRAINT)
# single-point positioning: group delay scaled to the frequency of the pseudorange (L2/L5/G2/E5 in the L1 slot)
target_compile_definitions(rtk PRIVATE ELISESDR_TGD_FREQ)
# opt-in RTK extensions (rtkext.h, g_rtkext all zero = stock RTKLIB); the app only sets N2 (C/N0 weighting)
target_compile_definitions(rtk PRIVATE ELISESDR_RTK_EXT)
```

#### R1 - `pntpos.c` : contrainte ISB GPS-Galileo (`ELISESDR_ISB_CONSTRAINT`)

- **Fonctions** : variables statiques (`pntpos.c:42-48`), `rescode()` (`pntpos.c:372-400`), `estpos()` (`pntpos.c:490-492`).
- **But** : en SPP, RTKLIB estime un biais d'horloge par système (x[5] = GAL-GPS). Avec GPS et Galileo, il faut donc 5 satellites. EliseSDR ajoute une pseudo-observation sur x[5] quand les satellites sont trop peu nombreux pour estimer ce biais (`nsat < 3+nsys`, soit 4 satellites pour 2 systèmes). La contrainte tire x[5] vers la dernière valeur estimée avec au moins 6 satellites (écart-type 3 m), ou vers 0 (écart-type 10 m) avant la première estimation. La valeur n'est mémorisée qu'après succès de `valsol()` (chi²).
- **Statut** : **ON** dans l'app (et dans les deux binaires du harnais, `build.sh:8,17`). Ce code touche aussi le PVT Pocket SDR, qui appelle `pntpos()`, et le SPP rover de `rtkpos()`.
- **Raison** : commentaire `pntpos.c:384-392` (« losing one of 5 satellites no longer drops the fix »).

AVANT (stock b34, `pntpos.c:328-336`) :
```c
    /* constraint to avoid rank-deficient */
    for (i=0;i<NX-3;i++) {
        if (mask[i]) continue;
        v[nv]=0.0;
        for (j=0;j<NX;j++) H[j+nv*NX]=j==i+3?1.0:0.0;
        var[nv++]=0.01;
    }
    return nv;
}
```

APRÈS (app, `pntpos.c:42-48` et `372-401`) :
```c
#define ISB_GAL_STD 10.0        /* EliseSDR: std of the GPS-Galileo offset prior (m) */
#define ISB_GAL_STD_HOLD 3.0    /* EliseSDR: std of the held GPS-Galileo offset (m) */

#ifdef ELISESDR_ISB_CONSTRAINT
static double isb_gal_hold=0.0; /* last GPS-Galileo offset estimated with >= 6 satellites (m) */
static int isb_gal_valid=0, isb_gal_obs=0;
#endif
...
#ifdef ELISESDR_ISB_CONSTRAINT
    int nsat=nv,nsys=0;
    for (i=0;i<NX-3;i++) nsys+=mask[i];
#endif
    /* constraint to avoid rank-deficient */
    for (i=0;i<NX-3;i++) {
        if (mask[i]) continue;
        v[nv]=0.0;
        for (j=0;j<NX;j++) H[j+nv*NX]=j==i+3?1.0:0.0;
        var[nv++]=0.01;
    }
#ifdef ELISESDR_ISB_CONSTRAINT
    ...
    isb_gal_obs=mask[0]&&mask[2]&&nsat>=4+nsys;
    if (mask[0]&&mask[2]&&nsat<3+nsys) {
        v[nv]=(isb_gal_valid?isb_gal_hold:0.0)-x[5];
        for (j=0;j<NX;j++) H[j+nv*NX]=j==5?1.0:0.0;
        var[nv++]=SQR(isb_gal_valid?ISB_GAL_STD_HOLD:ISB_GAL_STD);
    }
#endif
    return nv;
}
```

AVANT / APRÈS dans `estpos()` (stock `pntpos.c:423-425`, app `pntpos.c:489-494`) :
```c
            /* validate solution */                                   /* stock */
            if ((stat=valsol(azel,vsat,n,opt,v,nv,NX,msg))) {
                sol->stat=opt->sateph==EPHOPT_SBAS?SOLQ_SBAS:SOLQ_SINGLE;
            }
```
```c
            /* validate solution */                                   /* app */
            if ((stat=valsol(azel,vsat,n,opt,v,nv,NX,msg))) {
#ifdef ELISESDR_ISB_CONSTRAINT
                if (isb_gal_obs) {isb_gal_hold=x[5]; isb_gal_valid=1;}
#endif
                sol->stat=opt->sateph==EPHOPT_SBAS?SOLQ_SBAS:SOLQ_SINGLE;
            }
```

#### R2 - `pntpos.c` : TGD selon la fréquence de la pseudo-distance (`ELISESDR_TGD_FREQ`)

- **Fonction** : `prange()`, branche mono-fréquence (`pntpos.c:149-178`).
- **But** : `update_sol()` de Pocket SDR place dans le slot 0 la première fréquence disponible, qui peut être L2/L5/E5/G2. Le stock applique toujours le TGD de L1. L'app le multiplie par (f_ref/f)² (GPS/QZS/GLO), choisit BGD E1E5a ou E1E5b selon la fréquence (GAL), et utilise TGD_B2I / TGD_B2ap (BDS, index `gettgd` 1 et 3), sans correction pour B3I (référence). Quand le slot contient bien la fréquence L1 (|f-fr| ≤ 1 kHz), le code d'origine s'exécute sans changement.
- **Statut** : **ON** (app et harnais).
- **Raison** : commentaire `pntpos.c:150-153` : « L2C needs gamma*TGD, not TGD (0.65*TGD, up to ~2 m, of error otherwise) ».
- Remarque : B2b (`CODE_L7D`) n'est pas traité dans le cas BDS et passe donc par le chemin stock (TGD B1). Voir l'annexe A.

AVANT (stock `pntpos.c:136-141`) :
```c
    else { /* single-freq (L1/E1/B1) */
        *var=SQR(ERR_CBIAS);
        
        if (sys==SYS_GPS||sys==SYS_QZS) { /* L1 */
            b1=gettgd(sat,nav,0); /* TGD (m) */
            return P1-b1;
```

APRÈS (app `pntpos.c:146-182`) :
```c
    else { /* single-freq (L1/E1/B1) */
        *var=SQR(ERR_CBIAS);
        
#ifdef ELISESDR_TGD_FREQ
        if (sys==SYS_GPS||sys==SYS_QZS||sys==SYS_GLO||sys==SYS_GAL||sys==SYS_CMP) {
            double f=sat2freq(sat,obs->code[0],nav),fr;
            if (sys==SYS_CMP) {
                if (obs->code[0]==CODE_L7I) return P1-gettgd(sat,nav,1); /* TGD_B2I */
                if (obs->code[0]==CODE_L5D||obs->code[0]==CODE_L5P||obs->code[0]==CODE_L5X) {
                    return P1-gettgd(sat,nav,3);                           /* TGD_B2ap */
                }
                if (obs->code[0]==CODE_L6I) return P1;                     /* B3I: reference */
            }
            else {
                fr=sys==SYS_GLO?sat2freq(sat,CODE_L1C,nav):FREQ1;
                if (f>0.0&&fr>0.0&&fabs(f-fr)>1e3) {
                    double s=SQR(fr/f);
                    if (sys==SYS_GLO) {
                        gamma=SQR(FREQ1_GLO/FREQ2_GLO);
                        return P1-s*gettgd(sat,nav,0)/(gamma-1.0);
                    }
                    if (sys==SYS_GAL) { /* E5a: BGD_E1E5a, E5b: BGD_E1E5b */
                        return P1-s*gettgd(sat,nav,fabs(f-FREQ5)<1e3?0:1);
                    }
                    return P1-s*gettgd(sat,nav,0); /* GPS/QZS L2/L5: (f1/f)^2*TGD */
                }
            }
        }
#endif
        if (sys==SYS_GPS||sys==SYS_QZS) { /* L1 */
            b1=gettgd(sat,nav,0); /* TGD (m) */
            return P1-b1;
```

#### R3 - `rtkext.h` (nouveau fichier)

- **But** : une seule structure globale `g_rtkext` porte tous les réglages des extensions RTK. **Tout à zéro = comportement RTKLIB 2.4.3** (`rtkext.h:1-2`). Un seul `rtk_t` est supposé, parce que l'état des extensions est statique.
- **Statut** : compilé dans l'app. Les champs utilisés par l'app sont `n2_k[2..3]`, `n2_snr0` et `minnb` (`rtk_engine.c:197-210`).

Extrait (`APP/rtkext.h:5-48`, abrégé) :
```c
typedef struct {
    /* M1: position-domain false-fix checks */
    double chi2pos;   /* reject fix if (xfix-xfloat)'Pf^-1(xfix-xfloat) > chi2pos (3 dof); 0=off */
    int    nconsist;  /* fix output only after this many consecutive consistent candidate fixes; 0=off */
    double jump0;     /* consistency: allowed epoch-to-epoch fix jump (m) */
    double vmax;      /* consistency: + vmax*dt (m/s), 0 in static use */
    double tstart;    /* no fix during the first tstart s after filter start; 0=off */
    int    minnb;     /* no fix with fewer than minnb DD ambiguities; 0=off */
    /* M2: partial ambiguity resolution */
    int    par; double parratio; int parmin;
    /* M3: robust down-weighting (IGG-III) of post-fit standardized DD residuals */
    double igg0,igg1; /* thresholds k0,k1; igg1=0 -> off */
    /* N1: demo5-style satellite exclusion for AR ... */
    int    n1_mindrop; double n1_ratio; double n1_thr; int n1_hold;
    /* N2: ... var += n2_k[i]*10^(-(snr-n2_snr0)/10) (m^2), i = 0:phase f1, 1:phase f2, 2:code f1, 3:code f2 */
    double n2_k[4];
    double n2_snr0;    /* reference C/N0 (dB-Hz), 0 = 45; a missing C/N0 counts as n2_snr0-15 */
    /* W1: wide-lane-first (cascaded) ambiguity resolution ... */
    int    wl_mode; int wl_nmin; double wl_thr; double wl_sigmax; double wl_sigc;
} rtkext_t;
extern rtkext_t g_rtkext;
extern long g_wl_stat[3];
```

#### R4 - `rtkpos.c` : en-tête

AVANT (stock `rtkpos.c:50-51`) :
```c
#include <stdarg.h>
#include "rtklib.h"
```
APRÈS (app `rtkpos.c:50-59`) :
```c
#include <stdarg.h>
#include "rtklib.h"
#ifdef ELISESDR_RTK_EXT
#include "rtkext.h"
static double ext_snr[MAXSAT][NFREQ]; /* rover C/N0 (dB-Hz) of the current epoch, for N2 */
/* W1: per-satellite SD Melbourne-Wubbena arc statistics (WL cycles) and current-epoch value */
static struct { double mean[MAXSAT],m2[MAXSAT]; int n[MAXSAT]; gtime_t tl[MAXSAT]; } ext_mw;
static double ext_mwep[MAXSAT]; static int ext_mwok[MAXSAT];
long g_wl_stat[3];
#endif
```

#### R5 - `rtkpos.c` : `varerr()`, N2 (variance selon le C/N0)

- **But** : ajouter à la variance SD de chaque mesure du rover un terme de forme SIGMA-ε, `k·10^(-(C/N0-snr0)/10)` m², avec un k pour chacun des types phase L1, phase L2, code L1 et code L2. Valeurs par défaut : `snr0=45` dB-Hz si non réglé, et un C/N0 manquant compte comme `snr0-15` (signal faible, jamais fort).
- **Statut** : **opt-in.** L'app appelle `nativeRtkCn0Weight(on, 4.8, 2.5, 45.0)` (`RtkEngine.kt:135`), mais `rtkCn0Weight=false` par défaut (`SettingsStore.kt:101`), et la phase reste à 0 (`rtk_engine.c:197`).
- **Raison** : k ajusté sur les résidus DD de code des 22 et 25/10 (RESULTATS_N1_N2.md §2). Sur des données indépendantes du 27/10, les faux fix en L1 baissent de 29 % en cinématique et de 40 % en statique, avec un gain mitigé en L1+L2 (RESULTATS_N2_live.md, Conclusion). N2 aggrave toutefois la fenêtre du faux fix live du 27/10 (126 fix, tous faux), d'où « N2 reste désactivé par défaut » (RESULTATS_N2_live.md:82-84).

AVANT (stock `rtkpos.c:386-400`) :
```c
static double varerr(int sat, int sys, double el, double bl, double dt, int f,
                     const prcopt_t *opt)
{
    double a,b,c=opt->err[3]*bl/1E4,d=CLIGHT*opt->sclkstab*dt,fact=1.0;
    double sinel=sin(el);
    int nf=NF(opt);
    ...
    a=fact*opt->err[1];
    b=fact*opt->err[2];
    
    return 2.0*(opt->ionoopt==IONOOPT_IFLC?3.0:1.0)*(a*a+b*b/sinel/sinel+c*c)+d*d;
}
```

APRÈS (app `rtkpos.c:404-417`) :
```c
    a=fact*opt->err[1];
    b=fact*opt->err[2];
    
    double ex=0.0;
#ifdef ELISESDR_RTK_EXT
    { /* N2: C/N0-dependent variance (rover only; the base is a geodetic receiver) */
        int fi=f%nf; double kk=g_rtkext.n2_k[(f<nf?0:2)+(fi<2?fi:1)],sn=ext_snr[sat-1][fi<NFREQ?fi:0];
        double s0=g_rtkext.n2_snr0>0.0?g_rtkext.n2_snr0:45.0; /* unset reference -> 45 dB-Hz */
        if (sn<=0.0) sn=s0-15.0; /* missing C/N0: weight as a weak signal, never as a strong one */
        if (kk>0.0) ex=kk*pow(10.0,-(sn-s0)/10.0);
    }
#endif
    return 2.0*(opt->ionoopt==IONOOPT_IFLC?3.0:1.0)*(a*a+b*b/sinel/sinel+c*c)+d*d+ex;
}
```

#### R6 à R9 - `rtkpos.c` : `resamb_ext()` remplace `resamb_LAMBDA()`

Quand `ELISESDR_RTK_EXT` est défini (cas de l'app), `relpos()` appelle **toujours** `resamb_ext()` (`rtkpos.c:1920-1924`). Si tous les champs valent 0, le résultat est identique à RTKLIB. Preuve dans RESULTATS_N1_N2.md §5 : sorties `RTK_SUMMARY` identiques, md5 `5331… (md5 tronqué)`, pour une compilation sans extension et une compilation avec extension à zéro. Même chose dans RESULTATS_widelane.md (« Contrôle wl_mode=0 », 48 combinaisons, 0 différence).

AVANT (stock `rtkpos.c`, `relpos()`) :
```c
    /* resolve integer ambiguity by LAMBDA */
    if (stat!=SOLQ_NONE&&resamb_LAMBDA(rtk,bias,xa)>1) {
```
APRÈS (app `rtkpos.c:1919-1925`) :
```c
    /* resolve integer ambiguity by LAMBDA */
#ifdef ELISESDR_RTK_EXT
    if (stat!=SOLQ_NONE&&resamb_ext(rtk,bias,xa)>1) {
#else
    if (stat!=SOLQ_NONE&&resamb_LAMBDA(rtk,bias,xa)>1) {
#endif
```

AVANT, le cœur de `resamb_LAMBDA()` (stock `rtkpos.c:1347-1458`, abrégé) : un seul LAMBDA sur toutes les ambiguïtés, puis le test de ratio.
```c
    if ((nb=ddidx(rtk,ix))<=0) { errmsg(rtk,"no valid double-difference\n"); free(ix); return 0; }
    ...
    if (!(info=lambda(nb,2,y,Qb,b,s))) {
        rtk->sol.ratio=s[0]>0?(float)(s[1]/s[0]):0.0f;
        if (rtk->sol.ratio>999.9) rtk->sol.ratio=999.9f;
        /* validation by popular ratio-test */
        if (s[0]<=0.0||s[1]/s[0]>=opt->thresar[0]) {
            ... /* xa = xa - Qab*Qb^-1*(y-b), Pa = ... */
            restamb(rtk,bias,nb,xa);
        }
        else { errmsg(rtk,"ambiguity validation failed ..."); nb=0; }
    }
```

APRÈS, `resamb_ext()` (app `rtkpos.c:1497-1722`), avec une boucle `retry:` qui enchaîne les étapes suivantes :

**R6 - M1 (contrôles dans le domaine position)**, app `rtkpos.c:1514-1532` (départ, garde `tstart`/`minnb`), `1631-1648` (chi2pos), `1698-1712` (nconsist) :
```c
    /* filter start time (reset after a data gap) */
    if (ext_st.t0.time==0||fabs(timediff(rtk->sol.time,ext_st.tlast))>opt->maxtdiff) {
        ext_st.t0=rtk->sol.time; ext_st.cnt=0;
        memset(ext_st.n1ex,0,sizeof(ext_st.n1ex));
    }
    ...
    /* start-up guards */
    if ((ex->tstart>0.0&&timediff(rtk->sol.time,ext_st.t0)<ex->tstart)||
        (ex->minnb>0&&nb0<ex->minnb)) {
        for (i=0;i<MAXSAT;i++) for (j=0;j<NFREQ;j++) rtk->ssat[i].fix[j]=1;
        free(ix); ext_st.cnt=0;
        return 0;
    }
    ...
            /* M1: fixed position must be statistically close to float position */
            ok=1;
            if (ex->chi2pos>0.0) {
                ... q = dx' P3^-1 dx ...
                    if (q>ex->chi2pos) { ok=0; errmsg(rtk,"fix rejected by position test ..."); }
            }
    ...
    /* M1: consistency of consecutive candidate fixes */
    if (nb>0&&ex->nconsist>0) {
        ...
        if (ext_st.cnt>0&&dtc>0.0&&dtc<=1.5*tt&&
            SQRT(q)<=ex->jump0+(opt->mode==PMODE_KINEMA?ex->vmax*dtc:0.0)) ext_st.cnt++;
        else ext_st.cnt=1;
        ...
        if (ext_st.cnt<ex->nconsist) nb=0;
    }
```
- Statut : **`minnb` ON = 8 dans l'app** (`SettingsStore.kt:103`, `rtk_engine.c:207-212`). Raison : un faux fix de 0,45 m tenu avec 6 satellites et un ratio de 3,6-9,8 le 27/10. `minnb 8` le supprime, pour 2 à 4 % de fix en moins les 22 et 25/10 ; `minnb 6` ne suffit pas (RESULTATS_N2_live.md:65-84).
- `chi2pos` : **rejeté**, « néfaste » (718 -> 42 fix en statique sans rejeter les faux), RESULTATS_methodes_articles.md §4.2.
- `nconsist` : harnais seulement, gain marginal et redondant avec la garde de démarrage (§4.3).
- `tstart` : retenu sur le principe (§5), mais **l'app ne l'utilise pas**. Elle a sa propre garde de 60 s dans `rtk_engine.c` (P1, `nativeRtkFixGuard`), qui dégrade la sortie FIX en FLOAT au lieu de bloquer l'AR.

**R7 - M2 (AR partielle)**, app `rtkpos.c:1607-1614`, `1652-1658` :
```c
        /* satellite removal criterion (largest value removed first) */
        for (i=0;i<nb;i++) {
            k=ix[i*2+1]-na;
            cr[i]=ex->par==1?-rtk->ssat[k%MAXSAT].azel[1]:
                  (ex->par==2?Qb[i+i*nb]:fabs(y[i]-b[i])/SQRT(Qb[i+i*nb]));
        }
        thr=!n1pass&&nb<nb0&&ex->parratio>0.0?ex->parratio:opt->thresar[0];
        ...
        /* M2: partial AR, remove one satellite and retry */
        if (!ex->par||n1pass||nb-1<pmin) { nb=0; break; }
        for (d=0,i=1;i<nb;i++) if (cr[i]>cr[d]) d=i;
        k=ix[d*2+1]-na; rtk->ssat[k%MAXSAT].fix[k/MAXSAT]=1;
        for (i=d;i<nb-1;i++) { ix[i*2]=ix[i*2+2]; ix[i*2+1]=ix[i*2+3]; }
        nb--;
```
- Statut : **rejeté**. Au ratio 3, les faux fix passent de 24 à 142 en cinématique nf=2 (retrait par résidu), avec des erreurs de 5 à 12 m. Au ratio 8, M2 devient neutre (RESULTATS_methodes_articles.md §4.4).

**R8 - N1 (exclusion d'un satellite à tour de rôle, inspirée de demo5)**, app `rtkpos.c:1534-1553` (exclusions maintenues), `1660-1696` (essai à tour de rôle) :
```c
        else if (nb==0&&nb0>=ex->n1_mindrop) { /* try excluding the next satellite, round-robin */
            int cand=-1,cmin=-1,nr=0;
            for (i=0;i<nb00;i++) {
                k=(ix0[i*2+1]-na)%MAXSAT;
                if (k>=ext_st.n1last&&(cand<0||k<cand)) cand=k;
                if (cmin<0||k<cmin) cmin=k;
            }
            if (cand<0) cand=cmin;
            ...
            if (cand>=0&&nr>=4&&nr>=pmin) {
                ...
                nbf=cand; nb0=nb; n1pass=1; ok=0;
                goto retry;
            }
        }
```
Acceptation : `thr = max(thresar[0], n1_ratio·ratio0, n1_thr)` (`rtkpos.c:1613-1615`). Un satellite accepté reste exclu au plus `n1_hold` époques, et toutes les exclusions sont levées dès que l'AR échoue (`rtkpos.c:1672-1674`).
- Statut : **rejeté**. Sur 8 scénarios, les époques fausses passent de 261 à 632, soit ×2,4 (RESULTATS_N1_N2.md §6). Écarts avec demo5 listés en §1 du même fichier : époque courante au lieu de `prev_ratio2`, pas d'`arfilter`, pas de compteur `lock` négatif.

**R9 - W1 (« wide-lane d'abord »)**, app `rtkpos.c:1458-1495` (`wl_accum`, `wl_constrain`), `1554-1582` (application), `1795-1816` (calcul MW dans `relpos`) :
```c
    if (ex->wl_mode&&opt->nf>=2) { /* W1: constrain N1-N2 of the DD pairs whose WL is fixed by the MW average */
        int nmin=ex->wl_nmin>0?ex->wl_nmin:30,napp=0,p,q;
        double thr=ex->wl_thr>0.0?ex->wl_thr:0.15,smax=ex->wl_sigmax>0.0?ex->wl_sigmax:0.12;
        double sc=ex->wl_sigc>0.0?ex->wl_sigc:0.02;
        for (p=0;p<nb0;p++) {
            ...
            dd=mr-mt; sig=SQRT(vr+vt);
            if (sig>smax||fabs(dd-floor(dd+0.5))>thr) continue;
            ...
            wl_constrain(rtk->x,rtk->P,nx,idx,hv,floor(dd+0.5),sc*sc);
```
La MW SD est moyennée par satellite (Welford). L'arc repart à zéro sur LLI, saut de cycle, trou de plus de 10 s ou saut MW de plus de 6 cycles. La contrainte s'applique à une **copie** de x et P, restaurée en fin de fonction (`rtkpos.c:1715-1717`).
- Statut : **rejeté** (`wl_mode=0`, défaut). Peu de paires passent le seuil, et le biais L2C (rover) / L2W (base) dépend du satellite (fractions constantes par paire, par exemple -0,19), si bien qu'un WL entier est faux ou rejeté (RESULTATS_widelane.md, Lecture et Recommandation).
- `getenv("WL_DBG")` (`rtkpos.c:1570`) : trace de debug, n'est évaluée que si `wl_mode` est actif.

#### R10 - `rtkpos.c` : `relpos()`, M3 IGG-III

Ce bloc est inséré dans la boucle d'itération du filtre, après `filter()` (app `rtkpos.c:1853-1877`). Le stock n'a rien à cet endroit : après `filter()`, il passe directement à `trace(4,"x(%d)=",...)`.

```c
#ifdef ELISESDR_RTK_EXT
        /* M3: IGG-III down-weighting of large standardized post-fit residuals */
        if (g_rtkext.igg1>0.0&&zdres(0,obs,nu,rs,dts,var,svh,nav,xp,opt,0,y,e,azel,freq)) {
            ...
                for (k=0;k<nv;k++) {
                    z=fabs(v2[k])/SQRT(R2[k+k*nv]);
                    mw[k]=z<=g_rtkext.igg0?1.0:(z<g_rtkext.igg1?
                          z/g_rtkext.igg0*SQR((g_rtkext.igg1-g_rtkext.igg0)/(g_rtkext.igg1-z)):1E6);
                    if (mw[k]>1.0) nw++;
                }
                if (nw>0) {
                    for (k=0;k<nv*nv;k++) R[k]*=SQRT(mw[k%nv]*mw[k/nv]);
                    matcpy(xp,rtk->x,rtk->nx,1);
                    matcpy(Pp,rtk->P,rtk->nx,rtk->nx);
                    if (filter(xp,Pp,H,v,R,rtk->nx,nv)) { ... }
```
- Statut : **rejeté comme défaut** (harnais `X_IGG0/X_IGG1`). Favorable en statique (+4 à +6 points de fix, 0 faux), mais 41 faux fix (jusqu'à 1,5 m) en cinématique nf=2 (RESULTATS_methodes_articles.md §4.5). La partie « surbornage » de M3 n'est pas du code : c'est un réglage `err`/`eratio` (`X_ERR`, `X_ERATIO`), également non retenu.

#### R11 - `rtkpos.c` : export des résidus `RTK_RESDUMP`

App `rtkpos.c:1886-1898`, juste après le calcul des résidus post-ajustement du flottant (stock : rien entre `ddres(...)` et `/* validation of float solution */`) :
```c
#ifdef ELISESDR_RTK_EXT
        if (getenv("RTK_RESDUMP")) { /* float post-fit DD residuals: t type f el_j el_i v sigma */
            static FILE *fdump=NULL;
            if (!fdump) fdump=fopen(getenv("RTK_RESDUMP"),"w");
            for (i=0;fdump&&i<nv;i++) {
                ...
                fprintf(fdump,"%.0f %d %d %.2f %.2f %.4f %.4f %.1f %.1f\n", ...);
```
- Statut : outil de debug du harnais. Il a servi à mesurer les kurtosis et les facteurs de surbornage (RESULTATS_methodes_articles.md §1 M3). Le `getenv` est aussi compilé dans l'app : il est évalué à chaque époque mais n'a pas d'effet sans la variable.

#### R12 - `rtkpos.c` : `relpos()`, C/N0 et MW de l'époque

AVANT (stock) : `/* temporal update of states */ udstate(rtk,obs,sat,iu,ir,ns,nav);` suit directement la sélection des satellites.

APRÈS (app `rtkpos.c:1795-1819`) :
```c
#ifdef ELISESDR_RTK_EXT
    memset(ext_snr,0,sizeof(ext_snr));
    for (i=0;i<ns;i++) for (j=0;j<nf&&j<NFREQ;j++) ext_snr[sat[i]-1][j]=obs[iu[i]].SNR[j]*SNR_UNIT;
    if (g_rtkext.wl_mode&&nf>=2) { /* W1: SD MW (WL cycles) of this epoch */
        ...
                double lw=(f1*l1*o[r]->L[0]-f2*l2*o[r]->L[1])/(f1-f2); /* WL phase (m) */
                double pn=(f1*o[r]->P[0]+f2*o[r]->P[1])/(f1+f2);       /* NL code (m) */
                mw[r]=(lw-pn)*(f1-f2)/CLIGHT;                          /* cycles of lambda_WL */
        ...
    }
#endif
    /* temporal update of states */
    udstate(rtk,obs,sat,iu,ir,ns,nav);
```
- Raison : `rtk->ssat[].snr` n'est rempli qu'après le filtre. Le C/N0 de l'époque doit donc être copié avant, pour que `varerr()` (N2) puisse l'utiliser (RESULTATS_N1_N2.md §1).

#### R13 - `rtkpos.c` : `rtkinit()`

AVANT (stock `rtkpos.c:1658-1663`) :
```c
extern void rtkinit(rtk_t *rtk, const prcopt_t *opt)
{
    sol_t sol0={{0}};
    ...
    trace(3,"rtkinit :\n");
    
    rtk->sol=sol0;
```
APRÈS (app `rtkpos.c:2011-2023`) :
```c
    trace(3,"rtkinit :\n");
#ifdef ELISESDR_RTK_EXT
    memset(&ext_st,0,sizeof(ext_st));
    memset(&ext_mw,0,sizeof(ext_mw)); memset(ext_mwok,0,sizeof(ext_mwok));
#endif
    
    rtk->sol=sol0;
```

### 4.4 Fichiers vérifiés et non modifiés par EliseSDR

- **`rtcm3.c`, mapping B2b « 7D »** : 39 lignes de diff contre le stock, mais **0 contre Pocket SDR**. C'est donc une modification de Takasu. Extrait (Pocket SDR = app, `rtcm3.c:126-132`) :
  ```c
      "7D","7P","7Z",""  ,""  ,"1D","1P","1X"
  #else /* + extensions */
      ""  ,"2I","2Q","2X","1S","1L","1Z","6I","6Q","6X","6D","6P",
      "6Z","7I","7Q","7X",""  ,"8D","8P","8X",""  ,"5D","5P","5X",
      "7D","7P","7Z",""  ,""  ,"1D","1P","1X"
  #endif
  ```
  Le stock b34 ne connaît pas « 7D » dans la table MSM BDS. C'est pourquoi le `convbin` b34 du système jette B2b (RESULTATS_E5b_B2.md §1).
- **`rtklib_wrap.c`** : `diff -w` contre `PocketSDR/lib/build/rtklib_wrap.c` vide (fichier de Takasu, 2021-12-24 / 2022-02-08).
- **`rtcm3e.c`, `options.c`, `lambda.c`, `solution.c`** : identiques au stock.

### 4.5 Code RTK propre à EliseSDR (hors RTKLIB)

#### P1 - `CPP/rtk_engine.c` : moteur RTK JNI

**Rôle** : la base arrive en RTCM3 depuis le client NTRIP, le rover vient du PVT Pocket SDR (hook `sdr_pvt_epoch_hook`, appelé par `sdr_pvt.c:748-762` avec `ELISESDR_HOOKS`), et `rtkpos()` est appelé à chaque époque. Toutes les fonctions sont protégées par un mutex.

| Élément | Lignes | Algorithme / rôle | Défaut app |
|---|---|---|---|
| `nativeRtkConfig` | 93-141 | `prcopt_default` + `elmaskar=max(elmask,15°)`, `minlock=30`, `err[1]=err[2]=0.015`, RAIM-FDE (`posopt[4]=1`), iono/tropo broadcast/Saastamoinen, `maxtdiff=30`, `outsingle=1` | toujours |
| `nativeRtkInput` | 272-294 | `input_rtcm3()` octet par octet ; epoch complet -> `base_obs` (`rcv=2`) ; 1005/1006 -> position de base | toujours |
| tri par satellite | 302-305, 417-418 | `qsort` rover et base, parce que `selsat()` fusionne deux listes triées | toujours |
| `l1_family` / `code_match` | 320-342 | choix du signal L1 du rover compatible avec le code de la base (même code 3, même famille de phase 2, famille connue différente 0) ; E1C contre E1B : 0 % contre 33 % de fix (commentaire 316-319) | toujours |
| remappage des slots | 364-407 | slot étendu -> slot 0, effacement des slots étendus, slot L2 repris de n'importe quelle entrée du satellite | toujours |
| table `l2corr` | 40-47, 143-166, 398-404 | correction de phase L2 GPS par satellite (cycles) ; satellite absent de la table -> L1 seul | vide (OFF) |
| décalage d'antenne L2 | 49-55, 214-222, 227-228 | `pcvr[0].off[1]` = E/N/U de l'antenne L2 par rapport à L1, appliqué par `antmodel()` | 0 (OFF), activé si saisi |
| fusion des éphémérides | 420-432 | éphémérides rover + base (RTCM) dans un `nav_t` local | toujours |
| hook TDCP | 447-450 | `slip_tdcp_check()` avant `rtkpos()`, position = dernière solution RTK, sinon PVT | **ON** |
| garde de fix | 57, 179-187, 465-470 | FIX -> FLOAT (rr = x) pendant `fix_guard_s` après la 1re solution | **60 s** |
| `nativeRtkCn0Weight` | 189-202 | règle `g_rtkext.n2_k[2..3]`, `n2_snr0` (N2, code seulement) | **OFF** |
| `nativeRtkMinAmb` | 204-212 | règle `g_rtkext.minnb` | **8** |

Défauts lus dans `SettingsStore.kt:79-103` (`rtkFreqs=1`, `rtkL2Corr=""`, `rtkL2Ant*=0`, `rtkTdcp=true`, `rtkFixGuardSec=60.0`, `rtkCn0Weight=false`, `rtkMinAmb=8`) et appels dans `RtkEngine.kt:126-136`.

Extrait clé, remappage du rover et correction L2 (`rtk_engine.c:384-407`) :
```c
        obsd_t o = obs->data[bi];
        if (bk != 0) {
            o.P[0] = o.P[bk]; o.L[0] = o.L[bk]; o.D[0] = o.D[bk];
            o.SNR[0] = o.SNR[bk]; o.LLI[0] = o.LLI[bk]; o.code[0] = o.code[bk];
        }
        for (int k = NFREQ; k < NFREQ + NEXOBS; k++) {
            o.P[k] = 0.0; o.L[k] = 0.0; o.D[k] = 0.0f; o.code[k] = 0;
        }
        for (int j = 0; j < obs->n && o.P[1] == 0.0; j++) {         // L2 slot from any entry of the satellite
            ...
        }
        if (l2corr_n > 0 && sys == SYS_GPS && (o.P[1] != 0.0 || o.L[1] != 0.0)) {
            if (l2corr_set[sat - 1]) {
                if (o.L[1] != 0.0) o.L[1] -= l2corr[sat - 1];            // calibrated: L2 - corr
            } else {
                o.P[1] = 0.0; o.L[1] = 0.0; o.D[1] = 0.0f; o.code[1] = 0; // not calibrated: L1 only
            }
        }
```
Décalage d'antenne L2 et garde de fix (`rtk_engine.c:227-228`, `465-470`) :
```c
    memset(&popt.pcvr[0], 0, sizeof(popt.pcvr[0]));     // L1 offset 0, base (pcvr[1]) untouched
    for (int i = 0; i < 3; i++) popt.pcvr[0].off[1][i] = l2ant[i];
...
    if (ok && rtk.sol.stat != SOLQ_NONE && t_first.time == 0) t_first = rtk.sol.time;
    if (ok && rtk.sol.stat == SOLQ_FIX && fix_guard_s > 0.0 &&
        timediff(rtk.sol.time, t_first) < fix_guard_s) {   // start-up guard: report the float solution
        for (int i = 0; i < 3; i++) rtk.sol.rr[i] = rtk.x[i];
        rtk.sol.stat = SOLQ_FLOAT;
    }
```

#### P2 - `CPP/slip_tdcp.c` / `slip_tdcp.h` : détecteur de sauts de cycle TDCP

**Rôle** : le récepteur ne signale pas tous ses sauts (demi-cycles L2, sauts L2 communs à tous les satellites). Le détecteur met le bit 0 de `LLI[f]` à 1, et RTKLIB réinitialise alors l'ambiguïté (`slip_tdcp.h:31-35`, `rtk_engine.c:168-171`).

**Algorithme** (`slip_tdcp.c:5-16`) :
1. Par satellite et par fréquence : `z = λ·L - ρ + c·dts`, avec ρ géométrique (Sagnac) vers une position approchée au mètre près.
2. Entre deux époques (Δt < 1,5 s) : `y = z(t)-z(t-1) = -u·dx + dclk`. Les 4 inconnues sont ajustées sur L1 (≥ 5 satellites).
3. Mode 0 (glouton, comme la référence Python) : on retire le pire résidu tant qu'il dépasse `thr` et qu'il reste plus de 5 satellites. Mode 1 (consensus, choisi par l'app) : on cherche d'abord le plus grand ensemble cohérent parmi tous les sous-ensembles de 4 satellites (au plus 1820 pour 16), puis on réajuste dessus. Ce mode tient quand plusieurs satellites sautent ensemble.
4. L2 est testé avec le même dx et le même dclk. Si |résidu| > `thr` (0,05 m), un saut est signalé.
5. GPS seul par défaut, élévation ≥ `ELMIN` = 5° (`slip_tdcp.c:24-27` : 15° ne laissait que 4 satellites GPS le 25/10).

```c
#define MAXTD   1.5                 // maximum time between two epochs (s)
#define MINSAT  5                   // minimum L1 satellites for the fit
#define ELMIN   (5.0 * D2R)         // satellites below this elevation are ignored (TDCP needs no
                                    // tropo/multipath model over 1 s; 15 deg left only 4 GPS sats
                                    // on 2026-10-25 and the detector was silent)
...
            if (g_mode == 1 && n1 <= MAXCON && consensus(a1, y1, n1, use)) {
                nuse = 0;                            // keep the consensus set, refit on it
                for (int i = 0; i < n1; i++) nuse += use[i];
                if (nuse < MINSAT) for (int i = 0; i < n1; i++) use[i] = 1;
            }
            for (;;) {
                if (!(ok = fit(a1, y1, use, n1, x))) break;
                ...
                if (rw > g_thr && nuse > MINSAT) { use[worst] = 0; nuse--; }
                else break;
            }
```
- Statut : **ON** dans l'app (`SettingsStore.kt:97` `rtkTdcp = true`, `RtkEngine.kt:132` `nativeRtkTdcp(on, 0.05, 1)`).
- Raison : RESULTATS_tdcp.md. Bruit sans saut de 0,8 mm (L1) et 3,4 mm (L2) en médiane ; un seuil de 0,05 m réduit les faux fix en cinématique nf=2. GPS+Galileo dans un même ajustement donne des résultats mitigés (§5), d'où GPS seul.

#### P3 - Harnais de rejeu `TEST/rtk_replay.c` + `TEST/build.sh`

**Rôle** : rejouer hors ligne des RINEX rover + base dans `rtkpos()` avec les mêmes options que `nativeRtkConfig/nativeRtkStart` (`rtk_replay.c:44-52`), le même RTKLIB et le même `slip_tdcp.c`. Sortie : nombre de fix, faux fix > 5 cm / > 10 cm, TTFF, moitiés H1/H2. Seuls des écarts en mètres sont affichés, jamais de coordonnées.

- `build.sh:8` construit `replay` (chaîne SPP, sans `ELISESDR_RTK_EXT`). Avec `RTK_REPLAY=1`, `build.sh:16-17` construit `rtk_replay` avec `-DELISESDR_RTK_EXT` (ou `EXT_FLAG=""` pour obtenir RTKLIB pur).
- Options `X_*` lues par `envd()` (`rtk_replay.c:55-69`) : `X_CHI2 X_NCONS X_JUMP0 X_VMAX X_TSTART X_MINNB` (M1), `X_PAR X_PARMIN X_PARRATIO` (M2), `X_IGG0 X_IGG1 X_ERR X_ERATIO X_ERATIO2` (M3), `X_N1 X_N1RATIO X_N1HOLD X_N1THR` (N1), `X_N2KP1 X_N2KP2 X_N2KC1 X_N2KC2 X_N2SNR0` (N2), `X_WLMODE X_WLN X_WLTHR X_WLSIG X_WLSIGC` (W1), `X_TDCP X_TDCP_THR X_TDCP_SYS X_TDCP_MODE`, `X_RATIO`, `X_NAVSYS`, `X_NOL2SYS`, ainsi que `RTK_TSKIP`, `RTK_SUMMARY`, `RTK_VERBOSE`, `RTK_FIXLOG`, `TDCP_LIST`.
- Écarts avec l'app : `elmin` est fixé à 15° dans le harnais, alors que l'app utilise le masque réglé (`rtk_replay.c:46`) ; le mode TDCP vaut 1 par défaut dans les deux.
- **Correctif argv[11]** (`rtk_replay.c:33`) :
  ```c
      const char *ropt = argc > 11 ? argv[11] : "";   // was argv[12]: the documented option string (argv[11]) was ignored
  ```
  AVANT, l'option RINEX du rover (`"-GL1C -GL2S -EL1B"`) était lue en `argv[12]`, donc ignorée dans **tous** les rejeux antérieurs au 28/10 (RESULTATS_E5b_B2.md §2 et §4.4). Les résultats des 22-27/10 ont été obtenus sans sélection de signaux et sont à relancer.

---

## 5. Code application et outils

Chemins relatifs à `android_app/elisesdr-android/app/src/main/`. Avant/après tirés de `git diff HEAD` (modifications non commitées le 28/10).

| Fichier | État | Rôle |
|---|---|---|
| `java/.../core/Signals.kt` | modifié (+33/-4) | 8 signaux ajoutés au catalogue (L1CD, E5AQ, E5BQ, E6C, B1CP, B2I, B2BI, B2AP) ; lecture de FBW dans la conf (`confFbw`) |
| `java/.../core/ReceiverEngine.kt` | modifié (+7/-1) | transmet `fbw1`/`fbw2` (correction du retard des filtres FI), `ekf`, `slipchk` ; état RTK dans la trace |
| `java/.../core/RtkEngine.kt` | modifié (+11) | envoie au moteur RTK : offset L2, table L2, TDCP, garde, C/N0, min ambiguïtés |
| `java/.../core/NativeSdr.kt` | modifié (+12 / -42) | 6 nouvelles fonctions JNI RTK. Les -42 lignes retirent des fonctions JNI de modules non GNSS supprimés de l'application (hors périmètre) |
| `java/.../data/SettingsStore.kt` | modifié (+49) | 10 nouveaux réglages persistants (valeurs par défaut : section 2) |
| `java/.../ui/screens/RtkSetupScreen.kt` | modifié (+58) | interface : table L2, offset d'antenne (E/N/U ou distance/azimut/haut), TDCP, C/N0, min ambiguïtés, garde |
| `java/.../ui/screens/SettingsScreen.kt` | modifié (+15/-7) | interrupteurs « Position Kalman filter » et « Smoothing slip check » ; retrait d'entrées de menu hors périmètre |
| `cpp/ekf_pvt.c/.h` | **nouveau** (282 + 79 lignes) | EKF statique après `pntpos()` (2.14) |
| `cpp/hatch_smooth.c/.h` | **nouveau** (116 + 36 lignes) | Hatch déplacé hors de `sdr_pvt.c`, avec contrôle de pente code - phase (2.14) |
| `cpp/slip_tdcp.c/.h` | nouveau | détecteur TDCP (2.2), décrit en section 4 |

### 5.1 `Signals.kt` : correction du retard des filtres FI (nouvelle fonction)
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

### 5.2 `ReceiverEngine.kt`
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

### 5.3 `RtkEngine.kt` (avant `nativeRtkStart()`)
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

### 5.4 `NativeSdr.kt` : nouvelles fonctions JNI RTK
```kotlin
    @JvmStatic external fun nativeRtkL2Corr(table: String)
    @JvmStatic external fun nativeRtkL2AntOffset(e: Double, n: Double, u: Double)
    @JvmStatic external fun nativeRtkTdcp(on: Int, thr: Double, mode: Int)
    @JvmStatic external fun nativeRtkFixGuard(sec: Double)
    @JvmStatic external fun nativeRtkCn0Weight(on: Int, kc1: Double, kc2: Double, snr0: Double)
    @JvmStatic external fun nativeRtkMinAmb(n: Int)
```

### 5.5 `SettingsStore.kt` : nouveaux réglages et valeurs par défaut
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

### 5.6 `RtkSetupScreen.kt` : interface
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
La table L2 proposée par défaut (`L2_TABLE_<2026-10-19>`) est **obsolète** : les décalages changent d'un jour à l'autre (2.1). Elle n'est utilisée que si l'offset est nul.

### 5.7 `SettingsScreen.kt`
APRÈS (ajout dans la section Receiver, verrouillé pendant la poursuite) :
```kotlin
    ToggleRow("Position Kalman filter",
        "Static receivers only (a moving one is not followed). Smooths the position, not RTK; keep Code smoothing on",
        s.pvtEkf, enabled = !locked) { v -> vm.updateSettings { it.copy(pvtEkf = v) } }
    ToggleRow("Smoothing slip check (experimental)",
        "Restarts code smoothing of a satellite whose code minus carrier drifts (> 0.4 m/s over 40 s)",
        s.pvtSlipCheck, enabled = !locked) { v -> vm.updateSettings { it.copy(pvtSlipCheck = v) } }
```

### 5.8 `hatch_smooth.c` (nouveau ; avant : `smooth_obs()` statique dans `sdr_pvt.c`)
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

### 5.9 `ekf_pvt.c` (nouveau)
Port du filtre `FiltreKalman` du récepteur Python, avec deux corrections (`ekf_pvt.h:6-10`) :
- une époque avec moins de 4 mesures dans la porte est sautée ;
- l'ionosphère vient toujours de `pntpos`, jamais d'une estimation aidée par L2.

Mesure : `z = r(sol.rr) + resp + c(dtr0 + dtr_sys)` ; vitesse tirée de la différence de phase entre deux époques. Point d'entrée : `ekf_pvt_step()` (`ekf_pvt.c:247`). Redémarrage si saut > 100 m, trou > 10 s ou 10 rejets consécutifs (`ekf_pvt.h:35-38`).

### 5.10 Outils Python (`tools/`, tous nouveaux, non suivis par git)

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

## 6. Résultats de synthèse

### 6.1 Sessions RTK en direct, 27-28/10 (application, base ENSMM à environ 200 m, antennes statiques)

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

### 6.2 Sans RTK

| Méthode | Erreur horizontale | Source |
|---|---|---|
| RTKLIB single (L1/E1) | 11,8-11,9 m RMS | `data/fgo/stats_*.json` |
| Application, Hatch 100 s, multi-constellation | 4,2 m (50 %) / 11,5 m (95 %) le 26/10 ; 3,54 m RMS / 7,30 m (95 %) le 28/10 | [J 2026-10-27], [J 2026-10-28] |
| Graphe de facteurs hors ligne (FULL) | 2,1-3,1 m RMS | `data/fgo/stats_*.json` |
| PPP flottant hors ligne (statique, 15-23 min) | 2,6-5,0 m | `data/ppp/RESULTATS_ppp.md` |

### 6.3 Comparaison avec des classes de récepteurs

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

## 7. Articles utiles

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

## 8. Limites et travaux futurs

### 8.1 Limites

1. **Mouvement non démontré.** Tous les résultats RTK sont en statique, ou en mode cinématique avec les antennes immobiles. Le 28/10 à 15:00, un déplacement du plateau de 30 cm avec la PLL à 5 Hz a fait passer le nombre de satellites de 15 à 3, et le fix a été perdu [J 2026-10-28]. Le calcul de la section 2.9 explique ce comportement : pour une accélération de 5 m/s² (main qui démarre ou s'arrête), l'erreur de phase statique d'une PLL du 2e ordre vaut **106° à 5 Hz** (décrochage, la limite pratique est d'environ 45°), contre **26,6°** (environ 27°) à 10 Hz et 11,8° à 15 Hz. Une PLL de 5 Hz perd donc le verrouillage sous mouvement de main.
2. **Test PPK du 28/10.** Un post-traitement PPK avec le `rnx2rtkp` d'origine (non modifié) n'a fixé que **1 %** des époques sur ces données [J 2026-10-28, chiffre communiqué par l'auteur ; pas de fichier de résultats cité dans les annexes, non vérifié ici]. Cela indique que les ajouts d'EliseSDR (offset d'antenne L2, détecteur TDCP, minimum de 8 ambiguïtés, E5b) sont nécessaires sur ces données à deux antennes. Ce n'est pas un essai de mouvement propre : un essai propre reste à faire.
3. **Sessions courtes.** Les sessions durent de 10 à 25 min, et les faux fix forment des épisodes corrélés (3 à 10 par configuration). Les écarts N2 sur les faux fix (26 -> 18) ne sont pas statistiquement significatifs (`RESULTATS_N1_N2.md` §6). Il faut des sessions de 1 à 2 h.
4. **Ciel réduit.** Les antennes sont contre un mur de fenêtre, le pire cas pour le multitrajet du code. Bruit MP1 du rover : 1,5-3,5 m, contre 0,26 m à la base. Un essai à 2-3 m de tout mur et avec un plan de masse reste à faire.
5. **Deux antennes au lieu d'une.** Le vecteur L1 -> L2 doit être remesuré si les antennes bougent l'une par rapport à l'autre (2.1). De plus J4 ne couvre que 1210 à 1250 MHz : E6 (HAS), B3 et L5 ne sont pas reçus.
6. **Dérive code - porteuse en L1** (2.16) : cause racine inconnue. Elle limite la partie lente du bruit de code (0,44-1,51 m), donc le SPP, le PPP et le TEC absolu.
7. **Comparaison commerciale.** Les valeurs de smartphones, de modules F9P et de récepteurs géodésiques du tableau 6.3 sont des ordres de grandeur non vérifiés dans ce dépôt.

### 8.2 Travaux futurs

1. **Essai de mouvement propre**, avec PLL 10 Hz (26,6° pour 5 m/s², contre 106° à 5 Hz), FLL 10/5, DLL 0,25 Hz ; plateau glissé sans le tourner ; puis post-traitement PPK avant/arrière sur cette même session, pour comparer le moteur temps réel et le `rnx2rtkp` d'origine.
2. **Sessions de 1 à 2 h** à ciel dégagé, avec plan de masse, pour estimer le taux de faux fix par heure.
3. **Une seule antenne multibande**, qui supprimerait l'offset L1/L2 et couvrirait E5b, E6 et B3.
4. **Portage FPGA/ARM.** Le cœur tourne aujourd'hui sur PC ou téléphone. Un portage embarqué (prétraitement sur FPGA, PVT/RTK sur ARM) n'a pas été commencé ; aucune mesure n'existe.
5. **Points restés ouverts dans le code** (détail en annexe A) :
   - protection du fichier d'aide à l'acquisition (2.3) ;
   - valeurs par défaut des boucles et de la garde de démarrage ;
   - préférer E5b-Q à E5b-I (2.8) ;
   - EKF statique et contrôle de pente de Hatch, à mesurer en direct (2.14) ;
   - seconde résistance CC de 5,1 kΩ à souder (carte USB-C) ;
   - condensateur C6 de la PLL du synthétiseur à 4,7 nF, à valider en mesure (1.4).
6. **Mesurer la cause de la dérive code - porteuse** (2.16) : spectre autour de chaque satellite, modulation lente de l'amplitude P, retrait de G13 puis suivi de G23, même test en L2.

---

## Annexe A. Points ouverts et contradictions

Règle suivie : quand la spécification, les tests et le code se contredisent, on ne corrige pas silencieusement un côté. On écrit l'écart et on demande lequel fait foi. Le code est la référence pour l'état courant.

| # | Écart | Détail | Décision attendue |
|---|---|---|---|
| 1 | Valeurs par défaut des boucles | INTENT : `SettingsStore.kt:41-48` garde par défaut **PLL 20 / FLL 20-10 / DLL 0,5 Hz** ; les mesures recommandent **DLL 0,25 Hz et PLL 10 Hz** (DLL 0,25 : bruit rapide -31 %, 84 % de fix, `rtk_loops_1028/RESULTATS.md`). Les sessions du 28/10 ont été réglées à la main. | L'auteur tranche la valeur livrée |
| 2 | Garde de démarrage | Défaut du code : `rtkFixGuardSec = 60.0`. Mesure du 28/10 : avec `minnb` = 8, 0 faux fix sur deux démarrages avec la garde coupée (`rtk_pll5_1028/RESULTATS.md`). La garde est donc inutile et retarde le premier fix de 60 s. | Mettre 0 par défaut ? |
| 3 | Notes anciennes | `RESULTATS_tdcp.md:12` dit « Défaut : DÉSACTIVÉ... pas encore appelé par l'UI », mais le code active le TDCP (`rtkTdcp = true`, `SettingsStore.kt:97`). `RESULTATS_methodes_articles.md:5` dit « rtk_engine.c intact », mais `rtk_engine.c` utilise aujourd'hui `g_rtkext`. Ces notes décrivent des états antérieurs (22/10) ; **le code est la référence**. | Mettre les notes à jour |
| 4 | Commentaire CMake | `CMakeLists.txt:67` dit « the app only sets N2 (C/N0 weighting) » ; le code règle aussi `g_rtkext.minnb` (défaut 8, actif) et N2 est désactivé par défaut (`SettingsStore.kt:101`). | Corriger le commentaire |
| 5 | Rejeux avant le 28/10 | Le harnais lisait l'option RINEX en `argv[12]` au lieu de `argv[11]` (`rtk_replay.c:33`) : **tous les rejeux antérieurs au 28/10 ont ignoré la chaîne d'options RINEX** (sélection des signaux). Les résultats des 22-27/10 (2.1, 2.2, 2.5) ont été obtenus sans cette sélection et sont à relancer (`RESULTATS_E5b_B2.md` §2 et §4.4). | Relancer les rejeux |
| 6 | Cœur non autonome | Le cœur modifié ne compile plus seul : `sdr_pvt.c` inclut `hatch_smooth.h` et `ekf_pvt.h` sans garde, et `sdr_rcv_setopt()` référence `hatch_slip_check` (défini dans `hatch_smooth.c`). Un build `pocket_trk` d'origine échouerait sans ces fichiers (3.11). | Ajouter des gardes si le cœur doit rester autonome |
| 7 | Travail non commité | Au 28/10, `git diff --stat HEAD` donne 4 fichiers, +445/-41 pour le filtre FI, le choix IFLC, Hatch, l'EKF, `sol_pnt` et les extensions `rtkpos.c`/`rtkext.h` (3.10). Les fichiers Kotlin de la section 5 sont aussi non commités, et les outils `tools/*.py` sont non suivis par git. | Commiter, après relecture |

Autres points ouverts, relevés dans les documents annexes :

- **Fichier d'aide à l'acquisition** : aucune protection n'est implémentée (ne pas sauvegarder un fix avec moins de 6 satellites ou |dérive| > 0,5 ppm ; abandonner l'aide si plusieurs satellites aidés décrochent) (2.3).
- **Hatch et EKF** : EKF statique et contrôle de pente sont désactivés par défaut et pas encore mesurés en direct (2.14). Avec l'EKF actif, `pvt->sol` devient la position EKF alors que le RTK reçoit `sol_pnt` : les deux sorties peuvent différer (3.11).
- **IFLC** : avec tous les satellites bi-fréquence, la solution publiée (NMEA, `last_rr`) est une solution sans ionosphère. Sa précision dépend de la calibration du retard des filtres FI (3.4) : le commentaire du code cite 28 m de biais sans correction (3.11).
- **TGD de B2b** : `ELISESDR_TGD_FREQ` ne traite pas BeiDou B2b (`CODE_L7D`), qui reçoit donc le TGD de B1 (R2, 4.3).
- **État statique partagé** : `isb_gal_hold` est partagé entre le PVT Pocket SDR et le SPP rover de `rtkpos()`, deux appelants de `pntpos()` (R1, 4.3).
- **RTKLIB avec `ELISESDR_RTK_EXT`** : `resamb_ext()` remplace toujours `resamb_LAMBDA()`. Les traces de niveau 3 et 4 (« resamb : validation ok », N(1)/N(2)) disparaissent. Le `getenv("RTK_RESDUMP")` est évalué à chaque époque, sans effet sans la variable.
- **Harnais de rejeu** : `elmin` est fixé à 15° dans le harnais, alors que l'application utilise le masque réglé (`rtk_replay.c:46`).
- **Sauvegarde de la table L2** : la table proposée par défaut est obsolète (les décalages changent d'un jour à l'autre) ; elle n'est utilisée que si l'offset d'antenne est nul (5.6).
- **KDoc mal placé** : `confFbw` a été insérée entre le KDoc de `confLo` et `confLo` (5.1). Défaut de documentation seulement.
- **Schéma KiCad** : le schéma court-circuite C1 par L1 alors que le PCB est correct (1.4).
- **Équivalence « tout à 0 = stock »** : reprise de `RESULTATS_N1_N2.md` §5 et `RESULTATS_widelane.md` (md5 tronqué `5331…`, 48 combinaisons, 0 différence), pas ré-exécutée pour ce rapport.

---

## Annexe B. Fichiers annexes

Les trois documents de travail restent inchangés dans `docs/rapport_modifications/` :

| Fichier | Contenu | Repris dans |
|---|---|---|
| `01_pocketsdr_modifications.md` | modifications du cœur Pocket SDR, avec AVANT/APRÈS | sections 1 et 3 |
| `02_rtklib_modifications.md` | modifications de RTKLIB et code RTK propre | sections 1 et 4 |
| `03_algorithmes_resultats.md` | problèmes, algorithmes, résultats, code applicatif, articles | sections 1, 2, 5, 6, 7, 8 |

Le présent rapport regroupe leurs contenus, sans répéter les passages communs (références amont, comptes de diff, conventions). Les blocs de résultat finaux (RESULT/VERIFIED) des annexes 01 et 02 ne sont pas repris. Les blocs de code de 3.7 (ISB, TGD) existent aussi en 4.3 (R1, R2) parce que chacun des deux documents d'origine les contient.

---

## Sources et affirmations non vérifiées

### Sources utilisées

Les trois annexes ci-dessus, et à travers elles :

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

### Affirmations non vérifiées

- Le chiffre « 1 % de fix » du test PPK du 28/10 (8.1) vient de l'auteur ; aucun fichier de résultats ne le porte dans les annexes.
- Les valeurs commerciales du tableau 6.3 (smartphone, module F9P, géodésique) sont des ordres de grandeur non vérifiés dans ce dépôt.
- Le DOI de l'article #19 est marqué « non vérifié » dans la note d'origine.
- Les gains issus de commentaires de code (95 ns de biais, 25,9 -> 5,9 m pour Hatch, -29 / -40 % de faux fix) sont repris des notes, non re-mesurés pour ce rapport.
- Les mesures marquées [J aaaa-mm-jj] viennent du journal de session et n'ont pas de fichier de résultats ; il faudrait les verser dans un fichier si elles servent de preuve.
- Aucun build ni aucune session RTK n'a été relancé pour assembler ce rapport.
