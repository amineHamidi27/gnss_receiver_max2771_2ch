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

// Locked channels, one per line, tab separated:
//   sat sig prn rfch cn0 doppler lock_s tow_valid el_deg az_deg used
JNIEXPORT jstring JNICALL JNI_FN(nativeGetChannels)(JNIEnv *env, jclass cls)
{
    size_t size = 1 << 18, len = 0;
    char *buff = (char *)malloc(size);
    buff[0] = '\0';

    pthread_mutex_lock(&g_mtx);
    if (g_rcv && g_rcv->state) {
        sdr_pvt_t *pvt = g_rcv->pvt;
        for (int i = 0; i < g_rcv->nch && len + 256 < size; i++) {
            sdr_ch_t *ch = g_rcv->th[i]->ch;
            if (ch->state != SDR_STATE_LOCK) continue;
            double el = -1.0, az = 0.0;
            int used = 0, sat = satid2no(ch->sat);
            if (sat > 0 && pvt) {
                sdr_mutex_lock(&pvt->mtx);
                el = pvt->ssat[sat-1].azel[1] * R2D;
                az = pvt->ssat[sat-1].azel[0] * R2D;
                used = pvt->ssat[sat-1].vs;
                sdr_mutex_unlock(&pvt->mtx);
                if (az < 0.0) az += 360.0;
            }
            len += snprintf(buff + len, size - len,
                "%s\t%s\t%d\t%d\t%.1f\t%.1f\t%.1f\t%d\t%.1f\t%.1f\t%d\n",
                *ch->sat ? ch->sat : "???", ch->sig, ch->prn, ch->rf_ch + 1,
                ch->cn0, ch->fd, ch->lock * ch->T, ch->tow_v, el, az, used);
        }
    }
    pthread_mutex_unlock(&g_mtx);

    jstring s = (*env)->NewStringUTF(env, buff);
    free(buff);
    return s;
}

// PVT solution, tab separated:
//   time(GPST) lat_deg lon_deg height_m nsat_used nsat stat
// stat: RTKLIB solution quality (0: none, 1: fix, 2: float, 5: single, ...)
JNIEXPORT jstring JNICALL JNI_FN(nativeGetPvt)(JNIEnv *env, jclass cls)
{
    char buff[256] = "";

    pthread_mutex_lock(&g_mtx);
    if (g_rcv && g_rcv->state && g_rcv->pvt) {
        sdr_pvt_t *pvt = g_rcv->pvt;
        char tstr[64] = "";
        double pos[3] = {0};
        int stat = 0, ns = 0;
        sdr_mutex_lock(&pvt->mtx);
        if (norm(pvt->sol->rr, 3) > 1e-6) {
            time2str(pvt->sol->time, tstr, 3);
            ecef2pos(pvt->sol->rr, pos);
            stat = pvt->sol->stat;
        } else {
            time2str(pvt->time, tstr, 3);
        }
        ns = pvt->sol->ns;
        int nsat = pvt->nsat;
        sdr_mutex_unlock(&pvt->mtx);
        snprintf(buff, sizeof(buff), "%s\t%.9f\t%.9f\t%.3f\t%d\t%d\t%d", tstr,
            pos[0] * R2D, pos[1] * R2D, pos[2], ns, nsat, stat);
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
