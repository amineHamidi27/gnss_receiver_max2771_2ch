/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef ACQUISITION_H
#define ACQUISITION_H

#include <stdint.h>
#include "gnss_config.h"
#include "code_replica.h"

#define ACQ_SNAP_WORDS    (ACQ_SNAP_MS * GNSS_SAMPLES_MS / 32 + 2)
#define ACQ_REF_SNAP_MS   (ACQ_REFINE_MS + 2)
#define ACQ_REF_WORDS     (ACQ_REF_SNAP_MS * GNSS_SAMPLES_MS / 32 + 2)

typedef enum {
    ACQ_IDLE = 0,
    ACQ_COARSE,        /* recherche FFT, un bin Doppler par appel de acq_step() */
    ACQ_NEED_REFINE,   /* attend un instantané récent (acq_refine_load) */
    ACQ_REFINE,        /* affinage Doppler / code, une fréquence par appel */
    ACQ_FOUND,
    ACQ_NOT_FOUND
} acq_state_t;

typedef struct {
    acq_state_t state;
    int prn;

    /* recherche grossière */
    uint32_t si[ACQ_SNAP_WORDS], sq[ACQ_SNAP_WORDS];
    double snap_sample;                 /* indice absolu du 1er échantillon de l'instantané */
    float code_fft[2 * ACQ_FFT_N];
    float buf[2 * ACQ_FFT_N];
    float pow[ACQ_N];
    int bin, nbins;
    double best_snr, best_dopp;
    int best_lag;

    /* affinage */
    uint32_t ri[ACQ_REF_WORDS], rq[ACQ_REF_WORDS];
    double ref_sample;
    double ref_e0;                      /* début de code prédit (relatif à l'instantané) */
    code_replica_t rep;
    uint32_t cosw[GNSS_WIN_WORDS], sinw[GNSS_WIN_WORDS];
    int ref_i, ref_n;
    double ref_best_pow, ref_best_dopp, ref_best_epoch;

    /* résultat */
    double doppler;     /* Hz (Doppler + décalage d'horloge) */
    double epoch;       /* indice absolu (fractionnaire) d'un début de code */
    double cn0;         /* dB-Hz estimé par la recherche grossière */
} acq_t;

/* démarre la recherche du PRN sur un instantané de ACQ_SNAP_MS ms (mots empaquetés) */
void acq_start(acq_t *a, int prn, const uint32_t *si, const uint32_t *sq, double snap_sample);
/* fait une étape ; retourne l'état */
acq_state_t acq_step(acq_t *a);
/* fournit l'instantané récent de ACQ_REF_SNAP_MS ms demandé par ACQ_NEED_REFINE */
void acq_refine_load(acq_t *a, const uint32_t *si, const uint32_t *sq, double ref_sample);

/* découpe un début de fenêtre fractionnaire en échantillon entier + indice de réplique */
void acq_window_split(double start, uint32_t *s, int *j);

#endif /* ACQUISITION_H */
