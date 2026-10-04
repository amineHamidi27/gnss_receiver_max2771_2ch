/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 * Based on max2771_fx2lp by Jean-Michel Friedt (GPL-3.0), https://github.com/jmfriedt/max2771_fx2lp,
 * the Pocket SDR front-end protocol by Tomoji Takasu, https://github.com/tomojitakasu/PocketSDR,
 * and fx2lib (LGPL-2.1), https://github.com/djmuhlestein/fx2lib
 */

/*
 * Firmware de test du bus I2C (EEPROM) du FX2LP, avec timeout à chaque étape.
 * Chargé en RAM : cycfx2prog prg:build/i2c_test.ihx run   (apparaît en 04b4:1004)
 * Piloté par tools/fx2_i2c_test.py :
 *   0xB1 IN  (8 o)   : scan 0x50..0x57, I2CS après l'octet d'adresse
 *   0xB2 IN  (1+n o) : lecture  wIndex=adresse I2C, wValue=adresse mémoire -> [statut, données...]
 *   0xB3 IN  (6 o)   : écriture wIndex=(valeur<<8)|adresse I2C, wValue=adresse mémoire
 *                      -> [I2CS adr, I2CS haut, I2CS bas, I2CS donnée, polls (x0,1 ms), 0]
 *   0xB4 IN  (1 o)   : I2CS courant ; 0xB5 OUT wValue=1 -> 400 kHz, 0 -> 100 kHz
 */
#include <fx2regs.h>
#include <fx2macros.h>
#include <delay.h>
#include <autovector.h>
#include <setupdat.h>
#include <eputils.h>

#define SYNCDELAY SYNCDELAY4
#define TMO 0xFE        /* statut renvoyé en cas de timeout */

volatile __bit got_sud = FALSE;

static BYTE wait_done(void) {
    WORD n;
    for (n = 0; n < 20000; n++) {
        BYTE s = I2CS;
        if (s & (bmDONE | bmBERR)) return s;
    }
    return TMO;
}

static void i2c_stop(void) {
    WORD n;
    I2CS |= bmSTOP;
    for (n = 0; n < 20000 && (I2CS & bmSTOP); n++) ;
}

static void wait_stop_clear(void) {
    WORD n;
    for (n = 0; n < 20000 && (I2CS & bmSTOP); n++) ;
}

static BYTE start_addr(BYTE a7, BYTE rd) {
    wait_stop_clear();                           /* un START est ignoré tant qu'un STOP est en cours */
    I2CS |= bmSTART;
    I2DAT = (a7 << 1) | rd;
    return wait_done();
}

static BYTE send(BYTE b) {
    I2DAT = b;
    return wait_done();
}

#define OK(s) ((s) != TMO && ((s) & bmACK) && !((s) & bmBERR))

static void do_scan(void) {
    BYTE a;
    for (a = 0; a < 8; a++) {
        EP0BUF[a] = start_addr(0x50 + a, 0);
        i2c_stop();
    }
    EP0BCH = 0; EP0BCL = 8;
}

static void do_read(BYTE a7, WORD mem, BYTE n) {
    BYTE s, i;
    if (n > 32) n = 32;
    s = start_addr(a7, 0);
    if (OK(s)) s = send(mem >> 8);
    if (OK(s)) s = send(mem & 0xFF);
    if (OK(s)) s = start_addr(a7, 1);
    if (!OK(s)) {
        i2c_stop();
        EP0BUF[0] = s; EP0BCH = 0; EP0BCL = 1;
        return;
    }
    if (n == 1) I2CS |= bmLASTRD;
    i = I2DAT;                                   /* lecture factice : lance le 1er octet */
    for (i = 0; i < n; i++) {
        s = wait_done();
        if (s == TMO || (s & bmBERR)) { i2c_stop(); break; }
        if (i == n - 2) I2CS |= bmLASTRD;
        if (i == n - 1) I2CS |= bmSTOP;
        EP0BUF[1 + i] = I2DAT;
    }
    wait_stop_clear();
    EP0BUF[0] = s;
    EP0BCH = 0; EP0BCL = 1 + i;
}

static void do_write(BYTE a7, WORD mem, BYTE val) {
    BYTE s, k;
    WORD polls;
    for (k = 0; k < 6; k++) EP0BUF[k] = 0;
    s = start_addr(a7, 0);  EP0BUF[0] = s;
    if (OK(s)) { s = send(mem >> 8);   EP0BUF[1] = s; }
    if (OK(s)) { s = send(mem & 0xFF); EP0BUF[2] = s; }
    if (OK(s)) { s = send(val);        EP0BUF[3] = s; }
    i2c_stop();
    if (OK(s)) {                                 /* ACK polling : fin du cycle d'écriture */
        for (polls = 1; polls < 200; polls++) {
            delay(1);
            s = start_addr(a7, 0);
            i2c_stop();
            if (OK(s)) break;
        }
        EP0BUF[4] = (BYTE)polls;
    }
    EP0BCH = 0; EP0BCL = 6;
}

static BYTE last_write[6];

/* 0xB6 OUT : écriture d'une page (<= 64 o, sans franchir une page) ; statut via 0xB7 IN */
static void do_write_page(BYTE a7, WORD mem, BYTE n) {
    BYTE s, k;
    WORD polls;
    EP0BCH = 0; EP0BCL = 0;                       /* arme EP0 pour la phase de données */
    while (EP0CS & bmEPBUSY) ;
    for (k = 0; k < 6; k++) last_write[k] = 0;
    s = start_addr(a7, 0);       last_write[0] = s;
    if (OK(s)) { s = send(mem >> 8);   last_write[1] = s; }
    if (OK(s)) { s = send(mem & 0xFF); last_write[2] = s; }
    for (k = 0; k < n && OK(s); k++) s = send(EP0BUF[k]);
    last_write[3] = s;
    i2c_stop();
    if (OK(s)) {
        for (polls = 1; polls < 200; polls++) {
            delay(1);
            s = start_addr(a7, 0);
            i2c_stop();
            if (OK(s)) break;
        }
        last_write[4] = (BYTE)polls;
    }
    last_write[5] = k;
}

BOOL handle_vendorcommand(BYTE cmd) {
    WORD val = SETUPDAT[2] | ((WORD)SETUPDAT[3] << 8);
    BYTE idx_lo = SETUPDAT[4], idx_hi = SETUPDAT[5], len = SETUPDAT[6];
    switch (cmd) {
        case 0xB1: do_scan(); return TRUE;
        case 0xB2: do_read(idx_lo, val, len ? len - 1 : 1); return TRUE;
        case 0xB3: do_write(idx_lo, val, idx_hi); return TRUE;
        case 0xB4: EP0BUF[0] = I2CS; EP0BCH = 0; EP0BCL = 1; return TRUE;
        case 0xB5: I2CTL = val ? 0x01 : 0x00; EP0BCH = EP0BCL = 0; return TRUE;
        case 0xB6: do_write_page(idx_lo, val, len > 64 ? 64 : len); return TRUE;
        case 0xB7: { BYTE k; for (k = 0; k < 6; k++) EP0BUF[k] = last_write[k]; EP0BCH = 0; EP0BCL = 6; } return TRUE;
    }
    return FALSE;
}

BOOL handle_get_interface(BYTE ifc, BYTE *alt) { if (ifc == 0) { *alt = 0; return TRUE; } return FALSE; }
BOOL handle_set_interface(BYTE ifc, BYTE alt) { return ifc == 0 && alt == 0; }
BYTE handle_get_configuration(void) { return 1; }
BOOL handle_set_configuration(BYTE cfg) { return cfg == 1; }
BOOL handle_get_descriptor(void) { return FALSE; }

void sudav_isr(void) __interrupt (SUDAV_ISR) { got_sud = TRUE; CLEAR_SUDAV(); }
void usbreset_isr(void) __interrupt (USBRESET_ISR) { handle_hispeed(FALSE); CLEAR_USBRESET(); }
void hispeed_isr(void) __interrupt (HISPEED_ISR) { handle_hispeed(TRUE); CLEAR_HISPEED(); }

void main(void) {
    RENUMERATE_UNCOND();
    SETCPUFREQ(CLK_48M);
    USE_USB_INTS();
    ENABLE_SUDAV();
    ENABLE_HISPEED();
    ENABLE_USBRESET();
    EA = 1;
    I2CTL = 0x00;                                /* 100 kHz */
    while (TRUE) {
        if (got_sud) { got_sud = FALSE; handle_setupdata(); }
    }
}
