/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Plateforme PC : pas de MAX2771, sortie texte sur stdout.
 */
#include <stdio.h>
#include "platform.h"

void plat_spi_csn(int ch, int level) { (void)ch; (void)level; }
void plat_spi_sclk(int level) { (void)level; }
void plat_spi_sdata(int level) { (void)level; }
void plat_delay_us(uint32_t us) { (void)us; }
void plat_puts(const char *s) { fputs(s, stdout); fflush(stdout); }
