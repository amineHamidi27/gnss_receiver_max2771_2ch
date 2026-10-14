// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Interference mitigation on the IF samples, before the correlators
// (hook called by Pocket SDR write_buff() for each block of each RF channel):
//  - adaptive notch filters: one complex tone canceller per narrowband interferer
//    (y = x - c z, c = slow average of x conj(z), z = exp(j 2 pi f n / fs));
//  - pulse detection on 64-sample blocks (power far above its running average),
//    optional pulse blanking (block set to zero).

#include <jni.h>
#include <math.h>
#include <pthread.h>
#include <string.h>
#include "pocket_sdr.h"

#define JNI_FN(name) Java_com_hamidi_pocketsdr_core_NativeSdr_##name
#define IFM_MAXCH   8
#define IFM_MAXN    4
#define BLK         64
#define MU          2e-4f       // notch adaptation: width ~ MU fs / (2 pi)

typedef struct {
    double f;                   // Hz from the LO
    float zr, zi;               // rotor exp(j 2 pi f n / fs)
    float wr, wi;               // rotor step
    float cr, ci;               // tone estimate (baseband)
} notch_t;

typedef struct {
    int n;
    notch_t nt[IFM_MAXN];
    double fs;
    float pm, pv;               // running mean / variance of the block power
    long nblk, npulse, nblank, events;
    unsigned nseen;             // blocks seen (pulse statistics on 1 block in 8 when not blanking)
    int in_pulse;
} ifm_ch_t;

static pthread_mutex_t mtx = PTHREAD_MUTEX_INITIALIZER;
static ifm_ch_t ifm[IFM_MAXCH];
static int blanking = 0;
static long last_blk[IFM_MAXCH], last_pulse[IFM_MAXCH], last_blank[IFM_MAXCH], last_ev[IFM_MAXCH];

static void set_rotor(notch_t *t, double fs)
{
    double w = 2.0 * M_PI * t->f / fs;
    t->wr = (float)cos(w); t->wi = (float)sin(w);
    t->zr = 1.0f; t->zi = 0.0f;
    t->cr = t->ci = 0.0f;
}

static inline int clip7(float v)
{
    int i = (int)lrintf(v);
    return i > 7 ? 7 : (i < -7 ? -7 : i);
}

// Called by Pocket SDR (sdr_rcv.c write_buff) for each block of RF channel ch (0-based).
void sdr_rcv_ifm_hook(int ch, sdr_cpx8_t *data, int n, double fs)
{
    if (ch < 0 || ch >= IFM_MAXCH) return;
    pthread_mutex_lock(&mtx);
    ifm_ch_t *c = ifm + ch;
    if (c->fs != fs) {                       // first block or new sampling rate
        c->fs = fs;
        for (int k = 0; k < c->n; k++) set_rotor(c->nt + k, fs);
    }
    // ---- notch filters ----
    if (c->n > 0) {
        for (int i = 0; i < n; i++) {
            float xr = (float)SDR_CPX8_I(data[i]), xi = (float)SDR_CPX8_Q(data[i]);
            for (int k = 0; k < c->n; k++) {
                notch_t *t = c->nt + k;
                // baseband estimate of the tone, then subtract it at the tone frequency
                float br = xr * t->zr + xi * t->zi, bi = xi * t->zr - xr * t->zi;
                t->cr += MU * (br - t->cr); t->ci += MU * (bi - t->ci);
                xr -= t->cr * t->zr - t->ci * t->zi;
                xi -= t->cr * t->zi + t->ci * t->zr;
                float r = t->zr * t->wr - t->zi * t->wi;
                t->zi = t->zr * t->wi + t->zi * t->wr; t->zr = r;
            }
            data[i] = SDR_CPX8(clip7(xr), clip7(xi));
        }
        for (int k = 0; k < c->n; k++) {         // keep |z| = 1
            notch_t *t = c->nt + k;
            float m = 1.0f / sqrtf(t->zr * t->zr + t->zi * t->zi);
            t->zr *= m; t->zi *= m;
        }
    }
    // ---- pulse detection / blanking ----
    for (int b = 0; b + BLK <= n; b += BLK) {
        // without blanking, only statistics are needed: 1 block in 8 is enough and keeps the
        // CPU load negligible (the receiver threads must never fall behind: carrier phase / RTK)
        if (!blanking && (c->nseen++ & 7u)) continue;
        float p = 0.0f;
        for (int i = b; i < b + BLK; i++) {
            int I = SDR_CPX8_I(data[i]), Q = SDR_CPX8_Q(data[i]);
            p += (float)(I * I + Q * Q);
        }
        p /= BLK;
        c->nblk++;
        if (c->nblk < 200) {                    // learn the normal level first
            c->pm += (p - c->pm) * (1.0f / c->nblk);
            c->pv += ((p - c->pm) * (p - c->pm) - c->pv) * (1.0f / c->nblk);
            continue;
        }
        float thr = c->pm + 6.0f * sqrtf(c->pv) + 0.5f;
        if (p > thr) {
            c->npulse++;
            if (!c->in_pulse) c->events++;
            c->in_pulse = 1;
            if (blanking) {
                memset(data + b, 0, BLK * sizeof(sdr_cpx8_t));   // SDR_CPX8(0, 0) == 0
                c->nblank++;
            }
        } else {
            c->in_pulse = 0;
            c->pm += (p - c->pm) * 1e-3f;
            c->pv += ((p - c->pm) * (p - c->pm) - c->pv) * 1e-3f;
        }
    }
    pthread_mutex_unlock(&mtx);
}

JNIEXPORT void JNICALL JNI_FN(nativeIfmReset)(JNIEnv *env, jclass cls)
{
    pthread_mutex_lock(&mtx);
    memset(ifm, 0, sizeof(ifm));
    memset(last_blk, 0, sizeof(last_blk)); memset(last_pulse, 0, sizeof(last_pulse));
    memset(last_blank, 0, sizeof(last_blank)); memset(last_ev, 0, sizeof(last_ev));
    pthread_mutex_unlock(&mtx);
}

// Notch frequencies (Hz from the LO) of RF channel ch (0-based); empty = no notch.
JNIEXPORT void JNICALL JNI_FN(nativeIfmSetNotches)(JNIEnv *env, jclass cls, jint ch, jdoubleArray jf)
{
    if (ch < 0 || ch >= IFM_MAXCH) return;
    int n = (*env)->GetArrayLength(env, jf);
    double f[IFM_MAXN] = {0};
    if (n > IFM_MAXN) n = IFM_MAXN;
    (*env)->GetDoubleArrayRegion(env, jf, 0, n, f);
    pthread_mutex_lock(&mtx);
    ifm_ch_t *c = ifm + ch;
    for (int k = 0; k < n; k++) {
        c->nt[k].f = f[k];
        if (c->fs > 0) set_rotor(c->nt + k, c->fs);
    }
    c->n = n;
    pthread_mutex_unlock(&mtx);
}

JNIEXPORT void JNICALL JNI_FN(nativeIfmSetBlanking)(JNIEnv *env, jclass cls, jboolean on)
{
    pthread_mutex_lock(&mtx);
    blanking = on ? 1 : 0;
    pthread_mutex_unlock(&mtx);
}

// Pulse statistics of RF channel ch since the previous call:
// [pulse fraction, pulse events, blanked fraction, active notches]
JNIEXPORT jdoubleArray JNICALL JNI_FN(nativeIfmStats)(JNIEnv *env, jclass cls, jint ch)
{
    double s[4] = {0};
    if (ch >= 0 && ch < IFM_MAXCH) {
        pthread_mutex_lock(&mtx);
        ifm_ch_t *c = ifm + ch;
        long nb = c->nblk - last_blk[ch];
        if (nb > 0) {
            s[0] = (double)(c->npulse - last_pulse[ch]) / nb;
            s[2] = (double)(c->nblank - last_blank[ch]) / nb;
        }
        s[1] = (double)(c->events - last_ev[ch]);
        s[3] = c->n;
        last_blk[ch] = c->nblk; last_pulse[ch] = c->npulse;
        last_blank[ch] = c->nblank; last_ev[ch] = c->events;
        pthread_mutex_unlock(&mtx);
    }
    jdoubleArray a = (*env)->NewDoubleArray(env, 4);
    (*env)->SetDoubleArrayRegion(env, a, 0, 4, s);
    return a;
}
