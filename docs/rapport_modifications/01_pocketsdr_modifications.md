# Modifications d'EliseSDR sur le cœur Pocket SDR

Ce document liste toutes les modifications qu'EliseSDR (application Android et Linux de bureau) a apportées
au cœur Pocket SDR de Tomoji Takasu, ainsi qu'à la branche RTKLIB livrée avec Pocket SDR (`lib/RTKLIB`).
Les extraits de code sont copiés des fichiers. AVANT désigne la version d'origine (stock), APRÈS la copie de l'application.

## 1. Référence d'origine (stock)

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

## 2. Méthode et statistiques du diff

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

RTKLIB (`lib/RTKLIB/src` du stock comparé à `third_party/rtklib/src` de l'app) :

```
 pntpos.c |   62 ++++++++++
 rtkext.h |   48 ++++++++      (fichier ajouté)
 rtkpos.c |  359 ++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++-
 3 files changed, 468 insertions(+), 1 deletion(-)
```

`rtklib_wrap.c` est identique au `lib/build/rtklib_wrap.c` du stock.

## 3. Tableau récapitulatif

Type : **P** = portage (build, Android, USB), **I** = interface app/JNI (hooks, options), **A** = algorithmique.
« Garde » indique si le code est compilé seulement avec `ANDROID`/`ELISESDR_HOOKS` (ou une autre macro), ou toujours.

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

---

## 4. Portage Android (portage seul, aucun effet sur l'algorithme)

### 4.1 Ouverture USB par descripteur de fichier Android — `sdr_usb.c`, `pocket_sdr.h`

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

---

## 5. Interface application / JNI (hooks et options)

### 5.1 Hook IF par bloc — `sdr_rcv.c`, `write_buff()`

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

### 5.2 Hook par époque PVT et solution pntpos séparée — `sdr_pvt.c`, `pocket_sdr.h`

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
d'échec de pntpos (voir §8.3).

### 5.3 Nouvelles options — `sdr_rcv.c`, `sdr_rcv_setopt()`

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

---

## 6. Calibration matériel — retard de groupe du filtre IF du MAX2771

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

---

## 7. Poursuite — limitation de la bande des boucles FLL/PLL (`LOOP_BT_MAX`)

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

---

## 8. PVT

### 8.1 Initialisation de l'époque avec GLONASS seul — `sdr_pvt.c`, `init_epoch()`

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

### 8.2 Satellites suivis seulement en L2/L5 — `sdr_pvt.c`, `update_sol()`

Garde `ANDROID||ELISESDR_HOOKS`. Commit `c40e603`.

**Raison** (commentaire app) : « a satellite tracked only on L2/L5 (e.g. GLONASS G2 or GPS L2C on a low-band RF channel) has
no L1 pseudorange; use its first available frequency in the L1 slot, with its signal code so that RTKLIB takes the right
carrier frequency … Without this, the low band alone gave no position. » Sans le correctif TGD de RTKLIB (#13, §9.1),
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

### 8.3 Positionnement ponctuel bi-fréquence sans iono (IFLC), sinon Klobuchar — `sdr_pvt.c`, `update_sol()`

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

### 8.4 Lissage de Hatch — `sdr_pvt.c`, `smooth_obs()` (+ `hatch_smooth.c`, fichier de l'app)

Code non gardé, mais **désactivé par défaut** (`double sdr_smooth = 0.0;`). Le test de pente, lui, est réglé par
`int hatch_slip_check = 0;` (`hatch_smooth.c`) : « off by default until field-tested (reviewer 2026-10-21: false alarms
possible on weak signals) ». Modification non commitée.

**Raison** (en-tête de `hatch_smooth.c`) : « Applied only to the copy of the observations given to pntpos(): the raw
observations (log, RTCM, RTK) are not changed. … Test on the capture of 2026-10-12: 2D spread 25.9 m -> 5.9 m (own
solver, 100 s) ». Le bruit de code y est désigné comme le point faible (`data/ppp/RESULTATS_ppp.md:86`).

AVANT (stock) : aucune fonction de lissage. `pntpos()` est appelé directement sur `obs` (extrait du §8.3).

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

### 8.5 EKF statique après pntpos — `sdr_pvt.c`, `update_sol()` (+ `ekf_pvt.c`, fichier de l'app)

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

---

## 9. RTKLIB livrée avec Pocket SDR (`lib/RTKLIB`)

### 9.1 TGD rapporté à la fréquence réelle — `pntpos.c`, `prange()` (`ELISESDR_TGD_FREQ`)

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

### 9.2 Contrainte douce sur le décalage d'horloge GPS-Galileo — `pntpos.c`, `rescode()` / `estpos()` (`ELISESDR_ISB_CONSTRAINT`)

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

### 9.3 Extensions RTK optionnelles — `rtkpos.c` + `rtkext.h` (`ELISESDR_RTK_EXT`)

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

---

## 10. Fichiers ajoutés par l'application (hors cœur Pocket SDR)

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

## 11. Points vérifiés sans modification

Le diff ne montre **aucun** changement dans :
- les tables de signaux et de codes (`sdr_code.c`, `sdr_code_gal.c`), donc rien sur B2BI, E5BQ, etc. ;
- le décodage de navigation (`sdr_nav.c`), le FEC/LDPC, `sdr_func.c` (corrélateurs, NEON) ;
- la gestion des canaux RF (`sdr_conf.c`, `sdr_dev.c`, `sdr_sdev.c`). `rf_ch` est seulement lu dans `gen_prng()` ;
- la DLL et l'espacement de corrélateur (`sp_corr`, option déjà présente dans le stock) ;
- le multi-antenne (`sdr_array.c`) et le serveur web (`sdr_web.c`).

Aucun fichier du cœur n'a été supprimé. Le portage ne touche ni au threading ni aux mutex du cœur.

## 12. Chronologie (git du dépôt EliseSDR)

`git log -- .../cpp/third_party/pocketsdr/src .../rtklib/src` et `git diff --stat HEAD` :

| Étape | Contenu |
|---|---|
| `4abe3b2` (2026-10-04), import | cœur 0.20 + USB Android (`sdr_usb.c`, `pocket_sdr.h`) |
| `c40e603` (2026-10-14) | `LOOP_BT_MAX`, époque GLONASS, case L1 multi-fréquence, hooks RTK/IFM, `pntpos.c` ISB + TGD |
| non commité (au 2026-10-28) | filtre IF (`fbw1/fbw2`), choix IFLC, Hatch, EKF, `sol_pnt`, extensions `rtkpos.c`/`rtkext.h` (`git diff --stat HEAD` : 4 fichiers, +445/-41) |

## 13. Remarques et risques

1. **Le cœur modifié ne compile plus seul.** `sdr_pvt.c` inclut `hatch_smooth.h` et `ekf_pvt.h` sans garde, et
   `sdr_rcv_setopt()` référence `hatch_slip_check`, défini dans `hatch_smooth.c`. Un build `pocket_trk` d'origine
   (Makefile du stock) échouerait sans ces deux fichiers.
2. **Changements algorithmiques toujours actifs**, même sans `ANDROID`/`ELISESDR_HOOKS` :
   - le choix IFLC/BRDC (§8.3) ;
   - la correction FBW (§6), inactive tant que `fbw1/fbw2 = -1`.
   Le lissage de Hatch est lui aussi non gardé, mais désactivé par défaut.
3. Depuis le §8.3, avec tous les satellites bi-fréquence, la solution publiée (NMEA, `last_rr`) est une solution IFLC.
   Sa précision dépend donc directement de la calibration du §6 : le commentaire cite 28 m de biais IFLC sans correction.
4. Avec l'EKF actif, `pvt->sol` devient la position EKF alors que le RTK reçoit `sol_pnt`. Les deux sorties peuvent
   donc différer.

---

```
RESULT:     5 fichiers du cœur Pocket SDR modifiés (+218/-8) et 3 fichiers RTKLIB (+468/-1, dont rtkext.h ajouté), 15 changements inventoriés avec AVANT/APRÈS.
VERIFIED:   diff -ru -w STOCK/src APP/pocketsdr/src | diffstat -> 5 files changed, 218 insertions(+), 8 deletions(-);
            diff -ruN -w STOCK/lib/RTKLIB/src APP/rtklib/src | diffstat -> 3 files changed, 468 insertions(+), 1 deletion(-);
            diff -rq -w STOCK/src third_party/PocketSDR-master/PocketSDR/src -> aucune différence.
ASSUMED:    le commit 03787da5 (fichier UPSTREAM_COMMIT) est bien la base de l'import ; le diff le confirme (seuls des ajouts EliseSDR).
UNCERTAIN:  les gains cités (95 ns, 25.9 -> 5.9 m, -29/-40 % de faux fix) sont repris des commentaires et des notes, pas re-mesurés ici ;
            aucun build n'a été lancé pour ce rapport.
```
