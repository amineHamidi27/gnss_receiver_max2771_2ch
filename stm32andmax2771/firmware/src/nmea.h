/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef NMEA_H
#define NMEA_H

#include "pvt.h"

/* phrases $GPGGA et $GPRMC terminées par \r\n ; retournent la longueur écrite */
int nmea_gga(const pvt_sol_t *sol, char *buf, int size);
int nmea_rmc(const pvt_sol_t *sol, char *buf, int size);

#endif /* NMEA_H */
