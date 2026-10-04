/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 * Based on max2771_fx2lp by Jean-Michel Friedt (GPL-3.0), https://github.com/jmfriedt/max2771_fx2lp,
 * the Pocket SDR front-end protocol by Tomoji Takasu, https://github.com/tomojitakasu/PocketSDR,
 * and fx2lib (LGPL-2.1), https://github.com/djmuhlestein/fx2lib
 */

#ifndef AD9851_H
#define AD9851_H

#include <stdint.h>
#include "board.h"

typedef struct ad9851_inst* ad9851_handle_t;

typedef enum {
    AD9851_OK = 0,
    AD9851_ERR_NULL_HANDLE
} ad9851_err_t;

ad9851_handle_t ad9851_create(uint8_t fq_ud_pin);
void            ad9851_destroy(ad9851_handle_t handle);

ad9851_err_t ad9851_set_frequency(ad9851_handle_t handle, uint32_t freq_hz_word, uint8_t control);

#endif /* AD9851_H */