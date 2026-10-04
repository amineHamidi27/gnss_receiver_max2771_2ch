/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 * Based on max2771_fx2lp by Jean-Michel Friedt (GPL-3.0), https://github.com/jmfriedt/max2771_fx2lp,
 * the Pocket SDR front-end protocol by Tomoji Takasu, https://github.com/tomojitakasu/PocketSDR,
 * and fx2lib (LGPL-2.1), https://github.com/djmuhlestein/fx2lib
 */

#ifndef EEPROM_STORAGE_H
#define EEPROM_STORAGE_H

#include <stdint.h>

#define EEPROM_SETTINGS_HEADER      0xABC00CBBul /* CH1 + CH2 registers */
#define EEPROM_SETTINGS_HEADER_1CH  0xABC00CBaul /* legacy: CH1 registers only */
#define EEPROM_I2C_ADDR         0x51U
#define EEPROM_SETTINGS_ADDR    0x3F04U
#define EEPROM_HEADER_ADDR      0x3F00U

typedef enum {
    EEPROM_OK = 0,
    EEPROM_OK_LEGACY_1CH,   /* only first half of buffer (CH1) was loaded */
    EEPROM_ERR_NO_VALID_DATA,
    EEPROM_ERR_I2C
} eeprom_err_t;

eeprom_err_t eeprom_settings_load(uint32_t* reg_buffer, uint16_t buffer_size_words);
eeprom_err_t eeprom_settings_save(const uint32_t* reg_buffer, uint16_t buffer_size_words);

#endif /* EEPROM_STORAGE_H */