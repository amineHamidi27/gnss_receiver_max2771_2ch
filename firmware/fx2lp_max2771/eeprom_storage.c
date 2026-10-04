/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 * Based on max2771_fx2lp by Jean-Michel Friedt (GPL-3.0), https://github.com/jmfriedt/max2771_fx2lp,
 * the Pocket SDR front-end protocol by Tomoji Takasu, https://github.com/tomojitakasu/PocketSDR,
 * and fx2lib (LGPL-2.1), https://github.com/djmuhlestein/fx2lib
 */

#include "eeprom_storage.h"
#include <fx2regs.h>
#include <delay.h>

/*
 * Accès I2C à l'EEPROM avec timeout à chaque étape.
 * Les routines de fx2lib (i2c_write / i2c_read) bouclent sans fin sur une erreur de bus
 * et démarrent une transaction pendant qu'un STOP est encore en cours : avec l'EEPROM
 * réellement présente à 0x51 (cavalier J6), le firmware se bloquait au démarrage.
 * Adressage toujours sur 2 octets (AT24C128), indépendant de la détection du boot ROM.
 */
#define I2C_TMO 0xFE

static BYTE i2c_wait_done(void) {
    WORD n;
    for (n = 0; n < 20000; n++) {
        BYTE s = I2CS;
        if (s & (bmDONE | bmBERR)) return s;
    }
    return I2C_TMO;
}

static void i2c_wait_stop_clear(void) {
    WORD n;
    for (n = 0; n < 20000 && (I2CS & bmSTOP); n++) ;
}

static void i2c_send_stop(void) {
    I2CS |= bmSTOP;
    i2c_wait_stop_clear();
}

#define I2C_OK(s) ((s) != I2C_TMO && ((s) & bmACK) && !((s) & bmBERR))

static BYTE i2c_start(BYTE rd) {
    i2c_wait_stop_clear();                       /* un START est ignoré tant qu'un STOP est en cours */
    I2CS |= bmSTART;
    I2DAT = (EEPROM_I2C_ADDR << 1) | rd;
    return i2c_wait_done();
}

static BYTE i2c_send(BYTE b) {
    I2DAT = b;
    return i2c_wait_done();
}

static BOOL ee_read(WORD mem, BYTE *buf, WORD n) {
    BYTE s;
    WORD i;
    if (n == 0) return TRUE;
    s = i2c_start(0);
    if (I2C_OK(s)) s = i2c_send(mem >> 8);
    if (I2C_OK(s)) s = i2c_send(mem & 0xFF);
    if (I2C_OK(s)) s = i2c_start(1);
    if (!I2C_OK(s)) { i2c_send_stop(); return FALSE; }
    if (n == 1) I2CS |= bmLASTRD;
    s = I2DAT;                                   /* lecture factice : lance le premier octet */
    for (i = 0; i < n; i++) {
        s = i2c_wait_done();
        if (s == I2C_TMO || (s & bmBERR)) { i2c_send_stop(); return FALSE; }
        if (i == n - 2) I2CS |= bmLASTRD;
        if (i == n - 1) I2CS |= bmSTOP;
        buf[i] = I2DAT;
    }
    i2c_wait_stop_clear();
    return TRUE;
}

static BOOL ee_write_page(WORD mem, const BYTE *buf, BYTE n) {
    BYTE s, k, polls;
    s = i2c_start(0);
    if (I2C_OK(s)) s = i2c_send(mem >> 8);
    if (I2C_OK(s)) s = i2c_send(mem & 0xFF);
    for (k = 0; k < n && I2C_OK(s); k++) s = i2c_send(buf[k]);
    i2c_send_stop();
    if (!I2C_OK(s)) return FALSE;
    for (polls = 0; polls < 20; polls++) {        /* fin du cycle d'écriture interne (ACK polling) */
        delay(1);
        s = i2c_start(0);
        i2c_send_stop();
        if (I2C_OK(s)) return TRUE;
    }
    return FALSE;
}

static BOOL ee_write(WORD mem, const BYTE *buf, WORD n) {
    while (n) {
        BYTE chunk = 64 - (mem & 63);            /* ne pas franchir une page de 64 octets */
        if (chunk > n) chunk = (BYTE)n;
        if (!ee_write_page(mem, buf, chunk)) return FALSE;
        mem += chunk; buf += chunk; n -= chunk;
    }
    return TRUE;
}

eeprom_err_t eeprom_settings_load(uint32_t* reg_buffer, uint16_t buffer_size_words) {
    uint32_t header;

    if (reg_buffer == NULL) return EEPROM_ERR_NO_VALID_DATA;

    if (!ee_read(EEPROM_HEADER_ADDR, (BYTE *)&header, 4)) {
        return EEPROM_ERR_I2C;
    }

    if (header == EEPROM_SETTINGS_HEADER_1CH) {
        if (!ee_read(EEPROM_SETTINGS_ADDR, (BYTE *)reg_buffer, (buffer_size_words / 2U) * 4U)) {
            return EEPROM_ERR_I2C;
        }
        return EEPROM_OK_LEGACY_1CH;
    }
    if (header != EEPROM_SETTINGS_HEADER) {
        return EEPROM_ERR_NO_VALID_DATA;
    }

    if (!ee_read(EEPROM_SETTINGS_ADDR, (BYTE *)reg_buffer, buffer_size_words * 4U)) {
        return EEPROM_ERR_I2C;
    }

    return EEPROM_OK;
}

eeprom_err_t eeprom_settings_save(const uint32_t* reg_buffer, uint16_t buffer_size_words) {
    uint32_t header  = EEPROM_SETTINGS_HEADER;
    uint32_t invalid = 0xFFFFFFFFul;

    if (reg_buffer == NULL) return EEPROM_ERR_NO_VALID_DATA;

    /* invalider l'en-tete, ecrire les registres, puis valider : une ecriture
       interrompue ne laisse jamais un en-tete valide sur des donnees partielles */
    if (!ee_write(EEPROM_HEADER_ADDR, (const BYTE *)&invalid, 4)) {
        return EEPROM_ERR_I2C;
    }
    if (!ee_write(EEPROM_SETTINGS_ADDR, (const BYTE *)reg_buffer, buffer_size_words * 4U)) {
        return EEPROM_ERR_I2C;
    }
    if (!ee_write(EEPROM_HEADER_ADDR, (const BYTE *)&header, 4)) {
        return EEPROM_ERR_I2C;
    }

    return EEPROM_OK;
}
