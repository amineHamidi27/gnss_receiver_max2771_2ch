/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 * Based on max2771_fx2lp by Jean-Michel Friedt (GPL-3.0), https://github.com/jmfriedt/max2771_fx2lp,
 * the Pocket SDR front-end protocol by Tomoji Takasu, https://github.com/tomojitakasu/PocketSDR,
 * and fx2lib (LGPL-2.1), https://github.com/djmuhlestein/fx2lib
 */

#include "max2771.h"
#include "board.h"

#define CSN1_PIN  0U
#define CSN2_PIN  1U
#define STAT1_PIN 5U /* CH1 = LOCK_A on PD5 (per schematic) */
#define STAT2_PIN 4U /* CH2 = LOCK_B on PD4 (per schematic) */

struct max2771_inst {
    max2771_channel_t channel;
    uint8_t           cs_pin;
    uint8_t           stat_pin;
};

static const uint32_t __code default_settings[MAX2771_CH_COUNT][MAX2771_MAX_REGISTERS] = {
#if defined(CH2_L2_TEST) || defined(FW_L1L2)
    {   /* same CH1 as conf/pocket_L1L6_12MHz.conf: I-only, IF 3 MHz, bandpass 3 MHz / 4.2 MHz, F_ADC 12 MHz */
        0xBEA41BD7UL, 0x20550288UL, 0x0E9F21DCUL, 0x49888008UL, /* CONF1: FCEN=111 FCENX=1 ; CONF2: IQEN=0 ; REFDIV=1/2 */
        0x0CCBEC80UL, 0x00000070UL, 0x08000000UL, 0x00000000UL, /* DIV: NDIV=26207 RDIV=400 -> 1572.42 MHz ; FDIV=0 */
        0x01E0F281UL, 0x00000002UL, 0x00000004UL
    },
#else
    {
        0xBEA41797UL, 0x28550288UL, 0x0E9F31DCUL, 0x69888008UL, /* CONF3: PGAQEN=1 (IQEN=1) ; PLLCONF: INT_PLL=1 (integer-N, bruit de phase min) */
        0x0CD22C80UL, 0x00000070UL, 0x08000000UL, 0x00000000UL, /* DIV: NDIV=26257 RDIV=400 -> 1575.42 MHz ; FDIV=0 */
        0x01E0F281UL, 0x00000002UL, 0x00000004UL
    },
#endif
#if defined(FW_L1L2)
    {   /* CH2 L2, same scheme as CH1: I-only, IF 3 MHz, bandpass 3 MHz / 4.2 MHz (conf/pocket_L2L2_12MHz.conf) */
        0xBEA4BBD7UL, 0x20550288UL, 0x0E9F21DCUL, 0x78888008UL, /* CONF1: low-band LNA/mixer, FCEN=111 FCENX=1 ; IQEN=0 */
        0x00FF2140UL, 0x00000070UL, 0x08000000UL, 0x10000000UL, /* DIV: NDIV=2041 RDIV=40 -> 1224.60 MHz (L2 - 3 MHz) */
        0x01E0F281UL, 0x00000002UL, 0x00000004UL
    }
#elif defined(CH2_L2_TEST)
    {
        0xBEA4A011UL, 0x28550288UL, 0x0E9F31DCUL, 0x78888008UL, /* CONF1: FBW=2 (4.2 MHz lowpass) ; PLLCONF: INT_PLL=1 */
        0x007FE0A0UL, 0x00000070UL, 0x08000000UL, 0x10000000UL, /* DIV: NDIV=1023 RDIV=20 -> 1227.60 MHz (L2) ; FDIV=0 */
        0x01E0F281UL, 0x00000002UL, 0x00000004UL
    }
#else
    {
        0xBEA4A019UL, 0x28550288UL, 0x0E9F31DCUL, 0x78888008UL, /* PLLCONF: INT_PLL=1 (integer-N) */
        0x03D46500UL, 0x00000070UL, 0x08000000UL, 0x10000000UL, /* DIV: NDIV=7843 RDIV=160 -> 1176.45 MHz (L5) ; FDIV=0 */
        0x01E0F281UL, 0x00000002UL, 0x00000004UL
    }
#endif
};

static void max2771_write_header(uint16_t addr, uint8_t mode) {
    int8_t i;
    for (i = 11; i >= 0; i--) {
        board_spi_write_bit((pin_state_t)((addr >> i) & 1U));
    }
    board_spi_write_bit((pin_state_t)mode); /* 0=write, 1=read */
    for (i = 0; i < 3; i++) {
        board_spi_write_bit(PIN_LOW);
    }
    board_delay_cycles(SCLK_DELAY_CYCLES);
}

max2771_handle_t max2771_create(max2771_channel_t channel) {
    static struct max2771_inst __xdata instances[MAX2771_CH_COUNT];
    
    if (channel >= MAX2771_CH_COUNT) {
        return NULL;
    }
    
    max2771_handle_t inst = &instances[channel];
    inst->channel = channel;
    
    if (channel == MAX2771_CH1) {
        inst->cs_pin   = CSN1_PIN;
        inst->stat_pin = STAT1_PIN;
    } else {
        inst->cs_pin   = CSN2_PIN;
        inst->stat_pin = STAT2_PIN;
    }
    
    board_d_init_output(inst->cs_pin);
    board_d_write(inst->cs_pin, PIN_HIGH);
    
    return inst;
}

void max2771_destroy(max2771_handle_t handle) {
    /* Static allocation: nothing to free */
    (void)handle;
}

max2771_err_t max2771_write_register(max2771_handle_t handle, uint8_t addr, uint32_t value) {
    int8_t i;
    
    if (handle == NULL) return MAX2771_ERR_NULL_HANDLE;
    if (addr >= MAX2771_MAX_REGISTERS) return MAX2771_ERR_INVALID_ADDR;
    
    board_d_write(handle->cs_pin, PIN_LOW);
    max2771_write_header(addr, 0);
    
    for (i = 31; i >= 0; i--) {
        board_spi_write_bit((pin_state_t)((value >> i) & 1U));
    }
    
    board_d_write(handle->cs_pin, PIN_HIGH);
    return MAX2771_OK;
}

max2771_err_t max2771_read_register(max2771_handle_t handle, uint8_t addr, uint32_t* out_value) {
    int8_t i;
    uint32_t val = 0;
    
    if (handle == NULL) return MAX2771_ERR_NULL_HANDLE;
    if (addr >= MAX2771_MAX_REGISTERS) return MAX2771_ERR_INVALID_ADDR;
    if (out_value == NULL) return MAX2771_ERR_NULL_HANDLE;
    
    board_d_write(handle->cs_pin, PIN_LOW);
    max2771_write_header(addr, 1);
    
    for (i = 31; i >= 0; i--) {
        val <<= 1;
        val |= (board_spi_read_bit() == PIN_HIGH) ? 1U : 0U;
    }
    
    board_d_write(handle->cs_pin, PIN_HIGH);
    *out_value = val;
    return MAX2771_OK;
}

max2771_err_t max2771_load_defaults(max2771_handle_t handle) {
    uint8_t i;
    max2771_err_t err;
    
    if (handle == NULL) return MAX2771_ERR_NULL_HANDLE;
    
    for (i = 0; i < MAX2771_MAX_REGISTERS; i++) {
        err = max2771_write_register(handle, i, default_settings[handle->channel][i]);
        if (err != MAX2771_OK) return err;
    }
    return MAX2771_OK;
}

max2771_err_t max2771_apply_preset(max2771_handle_t handle, const uint32_t* reg_values, uint8_t count) {
    uint8_t i;
    max2771_err_t err;
    
    if (handle == NULL) return MAX2771_ERR_NULL_HANDLE;
    if (reg_values == NULL) return MAX2771_ERR_NULL_HANDLE;
    
    for (i = 0; i < count && i < MAX2771_MAX_REGISTERS; i++) {
        err = max2771_write_register(handle, i, reg_values[i]);
        if (err != MAX2771_OK) return err;
    }
    return MAX2771_OK;
}

pin_state_t max2771_get_lock_status(max2771_handle_t handle) {
    if (handle == NULL) return PIN_LOW;
    return board_d_read(handle->stat_pin);
}