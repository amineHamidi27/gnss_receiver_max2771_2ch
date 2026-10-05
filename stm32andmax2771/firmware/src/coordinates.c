/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Conversions de coordonnées WGS84.
 */
#include <math.h>
#include "coordinates.h"
#include "gnss_config.h"

#define RE_WGS84 6378137.0
#define FE_WGS84 (1.0 / 298.257223563)

void ecef2llh(const double r[3], double llh[3])
{
    const double e2 = FE_WGS84 * (2.0 - FE_WGS84);
    const double r2 = r[0] * r[0] + r[1] * r[1];
    double z = r[2], zk = 0.0, v = RE_WGS84, sinp;
    int i;

    for (i = 0; i < 20 && fabs(z - zk) >= 1e-4; i++) {
        zk = z;
        sinp = z / sqrt(r2 + z * z);
        v = RE_WGS84 / sqrt(1.0 - e2 * sinp * sinp);
        z = r[2] + v * e2 * sinp;
    }
    llh[0] = r2 > 1e-12 ? atan(z / sqrt(r2)) : (r[2] > 0.0 ? M_PI / 2.0 : -M_PI / 2.0);
    llh[1] = r2 > 1e-12 ? atan2(r[1], r[0]) : 0.0;
    llh[2] = sqrt(r2 + z * z) - v;
}

void llh2ecef(const double llh[3], double r[3])
{
    const double e2 = FE_WGS84 * (2.0 - FE_WGS84);
    const double sp = sin(llh[0]), cp = cos(llh[0]), sl = sin(llh[1]), cl = cos(llh[1]);
    const double v = RE_WGS84 / sqrt(1.0 - e2 * sp * sp);
    r[0] = (v + llh[2]) * cp * cl;
    r[1] = (v + llh[2]) * cp * sl;
    r[2] = (v * (1.0 - e2) + llh[2]) * sp;
}

void sat_azel(const double rcv[3], const double sat[3], double *az, double *el)
{
    double llh[3], d[3], e, n, u, rho;
    int i;

    ecef2llh(rcv, llh);
    for (i = 0; i < 3; i++) d[i] = sat[i] - rcv[i];
    {
        const double sp = sin(llh[0]), cp = cos(llh[0]), sl = sin(llh[1]), cl = cos(llh[1]);
        e = -sl * d[0] + cl * d[1];
        n = -sp * cl * d[0] - sp * sl * d[1] + cp * d[2];
        u =  cp * cl * d[0] + cp * sl * d[1] + sp * d[2];
    }
    rho = sqrt(e * e + n * n + u * u);
    *az = atan2(e, n);
    if (*az < 0.0) *az += 2.0 * M_PI;
    *el = rho > 0.0 ? asin(u / rho) : M_PI / 2.0;
}
