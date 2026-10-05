/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#include <math.h>
#include <string.h>
#include "nav_encode.h"
#include "gnss_config.h"

#define PI_GPS 3.1415926535898

static void setbitu(uint8_t *b, int pos, int len, uint32_t v)
{
    int i;
    for (i = 0; i < len; i++) {
        const int p = pos + i, bit = (v >> (len - 1 - i)) & 1u;
        if (bit) b[p / 8] |= (uint8_t)(0x80u >> (p % 8));
        else     b[p / 8] &= (uint8_t)~(0x80u >> (p % 8));
    }
}

static void setbits(uint8_t *b, int pos, int len, double val, double scale)
{
    const long long q = llround(val / scale);
    setbitu(b, pos, len, (uint32_t)(q & ((len == 32) ? 0xFFFFFFFFll : ((1ll << len) - 1))));
}

static uint32_t parity6(uint32_t word)
{
    static const uint32_t hamming[6] = {
        0xBB1F3480u, 0x5D8F9A40u, 0xAEC7CD00u, 0x5763E680u, 0x6BB1F340u, 0x8B7A89C0u
    };
    uint32_t p = 0, w;
    int i;
    for (i = 0; i < 6; i++) {
        p <<= 1;
        for (w = (word & hamming[i]) >> 6; w; w >>= 1) p ^= w & 1u;
    }
    return p;
}

void nav_encode_subframe(const gps_eph_t *e, int sfid, double tow_start, uint8_t bits[300],
                         int *d29, int *d30)
{
    uint8_t d[30];
    int w, i;
    double tnext = tow_start + 6.0;

    memset(d, 0, sizeof(d));
    if (tnext >= 604800.0) tnext -= 604800.0;
    setbitu(d, 0, 8, 0x8B);
    setbitu(d, 24, 17, (uint32_t)(tnext / 6.0));
    setbitu(d, 43, 3, (uint32_t)sfid);

    switch (sfid) {
    case 1:
        setbitu(d, 48, 10, (uint32_t)(e->week % 1024));
        setbitu(d, 60, 4, (uint32_t)e->sva);
        setbitu(d, 64, 6, (uint32_t)e->svh);
        setbitu(d, 70, 2, (uint32_t)(e->iodc >> 8));
        setbits(d, 160, 8, e->tgd, pow(2, -31));
        setbitu(d, 168, 8, (uint32_t)(e->iodc & 0xFF));
        setbitu(d, 176, 16, (uint32_t)(e->toc / 16.0));
        setbits(d, 192, 8, e->af2, pow(2, -55));
        setbits(d, 200, 16, e->af1, pow(2, -43));
        setbits(d, 216, 22, e->af0, pow(2, -31));
        break;
    case 2:
        setbitu(d, 48, 8, (uint32_t)e->iode);
        setbits(d, 56, 16, e->crs, pow(2, -5));
        setbits(d, 72, 16, e->deltan, pow(2, -43) * PI_GPS);
        setbits(d, 88, 32, e->M0, pow(2, -31) * PI_GPS);
        setbits(d, 120, 16, e->cuc, pow(2, -29));
        setbits(d, 136, 32, e->e, pow(2, -33));
        setbits(d, 168, 16, e->cus, pow(2, -29));
        setbits(d, 184, 32, e->sqrtA, pow(2, -19));
        setbitu(d, 216, 16, (uint32_t)(e->toe / 16.0));
        break;
    case 3:
        setbits(d, 48, 16, e->cic, pow(2, -29));
        setbits(d, 64, 32, e->omega0, pow(2, -31) * PI_GPS);
        setbits(d, 96, 16, e->cis, pow(2, -29));
        setbits(d, 112, 32, e->i0, pow(2, -31) * PI_GPS);
        setbits(d, 144, 16, e->crc, pow(2, -5));
        setbits(d, 160, 32, e->omega, pow(2, -31) * PI_GPS);
        setbits(d, 192, 24, e->omegadot, pow(2, -43) * PI_GPS);
        setbitu(d, 216, 8, (uint32_t)e->iode);
        setbits(d, 224, 14, e->idot, pow(2, -43) * PI_GPS);
        break;
    default:
        break;
    }

    for (w = 0; w < 10; w++) {
        const uint32_t data = ((uint32_t)d[3 * w] << 16) | ((uint32_t)d[3 * w + 1] << 8) | d[3 * w + 2];
        const uint32_t word = ((uint32_t)*d29 << 31) | ((uint32_t)*d30 << 30) | (data << 6);
        const uint32_t par = parity6(word);
        const uint32_t tx = ((*d30 ? data ^ 0xFFFFFFu : data) << 6) | par;
        for (i = 0; i < 30; i++) bits[30 * w + i] = (uint8_t)((tx >> (29 - i)) & 1u);
        *d29 = (int)((tx >> 1) & 1u);
        *d30 = (int)(tx & 1u);
    }
}

void synth_eph(int k, int week, double toe, gps_eph_t *e)
{
    const int plane = k / 4, slot = k % 4;
    memset(e, 0, sizeof(*e));
    e->valid = 1;
    e->prn = k + 1;
    e->week = week;
    e->toe = e->toc = toe;
    e->iode = 10 + k;
    e->iodc = e->iode;
    e->sqrtA = 5153.65;
    e->e = 0.004 + 0.001 * slot;
    e->i0 = 55.0 * M_PI / 180.0 + 0.01 * plane;
    e->omega0 = (plane * 60.0 - 170.0) * M_PI / 180.0;
    e->omega = (0.3 + 0.2 * slot) * M_PI / 4.0;
    e->M0 = (slot * 90.0 + plane * 15.0 - 180.0) * M_PI / 180.0;
    e->deltan = 4.5e-9;
    e->omegadot = -8.0e-9;
    e->idot = 1.0e-10;
    e->cuc = 1.0e-6; e->cus = 8.0e-6; e->crc = 200.0; e->crs = 20.0; e->cic = 1.0e-7; e->cis = -5.0e-8;
    e->af0 = 1.0e-5 * (k % 5 - 2);
    e->af1 = 1.0e-12;
}
