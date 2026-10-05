/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Fonctions que la plateforme (STM32 ou PC) doit fournir au code portable.
 */
#ifndef PLATFORM_H
#define PLATFORM_H

#include <stdint.h>

/* bus de configuration 3 fils des MAX2771 (SCLK, SDATA, CSN_A / CSN_B) */
void plat_spi_csn(int ch, int level);     /* ch = 0 (U1) ou 1 (U2) */
void plat_spi_sclk(int level);
void plat_spi_sdata(int level);
void plat_delay_us(uint32_t us);

/* sortie texte (NMEA, journal) */
void plat_puts(const char *s);

#endif /* PLATFORM_H */
