/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 * Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR
 */

//
//  PocketSDR Android - JNI bridge between Kotlin and the Pocket SDR core.
//
//  Kotlin side: com.hamidi.pocketsdr.core.NativeSdr
//
//  One receiver instance at a time. All accessors take the same mutex as
//  start/stop so the UI can poll safely while the receiver is being closed.
//
#include <jni.h>
#include <math.h>
#include <stdlib.h>
#include <pthread.h>
#include <unistd.h>
#include "pocket_sdr.h"
#ifdef ANDROID
#include <android/log.h>
#define LOG_TAG "PocketSDR"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#else
#define LOGI(...) (fprintf(stderr, __VA_ARGS__), fputc('\n', stderr))
#endif

#define JNI_FN(name) Java_com_hamidi_pocketsdr_core_NativeSdr_##name

static sdr_rcv_t *g_rcv = NULL;
static pthread_mutex_t g_mtx = PTHREAD_MUTEX_INITIALIZER;
static int g_init = 0;

// receiver access for the other JNI files (iridium_bursts.c): lock, then g_rcv (may be NULL)
sdr_rcv_t *jni_rcv_lock(void)
{
    pthread_mutex_lock(&g_mtx);
    return g_rcv;
}

void jni_rcv_unlock(void)
{
    pthread_mutex_unlock(&g_mtx);
}

// ---- stdout/stderr -> logcat ------------------------------------------------
// Pocket SDR reports errors with fprintf(stderr, ...). On Android stderr goes
// nowhere, so redirect it to logcat (tag "PocketSDR").
#ifdef ANDROID
static int g_pipe[2];

static void *log_thread(void *arg)
{
    char buff[1024];
    ssize_t n;
    FILE *fp = fdopen(g_pipe[0], "r");
    if (!fp) return NULL;
    while (fgets(buff, sizeof(buff), fp)) {
        n = (ssize_t)strlen(buff);
        if (n > 0 && buff[n-1] == '\n') buff[n-1] = '\0';
        __android_log_write(ANDROID_LOG_INFO, LOG_TAG, buff);
    }
    return NULL;
}

static void redirect_stdio(void)
{
    pthread_t th;
    setvbuf(stdout, NULL, _IOLBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    if (pipe(g_pipe) != 0) return;
    dup2(g_pipe[1], STDOUT_FILENO);
    dup2(g_pipe[1], STDERR_FILENO);
    if (pthread_create(&th, NULL, log_thread, NULL) == 0) {
        pthread_detach(th);
    }
}
#else
static void redirect_stdio(void) {}
#endif

// ---- helpers ----------------------------------------------------------------
typedef struct {
    int n;
    const char *sigs[SDR_MAX_NCH];
    int prns[SDR_MAX_NCH];
    jstring jstrs[SDR_MAX_NCH];
} sig_list_t;

static sig_list_t *sig_list_new(JNIEnv *env, jobjectArray jsigs, jintArray jprns)
{
    sig_list_t *s = (sig_list_t *)calloc(1, sizeof(sig_list_t));
    int n = (*env)->GetArrayLength(env, jsigs);
    if (n > SDR_MAX_NCH) n = SDR_MAX_NCH;
    jint *prns = (*env)->GetIntArrayElements(env, jprns, NULL);
    for (int i = 0; i < n; i++) {
        s->jstrs[i] = (jstring)(*env)->GetObjectArrayElement(env, jsigs, i);
        s->sigs[i] = (*env)->GetStringUTFChars(env, s->jstrs[i], NULL);
        s->prns[i] = prns[i];
    }
    (*env)->ReleaseIntArrayElements(env, jprns, prns, JNI_ABORT);
    s->n = n;
    return s;
}

static void sig_list_free(JNIEnv *env, sig_list_t *s)
{
    for (int i = 0; i < s->n; i++) {
        (*env)->ReleaseStringUTFChars(env, s->jstrs[i], s->sigs[i]);
        (*env)->DeleteLocalRef(env, s->jstrs[i]);
    }
    free(s);
}

typedef struct {
    int types[SDR_MAX_STR];
    const char *paths[SDR_MAX_STR];
    jstring jstrs[SDR_MAX_STR];
    int n;
} str_list_t;

static void str_list_get(JNIEnv *env, jintArray jtypes, jobjectArray jpaths,
    str_list_t *s)
{
    memset(s, 0, sizeof(*s));
    for (int i = 0; i < SDR_MAX_STR; i++) s->paths[i] = "";
    int n = (*env)->GetArrayLength(env, jtypes);
    if (n > SDR_MAX_STR) n = SDR_MAX_STR;
    jint *types = (*env)->GetIntArrayElements(env, jtypes, NULL);
    for (int i = 0; i < n; i++) {
        s->types[i] = types[i];
        s->jstrs[i] = (jstring)(*env)->GetObjectArrayElement(env, jpaths, i);
        s->paths[i] = (*env)->GetStringUTFChars(env, s->jstrs[i], NULL);
    }
    (*env)->ReleaseIntArrayElements(env, jtypes, types, JNI_ABORT);
    s->n = n;
}

static void str_list_release(JNIEnv *env, str_list_t *s)
{
    for (int i = 0; i < s->n; i++) {
        (*env)->ReleaseStringUTFChars(env, s->jstrs[i], s->paths[i]);
        (*env)->DeleteLocalRef(env, s->jstrs[i]);
    }
}

// ---- lifecycle --------------------------------------------------------------
JNIEXPORT void JNICALL JNI_FN(nativeInit)(JNIEnv *env, jclass cls,
    jstring jwisdom)
{
    pthread_mutex_lock(&g_mtx);
    if (!g_init) {
        redirect_stdio();
        g_init = 1;
    }
    const char *wisdom = (*env)->GetStringUTFChars(env, jwisdom, NULL);
    sdr_func_init(wisdom);
    (*env)->ReleaseStringUTFChars(env, jwisdom, wisdom);
    pthread_mutex_unlock(&g_mtx);
}

JNIEXPORT jstring JNICALL JNI_FN(nativeGetVersion)(JNIEnv *env, jclass cls)
{
    return (*env)->NewStringUTF(env, sdr_get_ver());
}

JNIEXPORT void JNICALL JNI_FN(nativeSetOption)(JNIEnv *env, jclass cls,
    jstring jkey, jdouble value)
{
    const char *key = (*env)->GetStringUTFChars(env, jkey, NULL);
    sdr_rcv_setopt(key, value);
    (*env)->ReleaseStringUTFChars(env, jkey, key);
}

// Start the receiver on the USB front-end. fd comes from
// UsbDeviceConnection.getFileDescriptor(); the Kotlin side keeps the
// connection open for the whole session.
JNIEXPORT jboolean JNICALL JNI_FN(nativeStartDevice)(JNIEnv *env, jclass cls,
    jint fd, jobjectArray jsigs, jintArray jprns, jstring jconf,
    jintArray jtypes, jobjectArray jpaths, jstring jopt)
{
    pthread_mutex_lock(&g_mtx);
    if (g_rcv) {
        pthread_mutex_unlock(&g_mtx);
        return JNI_FALSE;
    }
    sig_list_t *sl = sig_list_new(env, jsigs, jprns);
    str_list_t st;
    str_list_get(env, jtypes, jpaths, &st);
    const char *conf = (*env)->GetStringUTFChars(env, jconf, NULL);
    const char *opt = (*env)->GetStringUTFChars(env, jopt, NULL);

#ifdef ANDROID
    sdr_usb_set_android_fd(fd);
#endif
    LOGI("start device: fd=%d nsig=%d conf=%s opt=%s", fd, sl->n, conf, opt);
    g_rcv = sdr_rcv_open_dev(sl->sigs, sl->prns, sl->n, -1, -1, conf,
        st.types, st.paths, opt);
    if (!g_rcv) LOGI("sdr_rcv_open_dev failed (see messages above)");

    (*env)->ReleaseStringUTFChars(env, jconf, conf);
    (*env)->ReleaseStringUTFChars(env, jopt, opt);
    str_list_release(env, &st);
    sig_list_free(env, sl);
    jboolean ok = g_rcv ? JNI_TRUE : JNI_FALSE;
    pthread_mutex_unlock(&g_mtx);
    return ok;
}

// Start the receiver on a recorded IF data file (replay / post-processing).
JNIEXPORT jboolean JNICALL JNI_FN(nativeStartFile)(JNIEnv *env, jclass cls,
    jstring jfile, jobjectArray jsigs, jintArray jprns, jint fmt, jdouble fs,
    jdoubleArray jfo, jintArray jiq, jintArray jbits, jdouble toff,
    jdouble tscale, jintArray jtypes, jobjectArray jpaths, jstring jopt)
{
    double fo[SDR_MAX_RFCH] = {0};
    int IQ[SDR_MAX_RFCH] = {2, 2, 2, 2, 2, 2, 2, 2};
    int bits[SDR_MAX_RFCH] = {2, 2, 2, 2, 2, 2, 2, 2};

    pthread_mutex_lock(&g_mtx);
    if (g_rcv) {
        pthread_mutex_unlock(&g_mtx);
        return JNI_FALSE;
    }
    int n = (*env)->GetArrayLength(env, jfo);
    jdouble *pfo = (*env)->GetDoubleArrayElements(env, jfo, NULL);
    for (int i = 0; i < n && i < SDR_MAX_RFCH; i++) fo[i] = pfo[i];
    (*env)->ReleaseDoubleArrayElements(env, jfo, pfo, JNI_ABORT);
    n = (*env)->GetArrayLength(env, jiq);
    jint *piq = (*env)->GetIntArrayElements(env, jiq, NULL);
    for (int i = 0; i < n && i < SDR_MAX_RFCH; i++) IQ[i] = piq[i];
    (*env)->ReleaseIntArrayElements(env, jiq, piq, JNI_ABORT);
    n = (*env)->GetArrayLength(env, jbits);
    jint *pb = (*env)->GetIntArrayElements(env, jbits, NULL);
    for (int i = 0; i < n && i < SDR_MAX_RFCH; i++) bits[i] = pb[i];
    (*env)->ReleaseIntArrayElements(env, jbits, pb, JNI_ABORT);

    sig_list_t *sl = sig_list_new(env, jsigs, jprns);
    str_list_t st;
    str_list_get(env, jtypes, jpaths, &st);
    const char *file = (*env)->GetStringUTFChars(env, jfile, NULL);
    const char *opt = (*env)->GetStringUTFChars(env, jopt, NULL);

    LOGI("start file: %s fmt=%d fs=%.0f nsig=%d", file, fmt, fs, sl->n);
    g_rcv = sdr_rcv_open_file(sl->sigs, sl->prns, sl->n, fmt, fs, fo, IQ,
        bits, toff, tscale, file, st.types, st.paths, opt);
    if (!g_rcv) LOGI("sdr_rcv_open_file failed");

    (*env)->ReleaseStringUTFChars(env, jfile, file);
    (*env)->ReleaseStringUTFChars(env, jopt, opt);
    str_list_release(env, &st);
    sig_list_free(env, sl);
    jboolean ok = g_rcv ? JNI_TRUE : JNI_FALSE;
    pthread_mutex_unlock(&g_mtx);
    return ok;
}

JNIEXPORT void JNICALL JNI_FN(nativeStop)(JNIEnv *env, jclass cls)
{
    pthread_mutex_lock(&g_mtx);
    if (g_rcv) {
        sdr_rcv_close(g_rcv);
        g_rcv = NULL;
        LOGI("receiver stopped");
    }
#ifdef ANDROID
    sdr_usb_set_android_fd(-1);
#endif
    pthread_mutex_unlock(&g_mtx);
}

// 0: stopped, 1: running, 2: finished (file replay reached end)
JNIEXPORT jint JNICALL JNI_FN(nativeGetState)(JNIEnv *env, jclass cls)
{
    pthread_mutex_lock(&g_mtx);
    int state = !g_rcv ? 0 : g_rcv->state ? 1 : 2;
    pthread_mutex_unlock(&g_mtx);
    return state;
}

// ---- status -----------------------------------------------------------------
// Receiver/RF status:
//   [0] nrfch [1] fs (sps) [2] IF data rate (MB/s) [3] buffer use (%)
//   [4] total data (MB) [5] nch [6] locked ch [7..7+nrfch-1] LO freqs (Hz)
//   [7+nrfch..7+2*nrfch-1] sampling types (1: I, 2: IQ)
JNIEXPORT jdoubleArray JNICALL JNI_FN(nativeGetRfInfo)(JNIEnv *env, jclass cls)
{
    double v[7 + 2 * SDR_MAX_RFCH] = {0};
    int n = 7;

    pthread_mutex_lock(&g_mtx);
    if (g_rcv && g_rcv->state) {
        int nlock = 0;
        for (int i = 0; i < g_rcv->nch; i++) {
            if (g_rcv->th[i]->ch->state == SDR_STATE_LOCK) nlock++;
        }
        v[0] = g_rcv->nrfch;
        v[1] = g_rcv->fs;
        v[2] = g_rcv->stats.rate;
        v[3] = g_rcv->stats.buff_use;
        v[4] = g_rcv->stats.sum;
        v[5] = g_rcv->nch;
        v[6] = nlock;
        for (int i = 0; i < g_rcv->nrfch && i < SDR_MAX_RFCH; i++) {
            v[n++] = g_rcv->rfch[i].fo;
        }
        for (int i = 0; i < g_rcv->nrfch && i < SDR_MAX_RFCH; i++) {
            v[n++] = g_rcv->rfch[i].IQ;
        }
    }
    pthread_mutex_unlock(&g_mtx);

    jdoubleArray arr = (*env)->NewDoubleArray(env, n);
    (*env)->SetDoubleArrayRegion(env, arr, 0, n, v);
    return arr;
}

// ---- display-only dual-frequency ionosphere estimate -----------------------------------
// Called once per PVT epoch from sdr_pvt_epoch_hook() (rtk_engine.c), with pvt->mtx held; read
// by nativeGetChannels under the same mutex. It only reads obs/nav: no effect on any solution.
// Per satellite: I1 = (P2 - P1) / (gamma - 1), gamma = (f1/f2)^2 (RTKLIB sat2freq() of the code
// in slot 0 and slot 1). Averaged over ~120 s (cumulative mean until 120 s, then exponential,
// tau = 120 s, time-weighted). Reset when the satellite is missing for > 10 s or when the L1 or
// L2 lock restarts (LLI bit 0 of slot 0 or 1). Reported only after >= 30 s of data.
#define ION_TAU     120.0
#define ION_MIN_S   30.0
#define ION_GAP_S   10.0
#define ION_MAX_M   100.0   // single-epoch |I1| above this is a gross error (ms ambiguity): ignored
typedef struct { gtime_t t, t0; double mean, span; int on; } ion_t;   // span: averaging window (s)
static ion_t g_ion[MAXSAT];

void elise_iono_epoch(const obs_t *obs, const nav_t *nav)
{
    for (int i = 0; i < obs->n; i++) {
        const obsd_t *d = obs->data + i;
        if (d->sat <= 0 || d->sat > MAXSAT || d->P[0] <= 0.0 || d->P[1] <= 0.0) continue;
        ion_t *g = g_ion + d->sat - 1;
        double dt = g->on ? timediff(d->time, g->t) : 0.0;
        if (g->on && dt == 0.0) continue;                // already sampled this epoch
        if (g->on && (dt < 0.0 || dt > ION_GAP_S)) g->on = 0;   // satellite was missing
        if ((d->LLI[0] | d->LLI[1]) & 1) { g->on = 0; continue; } // L1 or L2 lock restart
        double f1 = sat2freq(d->sat, d->code[0], nav), f2 = sat2freq(d->sat, d->code[1], nav);
        if (f1 <= 0.0 || f2 <= 0.0) continue;
        double gam = (f1 / f2) * (f1 / f2);
        if (fabs(gam - 1.0) < 0.1) continue;             // same band: no ionosphere information
        double x = (d->P[1] - d->P[0]) / (gam - 1.0);
        if (!isfinite(x) || fabs(x) > ION_MAX_M) continue;
        if (!g->on) { g->on = 1; g->mean = x; g->span = 0.0; g->t0 = d->time; }
        else {
            // window grows with the data (plain mean) up to tau, then it is exponential
            g->span = fmin(g->span + dt, ION_TAU);
            g->mean += (x - g->mean) * fmin(1.0, dt / (g->span + dt));
        }
        g->t = d->time;
    }
}

// L1 ionospheric delay (m) of a satellite, NaN if not available. pvt->mtx held.
static double iono_get(int sat, gtime_t now)
{
    const ion_t *g = g_ion + sat - 1;
    if (!g->on || timediff(g->t, g->t0) < ION_MIN_S || fabs(timediff(now, g->t)) > ION_GAP_S) return NAN;
    return g->mean;
}

// 1 if the PVT nav data holds a broadcast ephemeris of the satellite valid at time t
// (same windows as RTKLIB seleph(): GPS/QZS 2 h, GAL 4 h, BDS 6 h, GLO 30 min). pvt->mtx held.
static int eph_valid(const nav_t *nav, int sat, gtime_t t)
{
    int prn, sys = satsys(sat, &prn);
    if (!nav || !sys || t.time == 0) return 0;
    if (sys == SYS_GLO) {
        if (!nav->geph || prn < 1 || prn > MAXPRNGLO) return 0;
        const geph_t *e = nav->geph + prn - 1;
        return e->sat == sat && fabs(timediff(e->toe, t)) <= 1800.0;
    }
    double tmax = sys == SYS_GAL ? 14400.0 : sys == SYS_CMP ? 21600.0 : 7200.0;
    if (!nav->eph) return 0;
    for (int k = 0; k < 4; k++) {
        const eph_t *e = nav->eph + sat - 1 + MAXSAT * k;
        if (e->sat == sat && fabs(timediff(e->toe, t)) <= tmax) return 1;
    }
    return 0;
}

// Locked channels, one per line, tab separated (11 original fields, then 9 appended ones):
//   sat sig prn rfch cn0 doppler lock_s tow_valid el_deg az_deg used
//   pli ssync fsync rev nav_ok nav_err tow_s eph iono_m
// pli: carrier lock indicator cos(2*phi), -1..1 (1 = locked); ssync/fsync: 1 if bit(symbol)/frame
// sync; rev: code polarity; nav_ok/nav_err: decoded nav data counts; tow_s: TOW in s or NaN;
// eph: 1 if a valid broadcast ephemeris is held; iono_m: ~120 s mean L1 ionospheric delay (m)
// or NaN. Example:
//   G05\tL1CA\t5\t1\t43.2\t-1234.5\t85.0\t1\t52.3\t140.1\t1\t0.97\t1\t1\t0\t17\t0\t345612.000\t1\t4.3
//   E11\tE1B\t11\t1\t38.0\t812.0\t12.0\t0\t-1.0\t0.0\t0\t0.41\t0\t0\t0\t0\t0\tNaN\t0\tNaN
JNIEXPORT jstring JNICALL JNI_FN(nativeGetChannels)(JNIEnv *env, jclass cls)
{
    size_t size = 1 << 18, len = 0;
    char *buff = (char *)malloc(size);
    buff[0] = '\0';

    pthread_mutex_lock(&g_mtx);
    if (g_rcv && g_rcv->state) {
        sdr_pvt_t *pvt = g_rcv->pvt;
        for (int i = 0; i < g_rcv->nch && len + 384 < size; i++) {
            sdr_ch_t *ch = g_rcv->th[i]->ch;
            if (ch->state != SDR_STATE_LOCK) continue;
            double el = -1.0, az = 0.0, iono = NAN;
            int used = 0, eph = 0, sat = satid2no(ch->sat);
            if (sat > 0 && pvt) {
                sdr_mutex_lock(&pvt->mtx);
                el = pvt->ssat[sat-1].azel[1] * R2D;
                az = pvt->ssat[sat-1].azel[0] * R2D;
                used = pvt->ssat[sat-1].vs;
                eph = eph_valid(pvt->nav, sat, pvt->time);
                iono = iono_get(sat, pvt->time);
                sdr_mutex_unlock(&pvt->mtx);
                if (az < 0.0) az += 360.0;
            }
            sdr_nav_t *nv = ch->nav;
            double pli = ch->pli;
            if (!isfinite(pli)) pli = 0.0;
            char tows[32], ions[32];
            if (ch->tow_v > 0 && ch->tow >= 0) snprintf(tows, sizeof(tows), "%.3f", ch->tow * 1e-3);
            else strcpy(tows, "NaN");
            if (isfinite(iono)) snprintf(ions, sizeof(ions), "%.2f", iono);
            else strcpy(ions, "NaN");
            len += snprintf(buff + len, size - len,
                "%s\t%s\t%d\t%d\t%.1f\t%.1f\t%.1f\t%d\t%.1f\t%.1f\t%d"
                "\t%.2f\t%d\t%d\t%d\t%d\t%d\t%s\t%d\t%s\n",
                *ch->sat ? ch->sat : "???", ch->sig, ch->prn, ch->rf_ch + 1,
                ch->cn0, ch->fd, ch->lock * ch->T, ch->tow_v, el, az, used,
                pli, nv ? nv->ssync > 0 : 0, nv ? nv->fsync > 0 : 0, nv ? nv->rev : 0,
                nv ? nv->count[0] : 0, nv ? nv->count[1] : 0, tows, eph, ions);
        }
    }
    pthread_mutex_unlock(&g_mtx);

    jstring s = (*env)->NewStringUTF(env, buff);
    free(buff);
    return s;
}

// PVT solution, tab separated:
//   time(GPST) lat_deg lon_deg height_m nsat_used nsat stat vE vN vU
// stat: RTKLIB solution quality (0: none, 1: fix, 2: float, 5: single, ...)
// vE vN vU: receiver velocity (m/s, east/north/up) estimated from the Dopplers (RTKLIB estvel)
JNIEXPORT jstring JNICALL JNI_FN(nativeGetPvt)(JNIEnv *env, jclass cls)
{
    char buff[256] = "";

    pthread_mutex_lock(&g_mtx);
    if (g_rcv && g_rcv->state && g_rcv->pvt) {
        sdr_pvt_t *pvt = g_rcv->pvt;
        char tstr[64] = "";
        double pos[3] = {0}, enu[3] = {0};
        int stat = 0, ns = 0;
        sdr_mutex_lock(&pvt->mtx);
        if (norm(pvt->sol->rr, 3) > 1e-6) {
            time2str(pvt->sol->time, tstr, 3);
            ecef2pos(pvt->sol->rr, pos);
            ecef2enu(pos, pvt->sol->rr + 3, enu);
            stat = pvt->sol->stat;
        } else {
            time2str(pvt->time, tstr, 3);
        }
        ns = pvt->sol->ns;
        int nsat = pvt->nsat;
        sdr_mutex_unlock(&pvt->mtx);
        snprintf(buff, sizeof(buff), "%s\t%.9f\t%.9f\t%.3f\t%d\t%d\t%d\t%.3f\t%.3f\t%.3f", tstr,
            pos[0] * R2D, pos[1] * R2D, pos[2], ns, nsat, stat, enu[0], enu[1], enu[2]);
    }
    pthread_mutex_unlock(&g_mtx);
    return (*env)->NewStringUTF(env, buff);
}

// Power spectral density of RF channel ch (1..nrfch), N points (dB/Hz).
JNIEXPORT jfloatArray JNICALL JNI_FN(nativeGetPsd)(JNIEnv *env, jclass cls,
    jint ch, jint N)
{
    float *psd = (float *)calloc(N, sizeof(float));
    int n = 0;

    pthread_mutex_lock(&g_mtx);
    if (g_rcv && g_rcv->state) {
        double tave = N * 16.0 / g_rcv->fs; // average 16 FFT segments
        n = sdr_rcv_rfch_psd(g_rcv, ch, tave, N, psd);
    }
    pthread_mutex_unlock(&g_mtx);

    jfloatArray arr = (*env)->NewFloatArray(env, n);
    if (n > 0) (*env)->SetFloatArrayRegion(env, arr, 0, n, psd);
    free(psd);
    return arr;
}

// Sample histogram of RF channel ch: [nval, val[0..n-1], I[0..n-1], Q[0..n-1]]
JNIEXPORT jdoubleArray JNICALL JNI_FN(nativeGetHist)(JNIEnv *env, jclass cls,
    jint ch)
{
    int val[256] = {0};
    double h1[256] = {0}, h2[256] = {0}, out[1 + 3 * 256];
    int n = 0;

    pthread_mutex_lock(&g_mtx);
    if (g_rcv && g_rcv->state) {
        n = sdr_rcv_rfch_hist(g_rcv, ch, 0.01, val, h1, h2);
    }
    pthread_mutex_unlock(&g_mtx);

    out[0] = n;
    for (int i = 0; i < n; i++) {
        out[1 + i] = val[i];
        out[1 + n + i] = h1[i];
        out[1 + 2 * n + i] = h2[i];
    }
    jdoubleArray arr = (*env)->NewDoubleArray(env, 1 + 3 * n);
    (*env)->SetDoubleArrayRegion(env, arr, 0, 1 + 3 * n, out);
    return arr;
}

// RF channel gain (dB, 0: AGC). Only for the USB front-end.
JNIEXPORT jint JNICALL JNI_FN(nativeGetGain)(JNIEnv *env, jclass cls, jint ch)
{
    pthread_mutex_lock(&g_mtx);
    int gain = g_rcv ? sdr_rcv_get_gain(g_rcv, ch) : -1;
    pthread_mutex_unlock(&g_mtx);
    return gain;
}

JNIEXPORT jboolean JNICALL JNI_FN(nativeSetGain)(JNIEnv *env, jclass cls,
    jint ch, jint gain)
{
    pthread_mutex_lock(&g_mtx);
    int ok = g_rcv ? sdr_rcv_set_gain(g_rcv, ch, gain) : 0;
    pthread_mutex_unlock(&g_mtx);
    return ok ? JNI_TRUE : JNI_FALSE;
}

// ---- Iridium / wideband spectrogram -----------------------------------------
// Position of the last spectrogram in the IF stream (absolute sample index of row 0
// and samples per row), so that a burst seen on row r can be grabbed afterwards.
static int  g_spec_ch = 0;
static long g_spec_s0 = -1, g_spec_row = 0;

// Spectrogram of RF channel ch (1-based): nrow time rows x nfft frequency bins,
// dB, fftshifted (bin 0 = LO - fs/2). winMs of IF samples are read from the ring
// buffer, split into nfft-point Hann-windowed FFTs, grouped into nrow rows by
// max-hold. Returns rows*nfft floats (rows = len/nfft); empty if not running.
// Used by the Iridium page (waterfall + burst detection) and any wideband view.
JNIEXPORT jfloatArray JNICALL JNI_FN(nativeSpectrogram)(JNIEnv *env, jclass cls,
    jint ch, jint nfft, jint nrow, jdouble winMs)
{
    jfloatArray empty = (*env)->NewFloatArray(env, 0);
    if (nfft < 64 || nfft > 8192 || nrow < 1 || nrow > 1024) return empty;

    pthread_mutex_lock(&g_mtx);
    if (!g_rcv || !g_rcv->state || ch < 1 || ch > g_rcv->nrfch) {
        pthread_mutex_unlock(&g_mtx);
        return empty;
    }
    double fs = g_rcv->fs;
    sdr_buff_t *buff = g_rcv->buff[ch - 1];
    int bN = buff->N, iq = buff->IQ;
    long nsamp = (long)(fs * winMs * 1e-3);
    int frames = (int)(nsamp / nfft);
    if (frames < 1) frames = 1;
    if (frames > nrow * 256) frames = nrow * 256;      // cap work
    int fpr = frames / nrow; if (fpr < 1) fpr = 1;
    int rows = frames / fpr; if (rows > nrow) rows = nrow;

    sdr_mutex_lock(&g_rcv->mtx);
    int64_t ix = g_rcv->ix;
    sdr_mutex_unlock(&g_rcv->mtx);
    long s0 = ix * g_rcv->N - (long)frames * nfft;
    if (s0 < 0) { pthread_mutex_unlock(&g_mtx); return empty; }

    sdr_cpx_t *c1 = sdr_cpx_malloc(nfft), *c2 = sdr_cpx_malloc(nfft);
    float *win = (float *)malloc(sizeof(float) * nfft);
    float *row = (float *)malloc(sizeof(float) * nfft);
    float *out = (float *)malloc(sizeof(float) * (size_t)rows * nfft);
    if (!c1 || !c2 || !win || !row || !out) {
        sdr_cpx_free(c1); sdr_cpx_free(c2); free(win); free(row); free(out);
        pthread_mutex_unlock(&g_mtx);
        return empty;
    }
    for (int k = 0; k < nfft; k++) win[k] = 0.5f - 0.5f * cosf(2.0f * (float)M_PI * k / (nfft - 1));

    int half = nfft / 2, r = 0, inrow = 0;
    for (int k = 0; k < nfft; k++) row[k] = -1e9f;
    for (int f = 0; f < frames && r < rows; f++) {
        for (int k = 0; k < nfft; k++) {
            long s = s0 + (long)f * nfft + k;
            sdr_cpx8_t d = buff->data[(int)(s % bN)];
            c1[k][0] = (float)SDR_CPX8_I(d) * win[k];
            c1[k][1] = (iq == 2 ? (float)SDR_CPX8_Q(d) : 0.0f) * win[k];
        }
        if (!sdr_cpx_fft(c1, nfft, SDR_FFT_FORWARD, c2)) break;
        for (int k = 0; k < nfft; k++) {
            int j = (k + half) % nfft;                 // fftshift
            float p = c2[k][0] * c2[k][0] + c2[k][1] * c2[k][1];
            float db = 10.0f * log10f(p + 1e-9f);
            if (db > row[j]) row[j] = db;              // max-hold within the row
        }
        if (++inrow >= fpr) {
            for (int k = 0; k < nfft; k++) { out[(size_t)r * nfft + k] = row[k]; row[k] = -1e9f; }
            r++; inrow = 0;
        }
    }
    sdr_cpx_free(c1); sdr_cpx_free(c2); free(win); free(row);
    g_spec_ch = ch; g_spec_s0 = s0; g_spec_row = (long)fpr * nfft;
    pthread_mutex_unlock(&g_mtx);

    jfloatArray arr = (*env)->NewFloatArray(env, (jsize)r * nfft);
    (*env)->SetFloatArrayRegion(env, arr, 0, (jsize)r * nfft, out);
    free(out);
    return arr;
}

// ---- Continuous narrow-band downconverter (Inmarsat page) ---------------------
// Follows RF channel ch (1-based) sample by sample from the ring buffer: downmix by
// offsetHz (NCO), boxcar-decimate by D1 to ~960 kS/s, FIR low-pass (+-16 kHz) and
// decimate by DDC_D2 -> ~48 kS/s complex. Each nativeDdcRead() returns the samples
// produced since the previous call (interleaved I/Q floats), so the stream has no gaps
// unless the reader falls more than the ring buffer behind (then it restarts, g_ddc_gaps).
#define DDC_D2   20
#define DDC_NTAP 127
static int     g_ddc_ch = 0, g_ddc_d1 = 1;
static int64_t g_ddc_s = -1;                  // next IF sample index to read
static double  g_ddc_off = 0.0, g_ddc_rr = 1.0, g_ddc_ri = 0.0;   // NCO rotor
static float   g_ddc_h[DDC_NTAP], g_ddc_xr[DDC_NTAP], g_ddc_xi[DDC_NTAP];
static int     g_ddc_xk = 0, g_ddc_n2 = 0, g_ddc_gaps = 0;

JNIEXPORT jboolean JNICALL JNI_FN(nativeDdcStart)(JNIEnv *env, jclass cls,
    jint ch, jdouble offsetHz)
{
    pthread_mutex_lock(&g_mtx);
    if (!g_rcv || !g_rcv->state || ch < 1 || ch > g_rcv->nrfch) {
        pthread_mutex_unlock(&g_mtx); return JNI_FALSE;
    }
    double fs = g_rcv->fs;
    g_ddc_d1 = (int)floor(fs / (48000.0 * DDC_D2) + 0.5);
    if (g_ddc_d1 < 1) g_ddc_d1 = 1;
    double f1 = fs / g_ddc_d1, fc = 16e3 / f1;            // normalised cut-off
    double sum = 0.0;
    for (int k = 0; k < DDC_NTAP; k++) {                  // Hamming-windowed sinc
        double m = k - (DDC_NTAP - 1) / 2.0;
        double h = (m == 0.0) ? 2.0 * fc : sin(2.0 * M_PI * fc * m) / (M_PI * m);
        h *= 0.54 - 0.46 * cos(2.0 * M_PI * k / (DDC_NTAP - 1));
        g_ddc_h[k] = (float)h; sum += h;
    }
    for (int k = 0; k < DDC_NTAP; k++) { g_ddc_h[k] /= (float)sum; g_ddc_xr[k] = g_ddc_xi[k] = 0.0f; }
    sdr_mutex_lock(&g_rcv->mtx);
    g_ddc_s = g_rcv->ix * g_rcv->N;                       // start from now
    sdr_mutex_unlock(&g_rcv->mtx);
    g_ddc_ch = ch; g_ddc_off = offsetHz; g_ddc_rr = 1.0; g_ddc_ri = 0.0;
    g_ddc_xk = g_ddc_n2 = g_ddc_gaps = 0;
    pthread_mutex_unlock(&g_mtx);
    return JNI_TRUE;
}

JNIEXPORT void JNICALL JNI_FN(nativeDdcStop)(JNIEnv *env, jclass cls)
{
    pthread_mutex_lock(&g_mtx);
    g_ddc_ch = 0; g_ddc_s = -1;
    pthread_mutex_unlock(&g_mtx);
}

// output sample rate (Hz) of the downconverter, 0 if not started
JNIEXPORT jdouble JNICALL JNI_FN(nativeDdcRate)(JNIEnv *env, jclass cls)
{
    double r = (g_rcv && g_ddc_ch) ? g_rcv->fs / g_ddc_d1 / DDC_D2 : 0.0;
    return r;
}

JNIEXPORT jint JNICALL JNI_FN(nativeDdcGaps)(JNIEnv *env, jclass cls) { return g_ddc_gaps; }

JNIEXPORT jfloatArray JNICALL JNI_FN(nativeDdcRead)(JNIEnv *env, jclass cls)
{
    jfloatArray empty = (*env)->NewFloatArray(env, 0);
    pthread_mutex_lock(&g_mtx);
    int ch = g_ddc_ch;
    if (!g_rcv || !g_rcv->state || ch < 1 || ch > g_rcv->nrfch || g_ddc_s < 0) {
        pthread_mutex_unlock(&g_mtx); return empty;
    }
    double fs = g_rcv->fs;
    sdr_buff_t *buff = g_rcv->buff[ch - 1];
    int bN = buff->N, iq = buff->IQ, d1 = g_ddc_d1;
    sdr_mutex_lock(&g_rcv->mtx);
    int64_t s_end = g_rcv->ix * g_rcv->N;
    sdr_mutex_unlock(&g_rcv->mtx);
    if (s_end - g_ddc_s > (int64_t)bN - g_rcv->N) {       // fell behind: restart from now
        g_ddc_s = s_end; g_ddc_gaps++;
    }
    int64_t n = s_end - g_ddc_s;
    int64_t nmax = (int64_t)(fs * 2.0);                     // at most 2 s per call
    if (n > nmax) n = nmax;
    n -= n % d1;
    int nout_max = (int)(n / d1 / DDC_D2) + 2;
    float *out = (float *)malloc(sizeof(float) * 2 * nout_max);
    if (!out || n <= 0) { free(out); pthread_mutex_unlock(&g_mtx); return empty; }

    // NCO step exp(-j 2 pi off / fs), rotor renormalised every block
    double sr = cos(-2.0 * M_PI * g_ddc_off / fs), si = sin(-2.0 * M_PI * g_ddc_off / fs);
    double rr = g_ddc_rr, ri = g_ddc_ri;
    int o = 0;
    for (int64_t b = 0; b < n; b += d1) {
        double ar = 0.0, ai = 0.0;
        for (int k = 0; k < d1; k++) {
            sdr_cpx8_t d = buff->data[(int)((g_ddc_s + b + k) % bN)];
            double I = (double)SDR_CPX8_I(d), Q = (iq == 2 ? (double)SDR_CPX8_Q(d) : 0.0);
            ar += I * rr - Q * ri;
            ai += I * ri + Q * rr;
            double t = rr * sr - ri * si; ri = rr * si + ri * sr; rr = t;
        }
        double mag = sqrt(rr * rr + ri * ri); rr /= mag; ri /= mag;
        // stage 2: FIR history (circular) at fs/d1, output every DDC_D2 samples
        g_ddc_xr[g_ddc_xk] = (float)(ar / d1); g_ddc_xi[g_ddc_xk] = (float)(ai / d1);
        g_ddc_xk = (g_ddc_xk + 1) % DDC_NTAP;
        if (++g_ddc_n2 >= DDC_D2) {
            g_ddc_n2 = 0;
            float yr = 0.0f, yi = 0.0f;
            for (int k = 0; k < DDC_NTAP; k++) {
                int j = (g_ddc_xk + k) % DDC_NTAP;
                yr += g_ddc_h[k] * g_ddc_xr[j]; yi += g_ddc_h[k] * g_ddc_xi[j];
            }
            if (o < nout_max) { out[2 * o] = yr; out[2 * o + 1] = yi; o++; }
        }
    }
    g_ddc_s += n; g_ddc_rr = rr; g_ddc_ri = ri;
    pthread_mutex_unlock(&g_mtx);

    jfloatArray arr = (*env)->NewFloatArray(env, 2 * o);
    (*env)->SetFloatArrayRegion(env, arr, 0, 2 * o, out);
    free(out);
    return arr;
}

// ---- Iridium baseband grab --------------------------------------------------
// Downmix RF channel ch (1-based) by offsetHz, low-pass (boxcar) and decimate by
// `decim`, over durMs of IF starting preMs before row `row` of the last spectrogram
// of this channel (row < 0: the last durMs). Returns interleaved float I/Q at
// fs/decim, ready for DQPSK demodulation. Empty if the samples are no longer in the
// ring buffer. For the Iridium page (frame sync, public frames).
JNIEXPORT jfloatArray JNICALL JNI_FN(nativeIridiumGrab)(JNIEnv *env, jclass cls,
    jint ch, jdouble offsetHz, jdouble durMs, jint decim, jint row, jdouble preMs)
{
    jfloatArray empty = (*env)->NewFloatArray(env, 0);
    if (decim < 1 || decim > 4096) return empty;

    pthread_mutex_lock(&g_mtx);
    if (!g_rcv || !g_rcv->state || ch < 1 || ch > g_rcv->nrfch) {
        pthread_mutex_unlock(&g_mtx); return empty;
    }
    double fs = g_rcv->fs;
    sdr_buff_t *buff = g_rcv->buff[ch - 1];
    int bN = buff->N, iq = buff->IQ;
    long nsamp = (long)(fs * durMs * 1e-3);
    nsamp -= nsamp % decim;
    int nout = (int)(nsamp / decim);
    if (nout < 4 || nout > 200000) { pthread_mutex_unlock(&g_mtx); return empty; }

    sdr_mutex_lock(&g_rcv->mtx);
    int64_t ix = g_rcv->ix;
    sdr_mutex_unlock(&g_rcv->mtx);
    long s_end = ix * g_rcv->N;                // samples written so far
    long s0 = s_end - nsamp;
    if (row >= 0) {                             // burst of the last spectrogram
        if (ch != g_spec_ch || g_spec_s0 < 0) { pthread_mutex_unlock(&g_mtx); return empty; }
        s0 = g_spec_s0 + (long)row * g_spec_row - (long)(fs * preMs * 1e-3);
        if (s0 + nsamp > s_end) s0 = s_end - nsamp;           // not written yet: latest
    }
    if (s0 < 0 || s_end - s0 > bN - (long)g_rcv->N) {         // before start / overwritten
        pthread_mutex_unlock(&g_mtx); return empty;
    }

    float *out = (float *)malloc(sizeof(float) * 2 * nout);
    if (!out) { pthread_mutex_unlock(&g_mtx); return empty; }

    double w = -2.0 * M_PI * offsetHz / fs;   // downmix rotor
    int o = 0;
    if (decim % 8 == 0 && decim >= 16) {
        // Two stages, so that the other Iridium channels (41.7 kHz apart, often active) do not
        // fold onto the burst: boxcar /8 (nulls at multiples of fs/8), then a +-20 kHz FIR
        // low-pass and /(decim/8). A single boxcar /decim attenuated them by only ~14 dB.
        int d2 = decim / 8, n1 = (int)(nsamp / 8), nt = 8 * d2 + 1;     // FIR length ~ 8 outputs
        float *xr = (float *)malloc(sizeof(float) * n1), *xi = (float *)malloc(sizeof(float) * n1);
        float *h = (float *)malloc(sizeof(float) * nt);
        if (!xr || !xi || !h) { free(xr); free(xi); free(h); free(out); pthread_mutex_unlock(&g_mtx); return empty; }
        double sr = cos(w), si = sin(w), rr = cos(w * s0), ri = sin(w * s0);
        for (int m = 0; m < n1; m++) {
            double ar = 0.0, ai = 0.0;
            for (int k = 0; k < 8; k++) {
                long s = s0 + (long)m * 8 + k;
                sdr_cpx8_t d = buff->data[(int)(s % bN)];
                double I = (double)SDR_CPX8_I(d), Q = (iq == 2 ? (double)SDR_CPX8_Q(d) : 0.0);
                ar += I * rr - Q * ri; ai += I * ri + Q * rr;
                double t = rr * sr - ri * si; ri = rr * si + ri * sr; rr = t;
            }
            double mg = sqrt(rr * rr + ri * ri); rr /= mg; ri /= mg;
            xr[m] = (float)(ar / 8); xi[m] = (float)(ai / 8);
        }
        double fc = 20e3 / (fs / 8), sum = 0.0;                     // normalised cut-off
        for (int k = 0; k < nt; k++) {
            double q = k - (nt - 1) / 2.0;
            double v = (q == 0.0) ? 2.0 * fc : sin(2.0 * M_PI * fc * q) / (M_PI * q);
            v *= 0.54 - 0.46 * cos(2.0 * M_PI * k / (nt - 1)); h[k] = (float)v; sum += v;
        }
        for (int k = 0; k < nt; k++) h[k] /= (float)sum;
        for (int m = 0; m < nout; m++) {
            int c = m * d2 + d2 / 2;                                 // centre of output sample m
            float yr = 0.0f, yi = 0.0f;
            for (int k = 0; k < nt; k++) {
                int j = c + k - (nt - 1) / 2;
                if (j >= 0 && j < n1) { yr += h[k] * xr[j]; yi += h[k] * xi[j]; }
            }
            out[o++] = yr; out[o++] = yi;
        }
        free(xr); free(xi); free(h);
    } else for (int m = 0; m < nout; m++) {
        double ar = 0.0, ai = 0.0;
        for (int k = 0; k < decim; k++) {
            long s = s0 + (long)m * decim + k;
            sdr_cpx8_t d = buff->data[(int)(s % bN)];
            double I = (double)SDR_CPX8_I(d), Q = (iq == 2 ? (double)SDR_CPX8_Q(d) : 0.0);
            double ph = w * s, c = cos(ph), sn = sin(ph);
            ar += I * c - Q * sn;             // (I+jQ) * exp(j ph)
            ai += I * sn + Q * c;
        }
        out[o++] = (float)(ar / decim);
        out[o++] = (float)(ai / decim);
    }
    pthread_mutex_unlock(&g_mtx);

    jfloatArray arr = (*env)->NewFloatArray(env, 2 * nout);
    (*env)->SetFloatArrayRegion(env, arr, 0, 2 * nout, out);
    free(out);
    return arr;
}
