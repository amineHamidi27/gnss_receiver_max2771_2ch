/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef CARRIER_H
#define CARRIER_H

#include <stdint.h>

/* Réplique de porteuse 1 bit : signes de cos(2 pi f k / fs) et sin(2 pi f k / fs),
 * k = 0..nbits-1 (phase nulle au premier échantillon). Bit à 1 = valeur négative. */
void carrier_gen(double f_hz, double fs, uint32_t nbits, uint32_t *cosw, uint32_t *sinw);

#endif /* CARRIER_H */
