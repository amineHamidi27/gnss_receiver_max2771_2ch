/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Acquisition GPS L1 C/A en deux temps :
 *  1. recherche grossière : corrélation circulaire par FFT (recherche parallèle en phase de
 *     code) à fs/2, bins Doppler de 500 Hz, ACQ_NONCOH ms sommées en puissance ;
 *  2. affinage : corrélateur 1 bit sur un instantané récent, Doppler ±300 Hz par pas de
 *     50 Hz et phase de code ±3 chips, 10 ms sommées en puissance.
 * Chaque appel de acq_step() ne traite qu'un bin, pour laisser tourner la poursuite.
 */
#include <math.h>
#include <string.h>
#include "acquisition.h"
#include "bitops.h"
#include "ca_code.h"
#include "carrier.h"
#include "correlator.h"
#include "fft.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

void acq_window_split(double start, uint32_t *s, int *j)
{
    double fl = floor(start);
    int jj = (int)lround((start - fl) * CODE_NFRAC);
    uint32_t ss = (uint32_t)fl;
    if (jj == CODE_NFRAC) { ss++; jj = 0; }
    *s = ss;
    *j = jj;
}

/* échantillon décimé d (somme de ACQ_DECIM échantillons ±1) */
static inline void decim_sample(const uint32_t *si, const uint32_t *sq, uint32_t d, float *re, float *im)
{
    int vi = 0, vq = 0, k;
    for (k = 0; k < ACQ_DECIM; k++) {
        uint32_t m = d * ACQ_DECIM + (uint32_t)k;
        vi += 1 - 2 * (int)bit_get(si, m);
        vq += 1 - 2 * (int)bit_get(sq, m);
    }
    *re = (float)vi;
    *im = (float)vq;
}

void acq_start(acq_t *a, int prn, const uint32_t *si, const uint32_t *sq, double snap_sample)
{
    uint8_t chips[GPS_CODE_LEN];
    const double fsd = GNSS_FS_HZ / ACQ_DECIM;
    int k;

    memset(a, 0, sizeof(*a));
    if (!ca_code_gen(prn, chips)) { a->state = ACQ_NOT_FOUND; return; }
    a->prn = prn;
    memcpy(a->si, si, sizeof(a->si));
    memcpy(a->sq, sq, sizeof(a->sq));
    a->snap_sample = snap_sample;

    /* FFT du code (1 ms à fs/2, complété par des zéros), conjuguée */
    for (k = 0; k < ACQ_FFT_N; k++) {
        float v = 0.0f;
        if (k < ACQ_N) v = chips[(int)floor(k * GPS_CODE_RATE / fsd) % GPS_CODE_LEN] ? -1.0f : 1.0f;
        a->code_fft[2 * k] = v;
        a->code_fft[2 * k + 1] = 0.0f;
    }
    fft_forward(a->code_fft);
    for (k = 0; k < ACQ_FFT_N; k++) a->code_fft[2 * k + 1] = -a->code_fft[2 * k + 1];

    a->nbins = 2 * (int)(ACQ_DOPPLER_MAX / ACQ_DOPPLER_STEP) + 1;
    a->bin = 0;
    a->best_snr = -1.0;
    a->state = ACQ_COARSE;
}

static void coarse_bin(acq_t *a)
{
    const double fsd = GNSS_FS_HZ / ACQ_DECIM;
    const double f = -ACQ_DOPPLER_MAX + a->bin * ACQ_DOPPLER_STEP;
    const float rr = (float)cos(-2.0 * M_PI * f / fsd), ri = (float)sin(-2.0 * M_PI * f / fsd);
    int b, k;
    float pmax = 0.0f;
    double psum = 0.0;
    int lag = 0;

    memset(a->pow, 0, sizeof(a->pow));
    for (b = 0; b < ACQ_NONCOH; b++) {
        float zr = 1.0f, zi = 0.0f;                    /* exp(-j 2 pi f k / fsd) */
        for (k = 0; k < ACQ_FFT_N; k++) {
            if (k < 2 * ACQ_N) {
                float xr, xi, t;
                decim_sample(a->si, a->sq, (uint32_t)(b * ACQ_N + k), &xr, &xi);
                a->buf[2 * k]     = xr * zr - xi * zi;
                a->buf[2 * k + 1] = xr * zi + xi * zr;
                t  = zr * rr - zi * ri;
                zi = zr * ri + zi * rr;
                zr = t;
            } else {
                a->buf[2 * k] = a->buf[2 * k + 1] = 0.0f;
            }
        }
        fft_forward(a->buf);
        for (k = 0; k < ACQ_FFT_N; k++) {               /* X * conj(C) */
            const float xr = a->buf[2 * k], xi = a->buf[2 * k + 1];
            const float cr = a->code_fft[2 * k], ci = a->code_fft[2 * k + 1];
            a->buf[2 * k]     = xr * cr - xi * ci;
            a->buf[2 * k + 1] = xr * ci + xi * cr;
        }
        fft_inverse(a->buf);
        for (k = 0; k < ACQ_N; k++) {
            a->pow[k] += a->buf[2 * k] * a->buf[2 * k] + a->buf[2 * k + 1] * a->buf[2 * k + 1];
        }
    }
    for (k = 0; k < ACQ_N; k++) {
        psum += a->pow[k];
        if (a->pow[k] > pmax) { pmax = a->pow[k]; lag = k; }
    }
    {
        const double mean = psum / ACQ_N;
        const double snr = mean > 0.0 ? (pmax - mean) / mean : 0.0;
        if (snr > a->best_snr) {
            a->best_snr = snr;
            a->best_dopp = f;
            a->best_lag = lag;
        }
    }
}

void acq_refine_load(acq_t *a, const uint32_t *si, const uint32_t *sq, double ref_sample)
{
    const double coarse_epoch = a->snap_sample + (double)a->best_lag * ACQ_DECIM;
    const double period = GNSS_FS_HZ * 1e-3 / (1.0 + a->best_dopp / GPS_L1_HZ);
    double m, e0;

    memcpy(a->ri, si, sizeof(a->ri));
    memcpy(a->rq, sq, sizeof(a->rq));
    a->ref_sample = ref_sample;

    /* premier début de code prédit dans l'instantané, avec la marge de recherche */
    m = ceil((ref_sample - coarse_epoch) / period);
    e0 = coarse_epoch + m * period - ref_sample;
    while (e0 < ACQ_REFINE_CODE_SPAN + 1) e0 += period;
    a->ref_e0 = e0;

    code_replica_gen(&a->rep, a->prn, GNSS_FS_HZ);
    a->ref_n = 2 * (int)(ACQ_REFINE_SPAN_HZ / ACQ_REFINE_STEP_HZ) + 1;
    a->ref_i = 0;
    a->ref_best_pow = -1.0;
    a->state = ACQ_REFINE;
}

static void refine_freq(acq_t *a)
{
    const double f = a->best_dopp - ACQ_REFINE_SPAN_HZ + a->ref_i * ACQ_REFINE_STEP_HZ;
    const double period = GNSS_FS_HZ * 1e-3 / (1.0 + f / GPS_L1_HZ);
    const uint32_t n = GNSS_SAMPLES_MS;
    int o, m;

    carrier_gen(f, GNSS_FS_HZ, n, a->cosw, a->sinw);
    for (o = -ACQ_REFINE_CODE_SPAN; o <= ACQ_REFINE_CODE_SPAN; o++) {
        double p = 0.0;
        for (m = 0; m < ACQ_REFINE_MS; m++) {
            uint32_t s;
            int j;
            int32_t ip, qp;
            acq_window_split(a->ref_e0 + o + m * period, &s, &j);
            correlate_p(a->ri, a->rq, s, n, a->cosw, a->sinw, a->rep.rep[j], CODE_MARGIN, &ip, &qp);
            p += (double)ip * ip + (double)qp * qp;
        }
        if (p > a->ref_best_pow) {
            a->ref_best_pow = p;
            a->ref_best_dopp = f;
            a->ref_best_epoch = a->ref_sample + a->ref_e0 + o;
        }
    }
}

acq_state_t acq_step(acq_t *a)
{
    switch (a->state) {
    case ACQ_COARSE:
        coarse_bin(a);
        if (++a->bin >= a->nbins) {
            a->cn0 = a->best_snr > 0.0 ? 10.0 * log10(a->best_snr * 1000.0) : 0.0;
            a->state = a->cn0 >= ACQ_CN0_MIN ? ACQ_NEED_REFINE : ACQ_NOT_FOUND;
        }
        break;
    case ACQ_REFINE:
        refine_freq(a);
        if (++a->ref_i >= a->ref_n) {
            a->doppler = a->ref_best_dopp;
            a->epoch = a->ref_best_epoch;
            a->state = ACQ_FOUND;
        }
        break;
    default:
        break;
    }
    return a->state;
}
