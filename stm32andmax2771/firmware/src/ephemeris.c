/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Position et horloge des satellites GPS (IS-GPS-200, table 20-IV).
 */
#include <math.h>
#include "ephemeris.h"

#define GM_GPS     3.986005e14        /* m^3/s^2 */
#define OMEGA_E    7.2921151467e-5    /* rad/s */
#define F_REL      (-4.442807633e-10) /* s/m^0.5 */

static double time_diff(double t, double t0)
{
    double d = t - t0;                 /* passage de semaine */
    if (d > 302400.0) d -= 604800.0;
    else if (d < -302400.0) d += 604800.0;
    return d;
}

static double kepler(double M, double e)
{
    double E = M, Ek;
    int i;
    for (i = 0; i < 30; i++) {
        Ek = E;
        E = M + e * sin(E);
        if (fabs(E - Ek) < 1e-14) break;
    }
    return E;
}

double eph_sat_clock(const gps_eph_t *eph, double t)
{
    const double dt = time_diff(t, eph->toc);
    return eph->af0 + eph->af1 * dt + eph->af2 * dt * dt - eph->tgd;
}

void eph_sat_pos(const gps_eph_t *eph, double t, double pos[3], double *dts)
{
    const double A = eph->sqrtA * eph->sqrtA;
    const double tk = time_diff(t, eph->toe);
    const double n = sqrt(GM_GPS / (A * A * A)) + eph->deltan;
    const double M = eph->M0 + n * tk;
    const double E = kepler(M, eph->e);
    const double sinE = sin(E), cosE = cos(E);
    const double nu = atan2(sqrt(1.0 - eph->e * eph->e) * sinE, cosE - eph->e);
    const double phi = nu + eph->omega;
    const double s2 = sin(2.0 * phi), c2 = cos(2.0 * phi);
    const double u = phi + eph->cus * s2 + eph->cuc * c2;
    const double r = A * (1.0 - eph->e * cosE) + eph->crs * s2 + eph->crc * c2;
    const double i = eph->i0 + eph->idot * tk + eph->cis * s2 + eph->cic * c2;
    const double x = r * cos(u), y = r * sin(u);
    const double Om = eph->omega0 + (eph->omegadot - OMEGA_E) * tk - OMEGA_E * eph->toe;
    const double cO = cos(Om), sO = sin(Om), ci = cos(i), si = sin(i);

    pos[0] = x * cO - y * ci * sO;
    pos[1] = x * sO + y * ci * cO;
    pos[2] = y * si;

    if (dts) *dts = eph_sat_clock(eph, t) + F_REL * eph->e * eph->sqrtA * sinE;
}
