/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Outils de test : codage LNAV (inverse de nav_lnav.c) et constellation synthétique.
 */
#ifndef NAV_ENCODE_H
#define NAV_ENCODE_H

#include <stdint.h>
#include "ephemeris.h"

/* sous-trame sfid (1..5) commençant au temps GPS tow_start : 300 bits (0/1) émis,
 * parité comprise ; *d29, *d30 = deux derniers bits émis de la sous-trame précédente (mis à jour) */
void nav_encode_subframe(const gps_eph_t *eph, int sfid, double tow_start, uint8_t bits[300],
                         int *d29, int *d30);

/* éphémérides plausibles du satellite k (0..23) : 6 plans, 4 satellites par plan */
void synth_eph(int k, int week, double toe, gps_eph_t *eph);

#endif /* NAV_ENCODE_H */
