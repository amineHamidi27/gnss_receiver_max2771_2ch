/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef COORDINATES_H
#define COORDINATES_H

/* WGS84 : llh = {latitude (rad), longitude (rad), hauteur ellipsoïdale (m)} */
void ecef2llh(const double r[3], double llh[3]);
void llh2ecef(const double llh[3], double r[3]);
/* azimut et élévation (rad) du satellite sat vu depuis rcv (ECEF) */
void sat_azel(const double rcv[3], const double sat[3], double *az, double *el);

#endif /* COORDINATES_H */
