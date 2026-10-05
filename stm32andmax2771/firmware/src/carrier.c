/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Oscillateur numérique (NCO) 32 bits : les deux bits de poids fort de la phase
 * donnent le quadrant, donc les signes du cosinus et du sinus.
 */
#include <math.h>
#include "carrier.h"

void carrier_gen(double f_hz, double fs, uint32_t nbits, uint32_t *cosw, uint32_t *sinw)
{
    /* pas de phase en 2^-32 cycle ; une fréquence négative boucle naturellement */
    const uint32_t step = (uint32_t)(int64_t)llround(f_hz / fs * 4294967296.0);
    uint32_t phase = 0, k, w;

    for (w = 0; w < (nbits + 31) / 32; w++) {
        uint32_t c = 0, s = 0;
        for (k = 0; k < 32; k++) {
            uint32_t q = phase >> 30;              /* quadrant 0..3 */
            c |= ((q ^ (q >> 1)) & 1u) << k;       /* cos < 0 dans les quadrants 1 et 2 */
            s |= (q >> 1) << k;                    /* sin < 0 dans les quadrants 2 et 3 */
            phase += step;
        }
        cosw[w] = c;
        sinw[w] = s;
    }
}
