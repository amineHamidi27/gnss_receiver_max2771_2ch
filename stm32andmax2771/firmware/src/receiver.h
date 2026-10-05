/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef RECEIVER_H
#define RECEIVER_H

#include <stdint.h>
#include "gnss_config.h"
#include "acquisition.h"
#include "tracking.h"
#include "pvt.h"

typedef struct {
    /* tampon circulaire du CH1 (I et Q empaquetés), avec miroir du début en fin */
    uint32_t ring_i[RING_WORDS + RING_MIRROR];
    uint32_t ring_q[RING_WORDS + RING_MIRROR];
    uint64_t nwords;                 /* mots écrits depuis le début */

    channel_t ch[TRK_NUM_CH];
    acq_t acq;
    int acq_prn;                     /* PRN en cours / dernier cherché */
    uint32_t snap_i[ACQ_REF_WORDS], snap_q[ACQ_REF_WORDS];

    uint64_t next_pvt;               /* échantillon absolu du prochain calcul de position */
    pvt_sol_t sol;
    gps_iono_t iono;
    int verbose;
} receiver_t;

void receiver_init(receiver_t *r);
/* ajoute des mots empaquetés (32 échantillons par mot) du CH1 */
void receiver_push(receiver_t *r, const uint32_t *wi, const uint32_t *wq, uint32_t nwords);
/* poursuite sur les données disponibles, une étape d'acquisition, position chaque seconde.
 * Retourne 1 quand une nouvelle solution vient d'être calculée (dans r->sol). */
int  receiver_poll(receiver_t *r);

#endif /* RECEIVER_H */
