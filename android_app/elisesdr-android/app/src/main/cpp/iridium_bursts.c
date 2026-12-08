// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Continuous Iridium burst detector and extractor (the role of gr-iridium's burst tagger
// and downmix), on the IF ring buffer of one RF channel:
//  - every HOP (0.5 ms) the power spectrum of 2 x NFFT samples (bins of ~23 kHz) is compared
//    with a per-bin noise floor; active bins are grouped in frequency clusters and followed
//    in time as tracks; a track that ends with >= MIN_ACT active frames is a burst;
//  - each burst is extracted from the ring buffer: downmix to its coarse frequency, boxcar
//    to ~600 kS/s, centre refined on its spectrum (Welch), downmix of the residue, FIR
//    low-pass +-20 kHz and decimation to ~150 kS/s (6 samples / symbol at 25 kbaud);
//  - nativeIrdPoll() processes the IF written since the previous call and returns the bursts
//    with their absolute sample index, for the demodulator (Kotlin);
//  - two antennas (PDOA, nativeIrdSetPair): a second RF channel on the same LO is extracted on the
//    same samples with the same downmix, centre and filter as the detection channel, so that the
//    two outputs differ only by the antenna phase and noise (sum x1 conj(x2) gives the phase).

#ifndef IRD_NO_JNI
#include <jni.h>
#endif
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "pocket_sdr.h"


#define HOP_S      0.5e-3       // detection frame period (s)
#define BIN_HZ     23437.5      // target detection bin width (Hz)
#define THR        4.0f         // active bin: power > THR x floor (6 dB)
#define MIN_ACT    4            // min active frames of a burst (IAQ bursts last ~2.2 ms)
#define MAX_GAP    3            // frames without activity that end a track
#define MIN_DUR    1.5e-3       // burst duration limits (s)
#define MAX_DUR    40e-3
#define PRE_S      1.5e-3       // extracted before / after the burst (s)
#define POST_S     1.5e-3
#define FS1        600e3        // first decimation stage (S/s)
#define FS_OUT     150e3        // output rate (S/s)
#define NTAP       63           // stage 2 FIR
#define NWELCH     512          // FFT size of the centre refinement
#define MAX_TRACK  128
#define MAX_PEND   256
#define MAX_OUT    256
#define F_RA       1626.270833e6   // ring-alert channel: the only one used for PDOA (pair extraction)
#define PAIR_HZ    50e3            // Doppler span around it

typedef struct {
    double fsum, wsum;          // power-weighted bin centroid
    float snr;                  // peak SNR (linear)
    int64_t s_first, s_last;    // first / last active frame (sample index)
    int nact, gap;
} track_t;

typedef struct {
    double s0;                  // input sample index of output sample 0 (fractional)
    int n;                      // output samples
    double f, snr_db, dur;      // centre (Hz from LO), SNR (dB), duration (s)
    float *iq;                  // n complex samples
    float *iq2;                 // n complex samples of the pair channel (NULL without pair)
} burst_t;

typedef struct { int64_t s0, s1; double f, snr_db, dur; } pend_t;

static struct {
    int on, ch, ch2, nfft, hop, b0, b1, d1, d2;   // ch2: pair channel (0: none)
    double fs, lo;
    int64_t s;                  // next frame start (sample index)
    float *floor, *pw, *win;
    sdr_cpx_t *c1, *c2;
    int nfloor;                 // frames seen (floor learning)
    track_t tr[MAX_TRACK]; int ntr;
    pend_t pend[MAX_PEND]; int npend;
    burst_t out[MAX_OUT]; int nout;
    float h[NTAP];
    long frames, detected, extracted, dropped, gaps;
} D;

static void free_out(void)
{
    for (int i = 0; i < D.nout; i++) { free(D.out[i].iq); free(D.out[i].iq2); }
    D.nout = 0;
}

static void ird_free(void)
{
    free(D.floor); free(D.pw); free(D.win);
    sdr_cpx_free(D.c1); sdr_cpx_free(D.c2);
    free_out();
    D.floor = D.pw = D.win = NULL; D.c1 = D.c2 = NULL;
    D.on = 0;
}

// read sample s of the ring buffer as complex float
static inline void rd(const sdr_buff_t *b, int64_t s, float *re, float *im)
{
    sdr_cpx8_t d = b->data[(int)(s % b->N)];
    *re = (float)SDR_CPX8_I(d);
    *im = b->IQ == 2 ? (float)SDR_CPX8_Q(d) : 0.0f;
}

// ---- extraction ------------------------------------------------------------------------
// stage 1: downmix by f (block rotor: table over one boxcar block, phasor per block), boxcar /d1
static void stage1(const sdr_buff_t *buff, const pend_t *p, int n1, float *xr, float *xi)
{
    double fs = D.fs;
    int d1 = D.d1;
    float tr[d1], ti[d1];
    double w = -2.0 * M_PI * p->f / fs;
    for (int k = 0; k < d1; k++) { tr[k] = (float)cos(w * k); ti[k] = (float)sin(w * k); }
    double pr = 1.0, pi = 0.0;                     // same phase law on both channels of a pair
    double br = cos(w * d1), bi = sin(w * d1);
    for (int m = 0; m < n1; m++) {
        float ar = 0.0f, ai = 0.0f;
        int64_t s = p->s0 + (int64_t)m * d1;
        for (int k = 0; k < d1; k++) {
            float I, Q; rd(buff, s + k, &I, &Q);
            ar += I * tr[k] - Q * ti[k];
            ai += I * ti[k] + Q * tr[k];
        }
        xr[m] = (float)((ar * pr - ai * pi) / d1);
        xi[m] = (float)((ar * pi + ai * pr) / d1);
        double t = pr * br - pi * bi; pi = pr * bi + pi * br; pr = t;
        if ((m & 255) == 0) { double g = 1.0 / sqrt(pr * pr + pi * pi); pr *= g; pi *= g; }
    }
}

// stage 2: downmix by df, FIR +-20 kHz, decimation by d2 into iq (n complex); xr, xi are overwritten
static void stage2(float *xr, float *xi, int n1, double df, int n, float *iq)
{
    double fs1 = D.fs / D.d1;
    int d2 = D.d2;
    double w2 = -2.0 * M_PI * df / fs1, rr = 1.0, ri = 0.0, sr = cos(w2), si = sin(w2);
    for (int m = 0; m < n1; m++) {
        float a = xr[m], b = xi[m];
        xr[m] = (float)(a * rr - b * ri); xi[m] = (float)(a * ri + b * rr);
        double t = rr * sr - ri * si; ri = rr * si + ri * sr; rr = t;
    }
    for (int m = 0; m < n; m++) {
        float yr = 0.0f, yi = 0.0f;
        const float *pr2 = xr + m * d2, *pi2 = xi + m * d2;
        for (int k = 0; k < NTAP; k++) { yr += D.h[k] * pr2[k]; yi += D.h[k] * pi2[k]; }
        iq[2 * m] = yr; iq[2 * m + 1] = yi;
    }
}

// centre refinement: Welch spectrum (Hann), centroid of the power above the median, +-40 kHz
static double refine(const float *xr, const float *xi, int n1)
{
    double fs1 = D.fs / D.d1;
    float *ps = (float *)calloc(NWELCH, sizeof(float));
    float *srt = (float *)malloc(sizeof(float) * NWELCH);
    if (!ps || !srt) { free(ps); free(srt); return 0.0; }
    for (int seg = 0; seg + NWELCH <= n1; seg += NWELCH / 2) {
        for (int k = 0; k < NWELCH; k++) {
            float wv = 0.5f - 0.5f * cosf(2.0f * (float)M_PI * k / (NWELCH - 1));
            D.c1[k][0] = xr[seg + k] * wv; D.c1[k][1] = xi[seg + k] * wv;
        }
        sdr_cpx_fft(D.c1, NWELCH, SDR_FFT_FORWARD, D.c2);
        for (int k = 0; k < NWELCH; k++) ps[k] += D.c2[k][0] * D.c2[k][0] + D.c2[k][1] * D.c2[k][1];
    }
    memcpy(srt, ps, sizeof(float) * NWELCH);
    for (int i = 1; i < NWELCH; i++) {                      // insertion sort (512)
        float v = srt[i]; int j = i - 1;
        while (j >= 0 && srt[j] > v) { srt[j + 1] = srt[j]; j--; }
        srt[j + 1] = v;
    }
    float med = srt[NWELCH / 2];
    free(srt);
    double sw = 0.0, sf = 0.0, df = 0.0;
    int kmax = (int)(40e3 / (fs1 / NWELCH));
    for (int k = -kmax; k <= kmax; k++) {
        float v = ps[(k + NWELCH) % NWELCH] - med;
        if (v > 0) { sw += v; sf += v * k * (fs1 / NWELCH); }
    }
    free(ps);
    if (sw > 0) df = sf / sw;
    if (df > 30e3) df = 30e3;
    if (df < -30e3) df = -30e3;
    return df;
}

// buff2: pair channel or NULL (same sample index = same instant: one RAW8 byte carries both channels)
static int extract(const sdr_buff_t *buff, const sdr_buff_t *buff2, const pend_t *p, burst_t *o)
{
    int n1 = (int)((p->s1 - p->s0) / D.d1);
    if (n1 < NWELCH) return 0;
    int n = (n1 - NTAP) / D.d2;
    if (n < 64) return 0;
    float *xr = (float *)malloc(sizeof(float) * n1), *xi = (float *)malloc(sizeof(float) * n1);
    float *iq = (float *)malloc(sizeof(float) * 2 * n), *iq2 = NULL;
    if (!xr || !xi || !iq) { free(xr); free(xi); free(iq); return 0; }
    stage1(buff, p, n1, xr, xi);
    double df = refine(xr, xi, n1);
    stage2(xr, xi, n1, df, n, iq);
    // pair: ring-alert bursts only (the phase is used with the Doppler of a known carrier): half the cost
    if (buff2 && fabs(D.lo + p->f + df - F_RA) < PAIR_HZ && (iq2 = (float *)malloc(sizeof(float) * 2 * n))) {
        stage1(buff2, p, n1, xr, xi);              // same f, df and filter: only the antenna differs
        stage2(xr, xi, n1, df, n, iq2);
    }
    free(xr); free(xi);
    // output m is centred on input sample s0 + (m*d2 + (NTAP-1)/2)*d1 + (d1-1)/2 (boxcar + FIR delays)
    o->s0 = (double)p->s0 + (NTAP - 1) / 2.0 * D.d1 + (D.d1 - 1) / 2.0;
    o->n = n; o->iq = iq; o->iq2 = iq2;
    o->f = p->f + df; o->snr_db = p->snr_db; o->dur = p->dur;
    return 1;
}

// ---- detection -------------------------------------------------------------------------
static void close_track(int i)
{
    track_t *t = D.tr + i;
    double dur = (double)(t->s_last - t->s_first + D.hop) / D.fs;
    if (t->nact >= MIN_ACT && dur >= MIN_DUR && dur <= MAX_DUR) {
        D.detected++;
        if (D.npend < MAX_PEND) {
            pend_t *p = D.pend + D.npend++;
            double bin = t->fsum / t->wsum;
            p->f = (bin - D.nfft / 2) * D.fs / D.nfft;
            p->s0 = t->s_first - (int64_t)(PRE_S * D.fs);
            p->s1 = t->s_last + D.hop + (int64_t)(POST_S * D.fs);
            p->snr_db = 10.0 * log10(t->snr > 1e-9f ? t->snr : 1e-9f);
            p->dur = dur;
        } else D.dropped++;
    }
    D.tr[i] = D.tr[--D.ntr];
}

static void frame(const sdr_buff_t *buff, int64_t s)
{
    int nfft = D.nfft, half = nfft / 2;
    for (int k = 0; k < nfft; k++) D.pw[k] = 0.0f;
    for (int f = 0; f < 2; f++) {
        for (int k = 0; k < nfft; k++) {
            float I, Q; rd(buff, s + (int64_t)f * nfft + k, &I, &Q);
            D.c1[k][0] = I * D.win[k]; D.c1[k][1] = Q * D.win[k];
        }
        sdr_cpx_fft(D.c1, nfft, SDR_FFT_FORWARD, D.c2);
        for (int k = 0; k < nfft; k++) {
            int j = (k + half) % nfft;
            D.pw[j] += D.c2[k][0] * D.c2[k][0] + D.c2[k][1] * D.c2[k][1];
        }
    }
    D.frames++;
    // noise floor per bin: mean over the first frames, then over the frames without activity
    if (D.nfloor < 200) {
        D.nfloor++;
        for (int k = D.b0; k <= D.b1; k++) D.floor[k] += (D.pw[k] - D.floor[k]) / D.nfloor;
        return;
    }
    // clusters of active bins
    int touched[MAX_TRACK] = {0};
    for (int k = D.b0; k <= D.b1; k++) {
        if (D.pw[k] <= THR * D.floor[k]) {
            // mean noise power of the bin, from the frames without activity (an asymmetric
            // update would converge to a low quantile and put the threshold inside the noise)
            D.floor[k] += (D.pw[k] - D.floor[k]) * 0.005f;
            continue;
        }
        int k1 = k;
        double sw = 0.0, sk = 0.0; float pk = 0.0f;
        while (k1 <= D.b1 && D.pw[k1] > THR * D.floor[k1]) {
            float snr = D.pw[k1] / D.floor[k1];
            sw += snr - 1.0f; sk += (snr - 1.0f) * k1;
            if (snr > pk) pk = snr;
            k1++;
        }
        double c = sk / sw;
        int best = -1; double bd = 1.5;
        for (int i = 0; i < D.ntr; i++) {
            double d = fabs(D.tr[i].fsum / D.tr[i].wsum - c);
            if (d <= bd) { bd = d; best = i; }
        }
        if (best < 0 && D.ntr < MAX_TRACK) {
            best = D.ntr++;
            memset(D.tr + best, 0, sizeof(track_t));
            D.tr[best].s_first = s;
        }
        if (best >= 0) {
            track_t *t = D.tr + best;
            t->fsum += sk; t->wsum += sw; t->s_last = s; t->nact++; t->gap = 0;
            if (pk > t->snr) t->snr = pk;
            touched[best] = 1;
        }
        k = k1 - 1;
    }
    for (int i = D.ntr - 1; i >= 0; i--) {
        if (touched[i]) continue;
        if (++D.tr[i].gap > MAX_GAP) close_track(i);
    }
}

// ---- core (no JNI; also built on the host for tests with -DIRD_NO_JNI) -------------------

// Start: IF rate fs, LO lo, band [flo, fhi] (Hz), first sample to process s. 1 if ready.
static int ird_core_start(double fs, double lo, double flo, double fhi, int64_t s)
{
    ird_free();
    memset(&D, 0, sizeof(D));
    D.fs = fs; D.lo = lo;
    int nfft = 64;
    while (nfft * 2 <= D.fs / BIN_HZ * 1.5) nfft *= 2;
    D.nfft = nfft;
    D.hop = (int)(HOP_S * D.fs);
    if (D.hop < 2 * nfft) D.hop = 2 * nfft;
    D.d1 = (int)floor(D.fs / FS1 + 0.5); if (D.d1 < 1) D.d1 = 1;
    D.d2 = (int)floor(D.fs / D.d1 / FS_OUT + 0.5); if (D.d2 < 1) D.d2 = 1;
    D.b0 = (int)ceil((flo - lo) / D.fs * nfft + nfft / 2); if (D.b0 < 1) D.b0 = 1;
    D.b1 = (int)floor((fhi - lo) / D.fs * nfft + nfft / 2); if (D.b1 > nfft - 2) D.b1 = nfft - 2;
    D.floor = (float *)calloc(nfft, sizeof(float));
    D.pw = (float *)calloc(nfft, sizeof(float));
    D.win = (float *)malloc(sizeof(float) * nfft);
    int nc = nfft > NWELCH ? nfft : NWELCH;
    D.c1 = sdr_cpx_malloc(nc); D.c2 = sdr_cpx_malloc(nc);
    if (!D.floor || !D.pw || !D.win || !D.c1 || !D.c2 || D.b1 <= D.b0) { ird_free(); return 0; }
    for (int k = 0; k < nfft; k++) D.win[k] = 0.5f - 0.5f * cosf(2.0f * (float)M_PI * k / (nfft - 1));
    double fc = 20e3 / (D.fs / D.d1), sum = 0.0;          // stage 2 Hamming-windowed sinc
    for (int k = 0; k < NTAP; k++) {
        double m = k - (NTAP - 1) / 2.0;
        double v = m == 0.0 ? 2.0 * fc : sin(2.0 * M_PI * fc * m) / (M_PI * m);
        v *= 0.54 - 0.46 * cos(2.0 * M_PI * k / (NTAP - 1));
        D.h[k] = (float)v; sum += v;
    }
    for (int k = 0; k < NTAP; k++) D.h[k] /= (float)sum;
    D.s = s;
    D.on = 1;
    return 1;
}

// Detection and extraction of the IF written up to s_end (keep: samples kept by the ring buffer);
// buff2: pair channel (PDOA) or NULL.
static void ird_core_poll(const sdr_buff_t *buff, const sdr_buff_t *buff2, int64_t s_end, int64_t keep)
{
    if (s_end - D.s > keep / 2 || D.s > s_end + (int64_t)D.fs) {   // behind, or receiver restarted
        D.s = s_end - (int64_t)(0.1 * D.fs); D.gaps++;
        D.ntr = 0; D.npend = 0;
    }
    // detection (at most 1 s of IF per call)
    int64_t lim = D.s + (int64_t)D.fs;
    while (D.s + 2 * D.nfft <= s_end && D.s < lim) { frame(buff, D.s); D.s += D.hop; }

    // extraction of the bursts whose end is written
    int i = 0;
    while (i < D.npend) {
        pend_t *p = D.pend + i;
        if (p->s1 > s_end) { i++; continue; }
        if (s_end - p->s0 > keep || p->s0 < 0 || D.nout >= MAX_OUT) D.dropped++;
        else if (extract(buff, buff2, p, D.out + D.nout)) { D.nout++; D.extracted++; }
        D.pend[i] = D.pend[--D.npend];
    }
}

// ---- JNI -------------------------------------------------------------------------------
#ifndef IRD_NO_JNI
#define JNI_FN(name) Java_com_hamidi_pocketsdr_core_NativeSdr_##name

sdr_rcv_t *jni_rcv_lock(void);
void jni_rcv_unlock(void);

// Start on RF channel ch (1-based) with LO lo (Hz); band [flo, fhi] (Hz) is searched.
JNIEXPORT jboolean JNICALL JNI_FN(nativeIrdStart)(JNIEnv *env, jclass cls, jint ch, jdouble lo,
    jdouble flo, jdouble fhi)
{
    sdr_rcv_t *rcv = jni_rcv_lock();
    int ok = 0;
    if (rcv && rcv->state && ch >= 1 && ch <= rcv->nrfch) {
        sdr_mutex_lock(&rcv->mtx);
        int64_t s = rcv->ix * rcv->N;
        sdr_mutex_unlock(&rcv->mtx);
        ok = ird_core_start(rcv->fs, lo, flo, fhi, s);
        D.ch = ch;
    } else ird_free();
    jni_rcv_unlock();
    return ok ? JNI_TRUE : JNI_FALSE;
}

// Pair channel ch2 (1-based, same LO as the detection channel; 0: none), after nativeIrdStart.
JNIEXPORT jboolean JNICALL JNI_FN(nativeIrdSetPair)(JNIEnv *env, jclass cls, jint ch2)
{
    sdr_rcv_t *rcv = jni_rcv_lock();
    int ok = 0;
    if (ch2 == 0) { D.ch2 = 0; ok = 1; }
    else if (D.on && rcv && rcv->state && ch2 >= 1 && ch2 <= rcv->nrfch && ch2 != D.ch) { D.ch2 = ch2; ok = 1; }
    jni_rcv_unlock();
    return ok ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT void JNICALL JNI_FN(nativeIrdStop)(JNIEnv *env, jclass cls)
{
    jni_rcv_lock();
    ird_free();
    jni_rcv_unlock();
}

// Process the IF written since the last call; returns the number of bursts written.
// meta: 7 doubles per burst [s0, fs_out, f (Hz from LO), snr_db, dur_ms, iq_offset, n];
// iq: interleaved I/Q floats; iq2 (may be null): the pair channel at the same offsets (zeros when the
// burst has no pair samples). Bursts that do not fit wait for the next call.
JNIEXPORT jint JNICALL JNI_FN(nativeIrdPoll)(JNIEnv *env, jclass cls, jdoubleArray jmeta, jfloatArray jiq,
    jfloatArray jiq2)
{
    sdr_rcv_t *rcv = jni_rcv_lock();
    if (!D.on || !rcv || !rcv->state || D.ch > rcv->nrfch || D.fs != rcv->fs) { jni_rcv_unlock(); return -1; }
    sdr_buff_t *buff = rcv->buff[D.ch - 1];
    sdr_buff_t *buff2 = D.ch2 >= 1 && D.ch2 <= rcv->nrfch ? rcv->buff[D.ch2 - 1] : NULL;
    sdr_mutex_lock(&rcv->mtx);
    int64_t s_end = rcv->ix * rcv->N;
    sdr_mutex_unlock(&rcv->mtx);
    ird_core_poll(buff, buff2, s_end, (int64_t)buff->N - 2 * (int64_t)rcv->N);
    // output
    int mcap = (*env)->GetArrayLength(env, jmeta) / 7, icap = (*env)->GetArrayLength(env, jiq);
    if (jiq2 && (*env)->GetArrayLength(env, jiq2) < icap) icap = (*env)->GetArrayLength(env, jiq2);
    int nb = 0, off = 0;
    while (nb < D.nout && nb < mcap && off + 2 * D.out[nb].n <= icap) {
        burst_t *o = D.out + nb;
        double m[7] = {o->s0, D.fs / D.d1 / D.d2, o->f, o->snr_db, o->dur * 1e3, off, o->n};
        (*env)->SetDoubleArrayRegion(env, jmeta, nb * 7, 7, m);
        (*env)->SetFloatArrayRegion(env, jiq, off, 2 * o->n, o->iq);
        if (jiq2) {
            if (o->iq2) (*env)->SetFloatArrayRegion(env, jiq2, off, 2 * o->n, o->iq2);
            else {
                float z[256] = {0};
                for (int k = 0; k < 2 * o->n; k += 256)
                    (*env)->SetFloatArrayRegion(env, jiq2, off + k, 2 * o->n - k < 256 ? 2 * o->n - k : 256, z);
            }
        }
        off += 2 * o->n;
        free(o->iq); free(o->iq2);
        nb++;
    }
    memmove(D.out, D.out + nb, sizeof(burst_t) * (D.nout - nb));
    D.nout -= nb;
    jni_rcv_unlock();
    return nb;
}

// [frames, detected, extracted, dropped, gaps, fs (S/s), nfft, open tracks, samples written]
JNIEXPORT jdoubleArray JNICALL JNI_FN(nativeIrdStats)(JNIEnv *env, jclass cls)
{
    sdr_rcv_t *rcv = jni_rcv_lock();
    double w = 0.0;
    if (rcv && rcv->state) {
        sdr_mutex_lock(&rcv->mtx);
        w = (double)(rcv->ix * rcv->N);
        sdr_mutex_unlock(&rcv->mtx);
    }
    double s[9] = {D.frames, D.detected, D.extracted, D.dropped, D.gaps, D.fs, D.nfft, D.ntr, w};
    jni_rcv_unlock();
    jdoubleArray a = (*env)->NewDoubleArray(env, 9);
    (*env)->SetDoubleArrayRegion(env, a, 0, 9, s);
    return a;
}
#endif // IRD_NO_JNI
