/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef EPHEMERIS_H
#define EPHEMERIS_H

/* éphémérides GPS LNAV (sous-trames 1 à 3), unités SI, angles en radians */
typedef struct {
    int valid;
    int prn, week, iode, iodc, sva, svh;
    double toc, toe;                 /* s de la semaine */
    double af0, af1, af2, tgd;
    double sqrtA, e, i0, omega0, omega, M0;
    double deltan, idot, omegadot;
    double cuc, cus, crc, crs, cic, cis;
} gps_eph_t;

/* modèle ionosphérique Klobuchar (sous-trame 4 page 18) */
typedef struct {
    int valid;
    double a[4], b[4];
} gps_iono_t;

/* position ECEF (m) et correction d'horloge (s) du satellite à l'instant d'émission t
 * (temps GPS, s de la semaine). dts inclut l'effet relativiste et le TGD. */
void eph_sat_pos(const gps_eph_t *eph, double t, double pos[3], double *dts);

/* correction d'horloge seule (pour corriger l'instant d'émission avant eph_sat_pos) */
double eph_sat_clock(const gps_eph_t *eph, double t);

#endif /* EPHEMERIS_H */
