/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Génération du code C/A GPS L1 par registres à décalage G1 et G2.
 */
#include "ca_code.h"

/* prises du sélecteur de phase G2 (IS-GPS-200 table 3-Ia), PRN 1..32 */
static const uint8_t G2_TAPS[32][2] = {
    {2, 6}, {3, 7}, {4, 8}, {5, 9}, {1, 9}, {2, 10}, {1, 8}, {2, 9},
    {3, 10}, {2, 3}, {3, 4}, {5, 6}, {6, 7}, {7, 8}, {8, 9}, {9, 10},
    {1, 4}, {2, 5}, {3, 6}, {4, 7}, {5, 8}, {6, 9}, {1, 3}, {4, 6},
    {5, 7}, {6, 8}, {7, 9}, {8, 10}, {1, 6}, {2, 7}, {3, 8}, {4, 9}
};

int ca_code_gen(int prn, uint8_t chips[1023])
{
    uint8_t g1[10], g2[10];
    int i, j;

    if (prn < 1 || prn > 32) return 0;
    for (i = 0; i < 10; i++) g1[i] = g2[i] = 1;
    const int a = G2_TAPS[prn - 1][0] - 1, b = G2_TAPS[prn - 1][1] - 1;

    for (i = 0; i < 1023; i++) {
        chips[i] = g1[9] ^ g2[a] ^ g2[b];
        uint8_t f1 = g1[2] ^ g1[9];                                   /* 1 + x^3 + x^10 */
        uint8_t f2 = g2[1] ^ g2[2] ^ g2[5] ^ g2[7] ^ g2[8] ^ g2[9];   /* 1 + x^2+x^3+x^6+x^8+x^9+x^10 */
        for (j = 9; j > 0; j--) { g1[j] = g1[j - 1]; g2[j] = g2[j - 1]; }
        g1[0] = f1;
        g2[0] = f2;
    }
    return 1;
}
