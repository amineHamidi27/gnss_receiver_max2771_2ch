/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 * Based on max2771_fx2lp by Jean-Michel Friedt (GPL-3.0), https://github.com/jmfriedt/max2771_fx2lp,
 * the Pocket SDR front-end protocol by Tomoji Takasu, https://github.com/tomojitakasu/PocketSDR,
 * and fx2lib (LGPL-2.1), https://github.com/djmuhlestein/fx2lib
 */

#ifndef BOARD_H
#define BOARD_H

#include <fx2regs.h>
#include <fx2macros.h>
#include <stdint.h>

typedef enum {
    PIN_LOW  = 0,
    PIN_HIGH = 1
} pin_state_t;

#define SCLK_DELAY_CYCLES  3U

/* Port D abstraction */
void board_d_init_output(uint8_t pin);
void board_d_write(uint8_t pin, pin_state_t state);
pin_state_t board_d_read(uint8_t pin);

/* Port A abstraction */
void board_a_init_output(uint8_t pin);
void board_a_write(uint8_t pin, pin_state_t state);

/* Timing */
void board_delay_cycles(uint8_t cycles);

/* SPI bit-bang interface */
void board_spi_init(void);
void board_spi_sclk_pulse(void);
void board_spi_write_bit(pin_state_t bit);
pin_state_t board_spi_read_bit(void);

#endif /* BOARD_H */