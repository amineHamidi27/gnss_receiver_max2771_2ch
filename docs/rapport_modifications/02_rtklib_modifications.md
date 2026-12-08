# 02 - Modifications de RTKLIB et code RTK propre à EliseSDR

Ce document recense tout ce qui, dans l'application Android EliseSDR, diffère de RTKLIB de T. Takasu, ainsi que le code RTK écrit pour le projet (`rtk_engine.c`, `slip_tdcp.c/.h`, `rtkext.h`, harnais de rejeu). Chaque affirmation renvoie à un fichier et à une ligne, ou à la sortie d'un `diff` réellement exécuté le 28/10/2026.

Chemins abrégés :
- `APP` = `android_app/elisesdr-android/app/src/main/cpp/third_party/rtklib/src` (RTKLIB compilé dans l'app)
- `CPP` = `android_app/elisesdr-android/app/src/main/cpp`
- `TEST` = `android_app/elisesdr-android/app/src/test/native`

---

## 0. En bref

1. **Base : RTKLIB 2.4.3 b34 de T. Takasu (branche `rtklib_2.4.3`), dans sa variante « RTKLIB branch for Pocket SDR ».** Ce n'est pas rtklibexplorer/demo5. Aucun code demo5 n'est présent (preuves au §1.3).
2. L'écart total avec le RTKLIB d'origine b34 porte sur 15 fichiers (+1164/-154 lignes, sans les blancs). **La plus grande partie vient de Takasu lui-même** (branche Pocket SDR) : `rcvraw.c`, `rcv/ublox.c`, `rcv/septentrio.c`, `convrnx.c`, `ephemeris.c`, `rtcm3.c`, `rtkcmn.c`, `rtklib.h`, `stream.c`, `ppp.c`, `preceph.c`, `rinex.c`, plus 3 lignes de `pntpos.c`.
3. **EliseSDR n'a modifié que deux fichiers RTKLIB, `pntpos.c` et `rtkpos.c`, et en a ajouté un (`rtkext.h`)**, soit +420/-1 lignes par rapport au RTKLIB de Pocket SDR. Toutes les modifications sont sous `#ifdef ELISESDR_*`.
4. Le mapping BeiDou B2b `"7D"` de `rtcm3.c` **ne vient pas d'EliseSDR** : il est identique dans Pocket SDR (§4).
5. Ce que l'app active par défaut : contrainte ISB GPS-Galileo et TGD par fréquence (SPP, toujours compilées), `minnb=8` (garde « nombre minimal d'ambiguïtés »), détecteur TDCP, garde de démarrage de 60 s. La pondération C/N0 (N2) est compilée, mais son interrupteur est désactivé par défaut. M1a/M1b/M2/M3/N1/W1 ne servent que dans le harnais et ont été rejetés comme réglages par défaut.

### Tableau de synthèse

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
| - | `rtcm3.c` | `msm_sig_cmp[]` | « 7D » (B2b) : **modification Pocket SDR, pas EliseSDR** | - | §4 |

| # | Fichier propre | Rôle | Statut |
|---|---|---|---|
| P1 | `CPP/rtk_engine.c` (552 l.) | moteur RTK JNI : base RTCM3, remappage des slots rover, table `l2corr`, décalage d'antenne L2, garde de fix, TDCP, N2, minnb | utilisé par l'app |
| P2 | `CPP/slip_tdcp.c/.h` (209 + 38 l.) | détecteur de sauts de cycle par TDCP, mode consensus, ELMIN 5° | **ON** par défaut dans l'app (`rtkTdcp = true`) |
| P3 | `TEST/rtk_replay.c` + `build.sh` | harnais de rejeu RINEX, options `X_*`, correctif argv[11] | hors app |

---

## 1. Quelle RTKLIB ? (référence stock et verdict demo5)

### 1.1 Références téléchargées

| Rôle | Source | Version exacte |
|---|---|---|
| RTKLIB d'origine | `https://github.com/tomojitakasu/RTKLIB.git`, tag `v2.4.3-b34` (`git clone --depth 1 --branch v2.4.3-b34`) | commit `180043ee24b6d2b168f98b64be15f69d50046b1a`, « RTKLIB 2.4.3 b34 », 29/12/2020 |
| RTKLIB de Pocket SDR | `https://github.com/tomojitakasu/PocketSDR.git`, `lib/RTKLIB/src` | commit `03787da53c65a8eb291eec571b6412ec470aeb17` (08/08/2026) |
| Copie dans le dépôt | `third_party/PocketSDR-master/PocketSDR/lib/RTKLIB/src` | `diff -rq` contre le clone Pocket SDR ci-dessus : **aucune différence** |

Les dépôts téléchargés ont été traités comme des données : aucun script n'a été exécuté.

### 1.2 Preuves de la version

- `APP/rtklib.h:71` `#define VER_RTKLIB  "2.4.3"` et `APP/rtklib.h:73` `#define PATCH_LEVEL "b34"`. Le stock porte les mêmes valeurs aux lignes 60 et 62. Le décalage de 11 lignes vient de l'en-tête « branch for Pocket SDR ».
- `third_party/rtklib/readme.txt` : « RTKLIB branch for Pocket SDR, based on 2.4.3 b34. https://github.com/tomojitakasu/RTKLIB/tree/rtklib_2.4.3 ».
- En-têtes de fichiers, par exemple `APP/rtklib.h` : `branch for Pocket SDR / 2026/06/01 0.1 add almanac decoder functions` ; `APP/rcvraw.c` : `2024/04/03 0.1 delete receiver dependent functions ... 2026/06/01 0.3 add almanac decoder functions for GLO,GAL,BDS`.

### 1.3 Verdict demo5 : **NON, aucun code demo5**

Recherche des symboles propres à demo5 dans `APP` (hors commentaires) :

```
manage_amb_LAMBDA app=0   excsat app=0   prev_ratio2 app=0   arfilter app=0
rcvstds app=0             mindropsats app=0 (code)            minfixsats/minholdsats/varholdamb/gainholdamb : 0
```

`mindropsats` et « demo5 » n'apparaissent que dans des **commentaires** (`rtkext.h:20,26`, `rtkpos.c:1672`), qui décrivent N1 comme une réimplémentation « demo5-style ». `detslp_dop` est présent, mais il existe déjà dans le stock b34 (`stock rtkpos.c:671`). RESULTATS_N1_N2.md §1 le confirme : le code demo5 a été « lu en ligne » et N1 en reprend l'idée avec plusieurs écarts. Aucun fichier n'a été copié.

---

## 2. Statistiques de diff (commandes réellement exécutées)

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

Le détail des changements Pocket SDR relève du document 01 et n'est pas repris ici.

---

## 3. Changements EliseSDR dans RTKLIB (AVANT stock / APRÈS app)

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

### R1 - `pntpos.c` : contrainte ISB GPS-Galileo (`ELISESDR_ISB_CONSTRAINT`)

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

### R2 - `pntpos.c` : TGD selon la fréquence de la pseudo-distance (`ELISESDR_TGD_FREQ`)

- **Fonction** : `prange()`, branche mono-fréquence (`pntpos.c:149-178`).
- **But** : `update_sol()` de Pocket SDR place dans le slot 0 la première fréquence disponible, qui peut être L2/L5/E5/G2. Le stock applique toujours le TGD de L1. L'app le multiplie par (f_ref/f)² (GPS/QZS/GLO), choisit BGD E1E5a ou E1E5b selon la fréquence (GAL), et utilise TGD_B2I / TGD_B2ap (BDS, index `gettgd` 1 et 3), sans correction pour B3I (référence). Quand le slot contient bien la fréquence L1 (|f-fr| ≤ 1 kHz), le code d'origine s'exécute sans changement.
- **Statut** : **ON** (app et harnais).
- **Raison** : commentaire `pntpos.c:150-153` : « L2C needs gamma*TGD, not TGD (0.65*TGD, up to ~2 m, of error otherwise) ».
- Remarque : B2b (`CODE_L7D`) n'est pas traité dans le cas BDS et passe donc par le chemin stock (TGD B1). Voir UNCERTAIN.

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

### R3 - `rtkext.h` (nouveau fichier)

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

### R4 - `rtkpos.c` : en-tête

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

### R5 - `rtkpos.c` : `varerr()`, N2 (variance selon le C/N0)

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

### R6 à R9 - `rtkpos.c` : `resamb_ext()` remplace `resamb_LAMBDA()`

Quand `ELISESDR_RTK_EXT` est défini (cas de l'app), `relpos()` appelle **toujours** `resamb_ext()` (`rtkpos.c:1920-1924`). Si tous les champs valent 0, le résultat est identique à RTKLIB. Preuve dans RESULTATS_N1_N2.md §5 : sorties `RTK_SUMMARY` identiques, md5 `5331641e78962329e665a943c5fd720a`, pour une compilation sans extension et une compilation avec extension à zéro. Même chose dans RESULTATS_widelane.md (« Contrôle wl_mode=0 », 48 combinaisons, 0 différence).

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

### R10 - `rtkpos.c` : `relpos()`, M3 IGG-III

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

### R11 - `rtkpos.c` : export des résidus `RTK_RESDUMP`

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

### R12 - `rtkpos.c` : `relpos()`, C/N0 et MW de l'époque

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

### R13 - `rtkpos.c` : `rtkinit()`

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

---

## 4. Fichiers vérifiés et non modifiés par EliseSDR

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

---

## 5. Code RTK propre à EliseSDR (hors RTKLIB)

### P1 - `CPP/rtk_engine.c` : moteur RTK JNI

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

### P2 - `CPP/slip_tdcp.c` / `slip_tdcp.h` : détecteur de sauts de cycle TDCP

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

### P3 - Harnais de rejeu `TEST/rtk_replay.c` + `TEST/build.sh`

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

## 6. Contradictions relevées (non corrigées)

- `INTENT: CMakeLists.txt:67 dit « the app only sets N2 (C/N0 weighting) » / le code règle aussi g_rtkext.minnb (rtk_engine.c:210, défaut 8 actif, SettingsStore.kt:103) / et N2 est désactivé par défaut (SettingsStore.kt:101).` Le commentaire CMake semble antérieur au 27/10. Lequel fait foi ?
- `INTENT: RESULTATS_tdcp.md:12 dit « Défaut : DÉSACTIVÉ ... pas encore appelé par l'UI » / le code l'active par défaut (SettingsStore.kt:97 rtkTdcp = true, RtkEngine.kt:132).` Le document décrit probablement l'état du 22/10 ; le code est plus récent.
- `INTENT: RESULTATS_methodes_articles.md:5 dit « rtk_engine.c intact » / rtk_engine.c utilise aujourd'hui g_rtkext (rtk_engine.c:193-212).` Même explication probable (document antérieur).

---

```
RESULTAT:   EliseSDR est basé sur RTKLIB 2.4.3 b34 de Takasu (variante Pocket SDR, pas demo5) ; seuls pntpos.c (+62) et rtkpos.c (+359/-1) sont modifiés, et rtkext.h est ajouté ; le reste de l'écart avec le stock vient de Pocket SDR.
VERIFIE:    git clone v2.4.3-b34 -> commit 180043ee ; diff -ru -w stock APP | diffstat -> 29 files, +1164/-154 ;
            diff -ru -w PocketSDR(03787da)/lib/RTKLIB/src APP | diffstat -> pntpos.c 62, rtkpos.c 359, rtkext.h only ;
            grep des symboles demo5 -> 0 hors commentaires ; diff rtklib_wrap.c -> identique ;
            gcc -fsyntax-only (defines de l'app) pntpos.c, rtkpos.c, slip_tdcp.c -> OK.
SUPPOSE:    l'équivalence « tout à 0 = stock » est reprise de RESULTATS_N1_N2.md §5 et RESULTATS_widelane.md (md5/diff), pas réexécutée ici ;
            Pocket SDR @03787da = base réelle de l'import (le dépôt n'a pas d'historique d'import, 6 commits).
INCERTAIN:  isb_gal_hold est statique et partagé entre le PVT Pocket SDR et le SPP rover de rtkpos() (deux appelants de pntpos) ;
            TGD_FREQ ne traite pas BDS B2b (CODE_L7D) -> TGD B1 appliqué ;
            avec ELISESDR_RTK_EXT, resamb_ext remplace toujours resamb_LAMBDA : les traces niveau 3/4 « resamb : validation ok » et N(1)/N(2) disparaissent,
            et getenv("RTK_RESDUMP") est évalué à chaque époque ; les rejeux antérieurs au 28/10 ignoraient l'option RINEX (argv[12]).
```
