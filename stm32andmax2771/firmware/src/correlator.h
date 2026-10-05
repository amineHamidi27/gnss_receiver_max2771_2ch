/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef CORRELATOR_H
#define CORRELATOR_H

#include <stdint.h>

typedef struct {
    int32_t ie, qe, ip, qp, il, ql;
} corr_t;

/*
 * Corrélation bit à bit sur n échantillons.
 *   si, sq   : flux I et Q, la fenêtre commence au bit `sbit`
 *   cosw/sinw: réplique de porteuse (bit 0 = premier échantillon de la fenêtre)
 *   code     : réplique de code ; early/prompt/late lus aux bits off_e/off_p/off_l
 * Le signal est multiplié par exp(-j theta) : I' = I cos + Q sin, Q' = Q cos - I sin,
 * puis corrélé avec le code. Résultat en unités de 2 (échantillons 1 bit).
 * Tous les tableaux doivent avoir un mot de marge en fin.
 */
void correlate_epl(const uint32_t *si, const uint32_t *sq, uint32_t sbit, uint32_t n,
                   const uint32_t *cosw, const uint32_t *sinw,
                   const uint32_t *code, uint32_t off_e, uint32_t off_p, uint32_t off_l,
                   corr_t *out);

/* prompt seul (affinage de l'acquisition) */
void correlate_p(const uint32_t *si, const uint32_t *sq, uint32_t sbit, uint32_t n,
                 const uint32_t *cosw, const uint32_t *sinw,
                 const uint32_t *code, uint32_t off_p, int32_t *ip, int32_t *qp);

#endif /* CORRELATOR_H */
