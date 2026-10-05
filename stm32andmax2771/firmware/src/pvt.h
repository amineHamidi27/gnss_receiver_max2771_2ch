/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef PVT_H
#define PVT_H

#include "ephemeris.h"

typedef struct {
    int prn;
    double pr;                 /* pseudo-distance (m) */
    double tx_time;            /* instant d'émission, temps GPS (s de la semaine) */
    const gps_eph_t *eph;
    double cn0;
} gnss_obs_t;

typedef struct {
    int valid;
    double pos[3];             /* ECEF (m) */
    double llh[3];             /* rad, rad, m */
    double clk_bias;           /* biais d'horloge récepteur (m) */
    double tow;                /* temps GPS de la mesure (s de la semaine) */
    int week;
    int nsat;
    double gdop, pdop, hdop, vdop;
    double rms;                /* résidu rms (m) */
} pvt_sol_t;

/* point unique par moindres carrés ; sol->pos sert de point de départ s'il est valide.
 * Retourne 1 si une solution est trouvée. */
int pvt_solve(const gnss_obs_t *obs, int n, const gps_iono_t *iono, pvt_sol_t *sol);

#endif /* PVT_H */
