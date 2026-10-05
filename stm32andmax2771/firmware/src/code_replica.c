/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Répliques de code précalculées une fois par satellite : la poursuite n'a plus qu'à
 * lire des mots décalés, sans générer le code échantillon par échantillon.
 * L'effet Doppler sur le code (< 0,003 chip par ms) est négligé dans une fenêtre de 1 ms ;
 * il est pris en compte d'une fenêtre à l'autre par l'avance du début de code.
 */
#include <math.h>
#include <string.h>
#include "code_replica.h"
#include "ca_code.h"

int code_replica_gen(code_replica_t *r, int prn, double fs)
{
    uint8_t chips[GPS_CODE_LEN];
    int j;
    uint32_t m;

    if (!ca_code_gen(prn, chips)) return 0;
    r->prn = prn;
    memset(r->rep, 0, sizeof(r->rep));

    for (j = 0; j < CODE_NFRAC; j++) {
        const double off = CODE_MARGIN + (double)j / CODE_NFRAC;
        for (m = 0; m < CODE_REP_BITS; m++) {
            int c = (int)floor(((double)m - off) * GPS_CODE_RATE / fs);
            c %= GPS_CODE_LEN;
            if (c < 0) c += GPS_CODE_LEN;
            if (chips[c]) r->rep[j][m >> 5] |= 1u << (m & 31u);
        }
    }
    return 1;
}
