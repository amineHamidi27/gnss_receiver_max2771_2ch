/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Tests unitaires sur PC : code C/A, empaquetage, corrélateur, LNAV, position.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ca_code.h"
#include "sample_pack.h"
#include "carrier.h"
#include "code_replica.h"
#include "correlator.h"
#include "bitops.h"
#include "nav_lnav.h"
#include "pvt.h"
#include "coordinates.h"
#include "atmosphere.h"
#include "nav_encode.h"

static int fails = 0;
#define CHECK(c, ...) do { if (c) printf("ok    "); else { printf("ÉCHEC "); fails++; } printf(__VA_ARGS__); printf("\n"); } while (0)

static void test_ca(void)
{
    /* 10 premiers chips en octal (IS-GPS-200 table 3-Ia) */
    static const int oct[5] = {01440, 01620, 01710, 01744, 01133};
    uint8_t c[1023];
    int prn, i, ok = 1;
    for (prn = 1; prn <= 5; prn++) {
        int v = 0;
        ca_code_gen(prn, c);
        for (i = 0; i < 10; i++) v = (v << 1) | c[i];
        if (v != oct[prn - 1]) ok = 0;
    }
    CHECK(ok, "code C/A : 10 premiers chips des PRN 1 à 5");
}

static void test_pack(void)
{
    uint8_t raw[64];
    uint32_t ia[2], qa[2], ib[2], qb[2];
    pack_out_t po = { ia, qa, ib, qb };
    int k, ok = 1;
    srand(1);
    for (k = 0; k < 64; k++) raw[k] = (uint8_t)rand();
    sample_pack(raw, 64, &po);
    for (k = 0; k < 64; k++) {
        if (bit_get(ia, (uint32_t)k) != ((raw[k] >> 1) & 1u)) ok = 0;
        if (bit_get(qa, (uint32_t)k) != (((raw[k] >> 3) & 1u) ^ 1u)) ok = 0;
        if (bit_get(ib, (uint32_t)k) != ((raw[k] >> 5) & 1u)) ok = 0;
        if (bit_get(qb, (uint32_t)k) != (((raw[k] >> 7) & 1u) ^ 1u)) ok = 0;
    }
    CHECK(ok, "empaquetage DCMI -> flux de bits (4 voies)");
}

/* corrélateur 1 bit comparé à un calcul direct échantillon par échantillon */
static void test_corr(void)
{
    static uint32_t si[200], sq[200], cw[GNSS_WIN_WORDS], sw[GNSS_WIN_WORDS];
    static code_replica_t rep;
    const uint32_t n = 4093, sbit = 37;
    const double f = 1234.5;
    corr_t c;
    int32_t ref[6] = {0};
    uint32_t k;
    int j = 2, ok;
    for (k = 0; k < 200; k++) { si[k] = (uint32_t)rand() ^ ((uint32_t)rand() << 16); sq[k] = (uint32_t)rand() ^ ((uint32_t)rand() << 16); }
    carrier_gen(f, GNSS_FS_HZ, GNSS_WIN_MAX, cw, sw);
    code_replica_gen(&rep, 7, GNSS_FS_HZ);
    correlate_epl(si, sq, sbit, n, cw, sw, rep.rep[j], CODE_MARGIN + 2, CODE_MARGIN, CODE_MARGIN - 2, &c);
    for (k = 0; k < n; k++) {
        const int I = bit_get(si, sbit + k) ? -1 : 1, Q = bit_get(sq, sbit + k) ? -1 : 1;
        const int co = bit_get(cw, k) ? -1 : 1, s = bit_get(sw, k) ? -1 : 1;
        const int bi = I * co + Q * s, bq = Q * co - I * s;
        const int off[3] = {CODE_MARGIN + 2, CODE_MARGIN, CODE_MARGIN - 2};
        int m;
        for (m = 0; m < 3; m++) {
            const int x = bit_get(rep.rep[j], off[m] + k) ? -1 : 1;
            ref[2 * m] += bi * x / 2;
            ref[2 * m + 1] += bq * x / 2;
        }
    }
    ok = c.ie == ref[0] && c.qe == ref[1] && c.ip == ref[2] && c.qp == ref[3] && c.il == ref[4] && c.ql == ref[5];
    CHECK(ok, "corrélateur bit à bit = calcul direct (IP %d/%d, QL %d/%d)", c.ip, ref[2], c.ql, ref[5]);
}

static void test_nav(void)
{
    gps_eph_t e;
    nav_lnav_t nav;
    uint8_t bits[300];
    int d29 = 0, d30 = 1, sf, k, got = 0;
    double tow0 = 345600.0;
    synth_eph(4, 2400, 345600.0, &e);
    e.tgd = -1.1e-8;
    nav_lnav_init(&nav, 5);
    for (sf = 0; sf < 6; sf++) {
        const int id = sf % 5 + 1;
        nav_encode_subframe(&e, id, tow0 + 6.0 * sf, bits, &d29, &d30);
        for (k = 0; k < 300; k++) {
            int r = nav_lnav_push_bit(&nav, bits[k] ^ 1);    /* polarité inversée exprès */
            if (r) got |= 1 << r;
        }
    }
    CHECK(got == 0x3E, "LNAV : sous-trames 1 à 5 détectées (parité, polarité inversée)");
    CHECK(fabs(nav.tow - (tow0 + 30.0)) < 1e-9 && nav.sfid == 1, "LNAV : TOW du HOW (%.0f)", nav.tow);
    CHECK(nav.eph.valid && fabs(nav.eph.sqrtA - e.sqrtA) < 1e-5 && fabs(nav.eph.M0 - e.M0) < 1e-8 &&
          fabs(nav.eph.omega0 - e.omega0) < 1e-8 && fabs(nav.eph.af0 - e.af0) < 1e-9 &&
          fabs(nav.eph.tgd - e.tgd) < 1e-9 && nav.eph.week == 2400 && nav.eph.toe == e.toe,
          "LNAV : éphémérides relues (sqrtA, M0, Omega0, af0, TGD, semaine, toe)");
}

static void test_pvt(void)
{
    const double llh[3] = {47.25 * M_PI / 180.0, 6.02 * M_PI / 180.0, 310.0};
    const double bias = 1234.5;           /* m */
    double rx[3], t = 345900.0;
    gps_eph_t eph[24];
    gnss_obs_t obs[24];
    pvt_sol_t sol;
    int k, n = 0, it;
    llh2ecef(llh, rx);
    for (k = 0; k < 24; k++) {
        double rs[3], dts, az, el, tx, r = 0.0;
        synth_eph(k, 2400, 345600.0, &eph[k]);
        eph_sat_pos(&eph[k], t, rs, &dts);
        sat_azel(rx, rs, &az, &el);
        if (el < 15.0 * M_PI / 180.0 || n >= 8) continue;
        /* temps d'émission exact (itération, avec rotation de la Terre) */
        tx = t - 0.07;
        for (it = 0; it < 10; it++) {
            double p[3], d, rr[3], tau;
            eph_sat_pos(&eph[k], tx, p, &dts);
            tau = t - tx;
            rr[0] =  cos(7.2921151467e-5 * tau) * p[0] + sin(7.2921151467e-5 * tau) * p[1];
            rr[1] = -sin(7.2921151467e-5 * tau) * p[0] + cos(7.2921151467e-5 * tau) * p[1];
            rr[2] = p[2];
            d = sqrt((rr[0] - rx[0]) * (rr[0] - rx[0]) + (rr[1] - rx[1]) * (rr[1] - rx[1]) + (rr[2] - rx[2]) * (rr[2] - rx[2]));
            r = d;
            tx = t - d / CLIGHT;
        }
        eph_sat_pos(&eph[k], tx, rs, &dts);
        obs[n].prn = k + 1;
        obs[n].eph = &eph[k];
        obs[n].tx_time = tx + dts;                       /* temps satellite lu dans le signal */
        obs[n].pr = r + bias - CLIGHT * dts;
        obs[n].cn0 = 45.0;
        n++;
    }
    memset(&sol, 0, sizeof(sol));
    {   /* le modèle retire la troposphère : on l'ajoute aux mesures (sans iono) */
        double llh_s[3], err;
        for (k = 0; k < n; k++) {
            double rs[3], dts, az, el;
            eph_sat_pos(obs[k].eph, obs[k].tx_time, rs, &dts);
            sat_azel(rx, rs, &az, &el);
            obs[k].pr += tropo_delay(llh, el);
        }
        pvt_solve(obs, n, NULL, &sol);
        ecef2llh(sol.pos, llh_s);
        err = sqrt((sol.pos[0] - rx[0]) * (sol.pos[0] - rx[0]) + (sol.pos[1] - rx[1]) * (sol.pos[1] - rx[1]) +
                   (sol.pos[2] - rx[2]) * (sol.pos[2] - rx[2]));
        CHECK(sol.valid && err < 0.5 && fabs(sol.clk_bias - bias) < 0.5 && fabs(sol.tow - t) < 1e-6,
              "position : %d satellites, erreur %.3f m, biais %.2f m, HDOP %.2f", n, err, sol.clk_bias, sol.hdop);
    }
}

int main(void)
{
    test_ca();
    test_pack();
    test_corr();
    test_nav();
    test_pvt();
    printf("%s (%d échec(s))\n", fails ? "TESTS EN ÉCHEC" : "TOUS LES TESTS PASSENT", fails);
    return fails != 0;
}
