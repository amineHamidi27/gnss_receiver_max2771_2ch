/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef ATMOSPHERE_H
#define ATMOSPHERE_H

#include "ephemeris.h"

/* retard troposphérique (m), modèle de Saastamoinen avec atmosphère standard */
double tropo_delay(const double llh[3], double el);
/* retard ionosphérique L1 (m), modèle de Klobuchar ; 0 si iono non valide */
double iono_delay(const gps_iono_t *iono, double tow, const double llh[3], double az, double el);

#endif /* ATMOSPHERE_H */
