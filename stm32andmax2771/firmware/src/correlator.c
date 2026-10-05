/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Corrélateur 1 bit (principe de Ledvina et al., 2004).
 *
 * Avec des valeurs ±1 codées par un bit (1 = -1), le produit de deux valeurs est le XOR
 * des bits. Après effacement de porteuse, I' = I cos + Q sin vaut -2, 0 ou +2 :
 *   a = I^cos, b = Q^sin  ->  I' non nul si a == b, de signe a
 *   d = Q^cos, e = ~(I^sin) (terme -I sin) -> Q' non nul si d == e, de signe d
 * Somme(I' * code) = popcount(nz) - 2 popcount(nz & (signe ^ code)).
 */
#include "correlator.h"
#include "bitops.h"

void correlate_epl(const uint32_t *si, const uint32_t *sq, uint32_t sbit, uint32_t n,
                   const uint32_t *cosw, const uint32_t *sinw,
                   const uint32_t *code, uint32_t off_e, uint32_t off_p, uint32_t off_l,
                   corr_t *out)
{
    const uint32_t nw = (n + 31) / 32;
    uint32_t nzi_sum = 0, nzq_sum = 0;
    uint32_t ie = 0, qe = 0, ip = 0, qp = 0, il = 0, ql = 0;
    uint32_t w;

    for (w = 0; w < nw; w++) {
        const uint32_t b = 32 * w;
        const uint32_t mask = (w == nw - 1 && (n & 31u)) ? (1u << (n & 31u)) - 1u : 0xFFFFFFFFu;
        const uint32_t I = bits_read32(si, sbit + b);
        const uint32_t Q = bits_read32(sq, sbit + b);
        const uint32_t c = cosw[w], s = sinw[w];

        const uint32_t sgi = I ^ c;
        const uint32_t nzi = ~(sgi ^ Q ^ s) & mask;
        const uint32_t sgq = Q ^ c;
        const uint32_t nzq = (sgq ^ I ^ s) & mask;   /* ~(d ^ ~(I^s)) = d ^ I ^ s */

        const uint32_t ce = bits_read32(code, off_e + b);
        const uint32_t cp = bits_read32(code, off_p + b);
        const uint32_t cl = bits_read32(code, off_l + b);

        nzi_sum += popcount32(nzi);
        nzq_sum += popcount32(nzq);
        ie += popcount32(nzi & (sgi ^ ce));
        qe += popcount32(nzq & (sgq ^ ce));
        ip += popcount32(nzi & (sgi ^ cp));
        qp += popcount32(nzq & (sgq ^ cp));
        il += popcount32(nzi & (sgi ^ cl));
        ql += popcount32(nzq & (sgq ^ cl));
    }
    out->ie = (int32_t)nzi_sum - 2 * (int32_t)ie;
    out->qe = (int32_t)nzq_sum - 2 * (int32_t)qe;
    out->ip = (int32_t)nzi_sum - 2 * (int32_t)ip;
    out->qp = (int32_t)nzq_sum - 2 * (int32_t)qp;
    out->il = (int32_t)nzi_sum - 2 * (int32_t)il;
    out->ql = (int32_t)nzq_sum - 2 * (int32_t)ql;
}

void correlate_p(const uint32_t *si, const uint32_t *sq, uint32_t sbit, uint32_t n,
                 const uint32_t *cosw, const uint32_t *sinw,
                 const uint32_t *code, uint32_t off_p, int32_t *ip, int32_t *qp)
{
    const uint32_t nw = (n + 31) / 32;
    uint32_t nzi_sum = 0, nzq_sum = 0, pi = 0, pq = 0, w;

    for (w = 0; w < nw; w++) {
        const uint32_t b = 32 * w;
        const uint32_t mask = (w == nw - 1 && (n & 31u)) ? (1u << (n & 31u)) - 1u : 0xFFFFFFFFu;
        const uint32_t I = bits_read32(si, sbit + b);
        const uint32_t Q = bits_read32(sq, sbit + b);
        const uint32_t c = cosw[w], s = sinw[w];
        const uint32_t sgi = I ^ c, nzi = ~(sgi ^ Q ^ s) & mask;
        const uint32_t sgq = Q ^ c, nzq = (sgq ^ I ^ s) & mask;
        const uint32_t cp = bits_read32(code, off_p + b);
        nzi_sum += popcount32(nzi);
        nzq_sum += popcount32(nzq);
        pi += popcount32(nzi & (sgi ^ cp));
        pq += popcount32(nzq & (sgq ^ cp));
    }
    *ip = (int32_t)nzi_sum - 2 * (int32_t)pi;
    *qp = (int32_t)nzq_sum - 2 * (int32_t)pq;
}
