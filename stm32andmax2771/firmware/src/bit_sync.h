/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef BIT_SYNC_H
#define BIT_SYNC_H

#include <stdint.h>

/* Synchronisation bit par histogramme des changements de signe des prompts 1 ms
 * (les bits de navigation durent 20 ms). */
typedef struct {
    uint16_t hist[20];
    int edges;
    int locked;
    int edge;          /* position du début de bit (ms modulo 20) une fois verrouillé */
    double pi, pq;     /* prompt précédent */
    int has_prev;
} bit_sync_t;

void bit_sync_init(bit_sync_t *b);
/* prompt de la ms `ms` (compteur de la voie) ; retourne 1 au verrouillage */
int  bit_sync_update(bit_sync_t *b, uint32_t ms, double ip, double qp);

#endif /* BIT_SYNC_H */
