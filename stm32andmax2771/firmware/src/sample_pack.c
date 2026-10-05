/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Extraction des bits de signe des octets DCMI vers des flux de bits empaquetés.
 * 4 octets sont traités d'un coup : ((x >> k) & 0x01010101) * 0x01020408 >> 24
 * rassemble le bit k de chaque octet en 4 bits consécutifs (sans retenue parasite).
 */
#include <string.h>
#include "sample_pack.h"

#define GATHER4(x, k) (((((x) >> (k)) & 0x01010101u) * 0x01020408u) >> 24 & 0xFu)

void sample_pack(const uint8_t *raw, uint32_t n, const pack_out_t *out)
{
    uint32_t w, j;

    for (w = 0; w < n / 32; w++) {
        uint32_t ia = 0, qa = 0, ib = 0, qb = 0;
        for (j = 0; j < 8; j++) {
            uint32_t x;
            memcpy(&x, raw + 32 * w + 4 * j, 4);    /* little-endian : octet 0 = échantillon 0 */
            uint32_t nx = ~x;
            ia |= GATHER4(x, 1) << (4 * j);          /* I1_A = 1 -> négatif */
            qa |= GATHER4(nx, 3) << (4 * j);         /* Q1_A = 0 -> négatif (Q inversé) */
            ib |= GATHER4(x, 5) << (4 * j);
            qb |= GATHER4(nx, 7) << (4 * j);
        }
        out->ia[w] = ia;
        out->qa[w] = qa;
        if (out->ib) { out->ib[w] = ib; out->qb[w] = qb; }
    }
}
