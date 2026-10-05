/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Décodage GPS LNAV (IS-GPS-200, §20.3) : synchro sur le préambule 10001011,
 * parité de Hamming (32,26) de chaque mot, puis champs des sous-trames 1, 2, 3 et 4 p.18.
 * Les masques de parité et les positions des champs suivent RTKLIB (T. Takasu, BSD-2-Clause).
 */
#include <string.h>
#include "nav_lnav.h"
#include "gnss_config.h"

#define PI_GPS 3.1415926535898     /* valeur de pi fixée par IS-GPS-200 */
#define P2_5   0.03125
#define P2_19  1.9073486328125e-06
#define P2_24  5.9604644775390625e-08
#define P2_27  7.450580596923828e-09
#define P2_29  1.862645149230957e-09
#define P2_30  9.313225746154785e-10
#define P2_31  4.656612873077393e-10
#define P2_33  1.164153218269348e-10
#define P2_43  1.136868377216160e-13
#define P2_55  2.775557561562891e-17

static uint32_t getbitu(const uint8_t *b, int pos, int len)
{
    uint32_t v = 0;
    int i;
    for (i = pos; i < pos + len; i++) v = (v << 1) | ((b[i / 8] >> (7 - i % 8)) & 1u);
    return v;
}

static int32_t getbits(const uint8_t *b, int pos, int len)
{
    uint32_t v = getbitu(b, pos, len);
    if (len <= 0 || 32 <= len || !(v & (1u << (len - 1)))) return (int32_t)v;
    return (int32_t)(v | (~0u << len));
}

int nav_lnav_word(uint32_t word, uint32_t *data)
{
    static const uint32_t hamming[6] = {
        0xBB1F3480u, 0x5D8F9A40u, 0xAEC7CD00u, 0x5763E680u, 0x6BB1F340u, 0x8B7A89C0u
    };
    uint32_t parity = 0, w;
    int i;

    if (word & 0x40000000u) word ^= 0x3FFFFFC0u;   /* D30* = 1 : données inversées */
    for (i = 0; i < 6; i++) {
        parity <<= 1;
        for (w = (word & hamming[i]) >> 6; w; w >>= 1) parity ^= w & 1u;
    }
    if (parity != (word & 0x3Fu)) return 0;
    *data = (word >> 6) & 0xFFFFFFu;
    return 1;
}

void nav_lnav_init(nav_lnav_t *n, int prn)
{
    memset(n, 0, sizeof(*n));
    n->eph_tmp.prn = n->eph.prn = prn;
}

static void decode_sf1(nav_lnav_t *n, const uint8_t *b)
{
    gps_eph_t *e = &n->eph_tmp;
    int i = 48, iodc0;
    e->week = (int)getbitu(b, i, 10) + GPS_WEEK_ROLLOVER; i += 10 + 2;
    e->sva  = (int)getbitu(b, i, 4);  i += 4;
    e->svh  = (int)getbitu(b, i, 6);  i += 6;
    iodc0   = (int)getbitu(b, i, 2);  i += 2 + 1 + 87;
    e->tgd  = getbits(b, i, 8) * P2_31; i += 8;
    e->iodc = (iodc0 << 8) | (int)getbitu(b, i, 8); i += 8;
    e->toc  = getbitu(b, i, 16) * 16.0; i += 16;
    e->af2  = getbits(b, i, 8) * P2_55; i += 8;
    e->af1  = getbits(b, i, 16) * P2_43; i += 16;
    e->af0  = getbits(b, i, 22) * P2_31;
    n->have_sf1 = 1;
}

static void decode_sf2(nav_lnav_t *n, const uint8_t *b)
{
    gps_eph_t *e = &n->eph_tmp;
    int i = 48;
    e->iode   = (int)getbitu(b, i, 8);         i += 8;
    e->crs    = getbits(b, i, 16) * P2_5;      i += 16;
    e->deltan = getbits(b, i, 16) * P2_43 * PI_GPS; i += 16;
    e->M0     = getbits(b, i, 32) * P2_31 * PI_GPS; i += 32;
    e->cuc    = getbits(b, i, 16) * P2_29;     i += 16;
    e->e      = getbitu(b, i, 32) * P2_33;     i += 32;
    e->cus    = getbits(b, i, 16) * P2_29;     i += 16;
    e->sqrtA  = getbitu(b, i, 32) * P2_19;     i += 32;
    e->toe    = getbitu(b, i, 16) * 16.0;
    n->have_sf2 = e->iode + 1;                 /* mémorise l'IODE (+1 pour être non nul) */
}

static void decode_sf3(nav_lnav_t *n, const uint8_t *b)
{
    gps_eph_t *e = &n->eph_tmp;
    int i = 48;
    e->cic      = getbits(b, i, 16) * P2_29;   i += 16;
    e->omega0   = getbits(b, i, 32) * P2_31 * PI_GPS; i += 32;
    e->cis      = getbits(b, i, 16) * P2_29;   i += 16;
    e->i0       = getbits(b, i, 32) * P2_31 * PI_GPS; i += 32;
    e->crc      = getbits(b, i, 16) * P2_5;    i += 16;
    e->omega    = getbits(b, i, 32) * P2_31 * PI_GPS; i += 32;
    e->omegadot = getbits(b, i, 24) * P2_43 * PI_GPS; i += 24;
    n->have_sf3 = (int)getbitu(b, i, 8) + 1;  i += 8;   /* IODE */
    e->idot     = getbits(b, i, 14) * P2_43 * PI_GPS;
}

static void decode_sf4(nav_lnav_t *n, const uint8_t *b)
{
    int i = 50;
    if (getbitu(b, i, 6) != 56) return;        /* page 18 : ionosphère et UTC */
    i += 6;
    n->iono.a[0] = getbits(b, i, 8) * P2_30; i += 8;
    n->iono.a[1] = getbits(b, i, 8) * P2_27; i += 8;
    n->iono.a[2] = getbits(b, i, 8) * P2_24; i += 8;
    n->iono.a[3] = getbits(b, i, 8) * P2_24; i += 8;
    n->iono.b[0] = getbits(b, i, 8) * 2048.0;  i += 8;
    n->iono.b[1] = getbits(b, i, 8) * 16384.0; i += 8;
    n->iono.b[2] = getbits(b, i, 8) * 65536.0; i += 8;
    n->iono.b[3] = getbits(b, i, 8) * 65536.0;
    n->iono.valid = 1;
}

int nav_lnav_push_bit(nav_lnav_t *n, int bit)
{
    static const uint8_t PRE[8] = {1, 0, 0, 0, 1, 0, 1, 1};
    uint8_t data[30];
    int i, w, pol;

    n->nbits++;
    if (n->nbuf < 302) {
        n->buf[n->nbuf++] = (uint8_t)(bit & 1);
        if (n->nbuf < 302) return 0;
    } else {
        memmove(n->buf, n->buf + 1, 301);
        n->buf[301] = (uint8_t)(bit & 1);
    }

    /* préambule, dans un sens ou dans l'autre */
    for (pol = 0; pol < 2; pol++) {
        for (i = 0; i < 8 && (n->buf[2 + i] ^ pol) == PRE[i]; i++) ;
        if (i == 8) break;
    }
    if (pol == 2) return 0;

    for (w = 0; w < 10; w++) {
        uint32_t word = 0, d;
        for (i = 0; i < 32; i++) word = (word << 1) | n->buf[30 * w + i];
        if (!nav_lnav_word(word, &d)) return 0;
        data[3 * w] = (uint8_t)(d >> 16);
        data[3 * w + 1] = (uint8_t)(d >> 8);
        data[3 * w + 2] = (uint8_t)d;
    }
    {
        const int sfid = (int)getbitu(data, 43, 3);
        double tow = getbitu(data, 24, 17) * 6.0 - 6.0;    /* TOW du HOW = début de la sous-trame suivante */
        if (sfid < 1 || sfid > 5) return 0;
        if (tow < 0.0) tow += 604800.0;
        n->sfid = sfid;
        n->tow = tow;
        n->sf_first_bit = n->nbits - 300;

        switch (sfid) {
        case 1: decode_sf1(n, data); break;
        case 2: decode_sf2(n, data); break;
        case 3: decode_sf3(n, data); break;
        case 4: decode_sf4(n, data); break;
        default: break;
        }
        /* éphémérides complètes et cohérentes (même IODE dans 2 et 3, = 8 bits de l'IODC) */
        if (n->have_sf1 && n->have_sf2 && n->have_sf2 == n->have_sf3 &&
            (n->eph_tmp.iodc & 0xFF) == n->eph_tmp.iode) {
            n->eph = n->eph_tmp;
            n->eph.valid = 1;
        }
        return sfid;
    }
}
