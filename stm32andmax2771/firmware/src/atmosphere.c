/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Corrections atmosphériques :
 *  - troposphère : Saastamoinen, pression/température standard, humidité 70 % (comme RTKLIB) ;
 *  - ionosphère : Klobuchar (IS-GPS-200, figure 20-4), angles en demi-cercles.
 */
#include <math.h>
#include "atmosphere.h"
#include "gnss_config.h"

double tropo_delay(const double llh[3], double el)
{
    const double humi = 0.7;
    double hgt, pres, temp, e, z, trph, trpw;

    if (llh[2] < -100.0 || llh[2] > 1e4 || el <= 0.0) return 0.0;
    hgt = llh[2] < 0.0 ? 0.0 : llh[2];
    pres = 1013.25 * pow(1.0 - 2.2557e-5 * hgt, 5.2568);
    temp = 15.0 - 6.5e-3 * hgt + 273.16;
    e = 6.108 * humi * exp((17.15 * temp - 4684.0) / (temp - 38.45));
    z = M_PI / 2.0 - el;
    trph = 0.0022768 * pres / (1.0 - 0.00266 * cos(2.0 * llh[0]) - 0.00028 * hgt / 1e3) / cos(z);
    trpw = 0.002277 * (1255.0 / temp + 0.05) * e / cos(z);
    return trph + trpw;
}

double iono_delay(const gps_iono_t *iono, double tow, const double llh[3], double az, double el)
{
    double psi, phi_i, lam_i, phi_m, t, F, amp, per, x;

    if (!iono || !iono->valid || llh[2] < -1e3 || el <= 0.0) return 0.0;
    el /= M_PI;                                           /* demi-cercles */
    psi = 0.0137 / (el + 0.11) - 0.022;
    phi_i = llh[0] / M_PI + psi * cos(az);
    if (phi_i > 0.416) phi_i = 0.416;
    else if (phi_i < -0.416) phi_i = -0.416;
    lam_i = llh[1] / M_PI + psi * sin(az) / cos(phi_i * M_PI);
    phi_m = phi_i + 0.064 * cos((lam_i - 1.617) * M_PI);
    t = fmod(43200.0 * lam_i + tow, 86400.0);
    if (t < 0.0) t += 86400.0;
    F = 1.0 + 16.0 * pow(0.53 - el, 3.0);
    amp = iono->a[0] + phi_m * (iono->a[1] + phi_m * (iono->a[2] + phi_m * iono->a[3]));
    per = iono->b[0] + phi_m * (iono->b[1] + phi_m * (iono->b[2] + phi_m * iono->b[3]));
    if (amp < 0.0) amp = 0.0;
    if (per < 72000.0) per = 72000.0;
    x = 2.0 * M_PI * (t - 50400.0) / per;
    return CLIGHT * F * (fabs(x) < 1.57 ? 5e-9 + amp * (1.0 + x * x * (-0.5 + x * x / 24.0)) : 5e-9);
}
