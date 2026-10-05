/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Discriminateurs de code et de fréquence (Kaplan & Hegarty, Understanding GPS, ch. 5).
 */
#include <math.h>
#include "discriminators.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

double dll_disc_nelp(double ie, double qe, double il, double ql, double d)
{
    const double e = sqrt(ie * ie + qe * qe), l = sqrt(il * il + ql * ql);
    return (e + l) > 0.0 ? (1.0 - d) * (e - l) / (e + l) : 0.0;
}

double fll_disc_atan(double i1, double q1, double i2, double q2, double dt)
{
    const double dot = i1 * i2 + q1 * q2;
    const double cross = i1 * q2 - i2 * q1;
    if (dot == 0.0) return 0.0;
    return atan(cross / dot) / (2.0 * M_PI * dt);
}
