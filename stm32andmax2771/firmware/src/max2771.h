/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef MAX2771_H
#define MAX2771_H

#include <stdint.h>

#define MAX2771_NREG 11

/* écrit un registre (0..10) du MAX2771 ch (0 = U1/CH1, 1 = U2/CH2) */
void max2771_write(int ch, uint8_t addr, uint32_t val);
/* champ de registre (adresse, nb de bits, position du LSB) */
uint32_t max2771_set_field(uint32_t reg, int nbit, int pos, uint32_t val);

/* configuration GPS L1 pour ce récepteur : LO 1575,42 MHz (PLL entière), I/Q 2 bits
 * signe-amplitude, filtre 4,2 MHz, horloge ADC 4,092 MHz sortie sur CLKOUT de U1 ;
 * U2 sur L1 aussi (LNA/mixer bande basse, seule entrée câblée), horloge ADC = celle de U1. */
void max2771_config_l1(int ch);

#endif /* MAX2771_H */
