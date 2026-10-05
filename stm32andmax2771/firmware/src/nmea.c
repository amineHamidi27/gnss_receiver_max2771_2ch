/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Sortie NMEA 0183 (lisible par u-center, gpsd, RTKLIB, QGIS...).
 */
#include <math.h>
#include <stdio.h>
#include "nmea.h"
#include "gnss_config.h"

typedef struct { int year, mon, day, hour, min; double sec; } utc_t;

/* temps GPS (semaine, s) -> UTC civil */
static void gps2utc(int week, double tow, utc_t *u)
{
    static const int mdays[12] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    double t = tow - GPS_LEAP_SECONDS;
    long days = (long)week * 7L;
    int y = 1980, m = 0, dim;

    while (t < 0.0) { t += 86400.0; days--; }
    days += (long)(t / 86400.0) + 5;                 /* le 6 janvier 1980 est le jour 5 */
    t = fmod(t, 86400.0);
    for (;;) {
        const int leap = (y % 4 == 0 && y % 100 != 0) || y % 400 == 0;
        if (days < 365 + leap) break;
        days -= 365 + leap;
        y++;
    }
    for (m = 0; m < 12; m++) {
        const int leap = (y % 4 == 0 && y % 100 != 0) || y % 400 == 0;
        dim = mdays[m] + (m == 1 && leap);
        if (days < dim) break;
        days -= dim;
    }
    u->year = y; u->mon = m + 1; u->day = (int)days + 1;
    u->hour = (int)(t / 3600.0);
    u->min = (int)(fmod(t, 3600.0) / 60.0);
    u->sec = fmod(t, 60.0);
}

static int finish(char *buf, int len, int size)
{
    unsigned char cs = 0;
    int i;
    for (i = 1; i < len; i++) cs ^= (unsigned char)buf[i];
    return len + snprintf(buf + len, (size_t)(size - len), "*%02X\r\n", cs);
}

static void deg2nmea(double deg, int lat, double *val, char *hemi)
{
    const double a = fabs(deg);
    const int d = (int)a;
    *val = d * 100.0 + (a - d) * 60.0;
    *hemi = lat ? (deg >= 0.0 ? 'N' : 'S') : (deg >= 0.0 ? 'E' : 'W');
}

int nmea_gga(const pvt_sol_t *sol, char *buf, int size)
{
    utc_t u;
    double lat, lon;
    char ns, ew;
    int len;

    if (!sol->valid) return finish(buf, snprintf(buf, (size_t)size, "$GPGGA,,,,,,0,00,,,M,,M,,"), size);
    gps2utc(sol->week, sol->tow, &u);
    deg2nmea(sol->llh[0] * 180.0 / M_PI, 1, &lat, &ns);
    deg2nmea(sol->llh[1] * 180.0 / M_PI, 0, &lon, &ew);
    /* hauteur ellipsoïdale donnée comme altitude, séparation géoïde laissée vide */
    len = snprintf(buf, (size_t)size, "$GPGGA,%02d%02d%05.2f,%09.4f,%c,%010.4f,%c,1,%02d,%.1f,%.1f,M,,M,,",
                   u.hour, u.min, u.sec, lat, ns, lon, ew, sol->nsat, sol->hdop, sol->llh[2]);
    return finish(buf, len, size);
}

int nmea_rmc(const pvt_sol_t *sol, char *buf, int size)
{
    utc_t u;
    double lat, lon;
    char ns, ew;
    int len;

    if (!sol->valid) return finish(buf, snprintf(buf, (size_t)size, "$GPRMC,,V,,,,,,,,,,N"), size);
    gps2utc(sol->week, sol->tow, &u);
    deg2nmea(sol->llh[0] * 180.0 / M_PI, 1, &lat, &ns);
    deg2nmea(sol->llh[1] * 180.0 / M_PI, 0, &lon, &ew);
    len = snprintf(buf, (size_t)size, "$GPRMC,%02d%02d%05.2f,A,%09.4f,%c,%010.4f,%c,0.0,0.0,%02d%02d%02d,,,A",
                   u.hour, u.min, u.sec, lat, ns, lon, ew, u.day, u.mon, u.year % 100);
    return finish(buf, len, size);
}
