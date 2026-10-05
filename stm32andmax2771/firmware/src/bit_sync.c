/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Sans PLL la phase tourne lentement (erreur résiduelle de la FLL) : une inversion de bit
 * se détecte par un produit scalaire négatif entre deux prompts consécutifs.
 * Verrouillage quand une position concentre au moins 50 % des transitions et
 * quatre fois plus que la suivante.
 */
#include <string.h>
#include "bit_sync.h"
#include "gnss_config.h"

void bit_sync_init(bit_sync_t *b)
{
    memset(b, 0, sizeof(*b));
}

int bit_sync_update(bit_sync_t *b, uint32_t ms, double ip, double qp)
{
    int i, best = 0, second = 0, ib = 0;

    if (b->locked) return 0;
    if (b->has_prev && (b->pi * ip + b->pq * qp) < 0.0) {
        b->hist[ms % 20]++;
        b->edges++;
    }
    b->pi = ip;
    b->pq = qp;
    b->has_prev = 1;
    if (b->edges < BITSYNC_MIN_EDGES) return 0;

    for (i = 0; i < 20; i++) {
        if (b->hist[i] > best) { second = best; best = b->hist[i]; ib = i; }
        else if (b->hist[i] > second) second = b->hist[i];
    }
    if (2 * best >= b->edges && best >= 4 * second) {
        b->locked = 1;
        b->edge = ib;
        return 1;
    }
    if (b->edges > 10 * BITSYNC_MIN_EDGES) bit_sync_init(b);   /* trop de bruit : on recommence */
    return 0;
}
