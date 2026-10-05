/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Configuration des MAX2771 par le bus 3 fils, depuis le STM32.
 * Trame d'écriture : adresse 12 bits, bit R/W = 0, 3 bits à 0, puis 32 bits de données,
 * MSB d'abord, CSN à 0 pendant la trame.
 * Positions des champs : table MAX2771_field de Pocket SDR (T. Takasu, BSD-2-Clause),
 * src/sdr_conf.c.
 */
#include "max2771.h"
#include "platform.h"

/* registres de départ : configuration L1 validée sur la carte avec Pocket SDR (24 MHz, I/Q) */
static const uint32_t REG_L1[MAX2771_NREG] = {
    0xBEA41797u, 0x28550288u, 0x0E9F31DCu, 0x69888008u,
    0x0CD22C80u, 0x00000070u, 0x08000000u, 0x00000000u,
    0x01E0F281u, 0x00000002u, 0x00000004u
};

uint32_t max2771_set_field(uint32_t reg, int nbit, int pos, uint32_t val)
{
    const uint32_t mask = ((nbit >= 32) ? 0xFFFFFFFFu : ((1u << nbit) - 1u)) << pos;
    return (reg & ~mask) | ((val << pos) & mask);
}

static void bit_out(uint32_t b)
{
    plat_spi_sdata((int)(b & 1u));
    plat_delay_us(1);
    plat_spi_sclk(1);
    plat_delay_us(1);
    plat_spi_sclk(0);
}

void max2771_write(int ch, uint8_t addr, uint32_t val)
{
    int i;
    plat_spi_sclk(0);
    plat_spi_csn(ch, 0);
    plat_delay_us(1);
    for (i = 11; i >= 0; i--) bit_out((uint32_t)addr >> i);
    bit_out(0);                                   /* écriture */
    for (i = 0; i < 3; i++) bit_out(0);
    for (i = 31; i >= 0; i--) bit_out(val >> i);
    plat_delay_us(1);
    plat_spi_csn(ch, 1);
    plat_delay_us(2);
}

void max2771_config_l1(int ch)
{
    uint32_t r[MAX2771_NREG];
    int i;

    for (i = 0; i < MAX2771_NREG; i++) r[i] = REG_L1[i];

    if (ch == 0) {
        /* horloge ADC = 24 MHz x1 (REFDIV=3) x 341/(4096-2437+341) = 4,092 MHz */
        r[3]  = max2771_set_field(r[3], 3, 29, 3);     /* REFDIV x1 */
        r[7]  = max2771_set_field(r[7], 1, 2, 0);      /* ADCCLK : diviseur entier utilisé */
        r[7]  = max2771_set_field(r[7], 1, 3, 1);      /* FCLKIN : diviseur fractionnaire actif */
        r[10] = max2771_set_field(r[10], 12, 16, 341); /* ADCCLK_L_CNT */
        r[10] = max2771_set_field(r[10], 12, 4, 2437); /* ADCCLK_M_CNT */
        r[10] = max2771_set_field(r[10], 1, 3, 0);     /* PREFRACDIV_SEL : bypass */
        r[10] = max2771_set_field(r[10], 1, 2, 1);     /* CLKOUT_SEL : horloge ADC sur CLKOUT */
    } else {
        /* U2 : seules LNAIN_LO / MIXIN_LO sont câblées (LNAIN_HI à la masse) */
        r[0]  = max2771_set_field(r[0], 2, 15, 1);     /* LNAMODE bande basse */
        r[0]  = max2771_set_field(r[0], 2, 13, 1);     /* MIXERMODE bande basse */
        r[3]  = max2771_set_field(r[3], 1, 28, 0);     /* LOBAND L1 */
        r[3]  = max2771_set_field(r[3], 1, 24, 0);     /* REFOUTEN : pas de sortie horloge */
        r[7]  = max2771_set_field(r[7], 1, 28, 1);     /* EXTADCCLK : ADC_CLKIN = CLKOUT de U1 */
    }
    for (i = 0; i < MAX2771_NREG; i++) max2771_write(ch, (uint8_t)i, r[i]);
}
