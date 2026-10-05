/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * FFT utilisée par l'acquisition.
 */
#include <math.h>
#include "fft.h"
#include "gnss_config.h"

#ifdef USE_CMSIS_DSP
#include "arm_math.h"
#include "arm_const_structs.h"

void fft_init(void) {}
void fft_forward(float *buf) { arm_cfft_f32(&arm_cfft_sR_f32_len4096, buf, 0, 1); }
void fft_inverse(float *buf) { arm_cfft_f32(&arm_cfft_sR_f32_len4096, buf, 1, 1); }

#else /* radix-2 décimation temporelle, portable */

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

static float tw_cos[ACQ_FFT_N / 2], tw_sin[ACQ_FFT_N / 2];
static int fft_ready = 0;

void fft_init(void)
{
    int k;
    for (k = 0; k < ACQ_FFT_N / 2; k++) {
        tw_cos[k] = (float)cos(2.0 * M_PI * k / ACQ_FFT_N);
        tw_sin[k] = (float)sin(2.0 * M_PI * k / ACQ_FFT_N);
    }
    fft_ready = 1;
}

static void fft_core(float *x, int inverse)
{
    const int n = ACQ_FFT_N;
    int i, j, len;

    if (!fft_ready) fft_init();
    for (i = 1, j = 0; i < n; i++) {               /* permutation bit-reverse */
        int bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) {
            float t;
            t = x[2 * i];     x[2 * i]     = x[2 * j];     x[2 * j]     = t;
            t = x[2 * i + 1]; x[2 * i + 1] = x[2 * j + 1]; x[2 * j + 1] = t;
        }
    }
    for (len = 2; len <= n; len <<= 1) {
        const int half = len >> 1, step = n / len;
        for (i = 0; i < n; i += len) {
            for (j = 0; j < half; j++) {
                const float wr = tw_cos[j * step];
                const float wi = inverse ? tw_sin[j * step] : -tw_sin[j * step];
                float *a = x + 2 * (i + j), *b = x + 2 * (i + j + half);
                const float tr = b[0] * wr - b[1] * wi;
                const float ti = b[0] * wi + b[1] * wr;
                b[0] = a[0] - tr; b[1] = a[1] - ti;
                a[0] += tr;       a[1] += ti;
            }
        }
    }
}

void fft_forward(float *buf) { fft_core(buf, 0); }
void fft_inverse(float *buf) { fft_core(buf, 1); }

#endif
