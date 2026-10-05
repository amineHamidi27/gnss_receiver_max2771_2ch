/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef CA_CODE_H
#define CA_CODE_H

#include <stdint.h>

/* Code C/A GPS (IS-GPS-200, générateurs G1/G2) : chips[i] = 0 (+1) ou 1 (-1).
 * Retourne 0 si prn hors de 1..32. */
int ca_code_gen(int prn, uint8_t chips[1023]);

#endif /* CA_CODE_H */
