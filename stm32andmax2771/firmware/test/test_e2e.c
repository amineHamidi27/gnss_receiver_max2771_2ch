/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Test de bout en bout sur PC : génère un signal GPS L1 C/A synthétique (plusieurs
 * satellites, message LNAV complet, bruit, quantification 1 bit, erreur de TCXO),
 * l'envoie au récepteur sous forme d'octets DCMI et vérifie la position calculée.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "receiver.h"
#include "sample_pack.h"
#include "ca_code.h"
#include "coordinates.h"
#include "fft.h"
#include "nav_encode.h"

#define MAXSAT   8
#define CHUNK    4096
#define DURATION 40.0                  /* s de signal */
#define CN0_DBHZ 45.0
#define TCXO_PPM 0.5                   /* erreur de fréquence du TCXO */
#define OMEGA_E  7.2921151467e-5

typedef struct {
    gps_eph_t eph;
    uint8_t code[1023];
    uint8_t nav[5][300];               /* sous-trames 1..5 de la page courante */
    double sf_tow;                     /* début de la sous-trame 1 de nav[] */
} simsat_t;

static receiver_t rcv;
static simsat_t sat[MAXSAT];
static int nsat = 0;
static double rx[3];

/* temps de propagation et horloge satellite à la réception t (temps GPS) */
static void sat_delay(const simsat_t *s, double t, double *tau, double *dts)
{
    double tx = t - 0.07, p[3];
    int it;
    for (it = 0; it < 8; it++) {
        double r[3], d;
        eph_sat_pos(&s->eph, tx, p, dts);
        r[0] =  cos(OMEGA_E * (t - tx)) * p[0] + sin(OMEGA_E * (t - tx)) * p[1];
        r[1] = -sin(OMEGA_E * (t - tx)) * p[0] + cos(OMEGA_E * (t - tx)) * p[1];
        r[2] = p[2];
        d = sqrt((r[0] - rx[0]) * (r[0] - rx[0]) + (r[1] - rx[1]) * (r[1] - rx[1]) + (r[2] - rx[2]) * (r[2] - rx[2]));
        tx = t - d / CLIGHT;
    }
    *tau = t - tx;
}

static int nav_bit_at(simsat_t *s, double tsv)
{
    double rel = tsv - s->sf_tow;
    int sf, bit;
    if (rel < 0.0) return 0;
    if (rel >= 30.0) {                 /* page suivante (mêmes éphémérides) */
        int d29 = 0, d30 = 0, k;
        s->sf_tow += 30.0;
        for (k = 0; k < 5; k++) nav_encode_subframe(&s->eph, k + 1, s->sf_tow + 6.0 * k, s->nav[k], &d29, &d30);
        rel -= 30.0;
    }
    sf = (int)(rel / 6.0);
    bit = (int)((rel - 6.0 * sf) / 0.02);
    if (bit > 299) bit = 299;
    return s->nav[sf][bit];
}

static double gauss(void)
{
    static int has = 0;
    static double g2;
    double u1, u2, r;
    if (has) { has = 0; return g2; }
    do { u1 = (rand() + 1.0) / (RAND_MAX + 2.0); u2 = (rand() + 1.0) / (RAND_MAX + 2.0); } while (0);
    r = sqrt(-2.0 * log(u1));
    g2 = r * sin(2.0 * M_PI * u2);
    has = 1;
    return r * cos(2.0 * M_PI * u2);
}

int main(void)
{
    const double llh[3] = {47.2378 * M_PI / 180.0, 6.0241 * M_PI / 180.0, 320.0};
    const double week = 2400, toe = 345600.0;
    const double t0 = toe + 300.0 - 4.0;      /* 4 s avant le début d'une sous-trame 1 */
    const double clk_bias = 0.8e-3;           /* horloge récepteur en avance de 0,8 ms */
    const double fs_true = GNSS_FS_HZ * (1.0 + TCXO_PPM * 1e-6);
    const double amp = sqrt(pow(10.0, CN0_DBHZ / 10.0) * 2.0 / GNSS_FS_HZ);
    uint8_t raw[CHUNK];
    uint32_t wi[CHUNK / 32], wq[CHUNK / 32];
    double tau0[MAXSAT], tau1[MAXSAT], dts0[MAXSAT], dts1[MAXSAT];
    uint64_t k, nsamp = (uint64_t)(DURATION * GNSS_FS_HZ);
    int i, nraw = 0, nsol = 0;
    double err = 1e9;

    llh2ecef(llh, rx);
    for (i = 0; i < 24 && nsat < MAXSAT; i++) {
        gps_eph_t e;
        double rs[3], dts, az, el;
        synth_eph(i, (int)week, toe, &e);
        eph_sat_pos(&e, t0, rs, &dts);
        sat_azel(rx, rs, &az, &el);
        if (el < 15.0 * M_PI / 180.0) continue;
        sat[nsat].eph = e;
        ca_code_gen(e.prn, sat[nsat].code);
        sat[nsat].sf_tow = toe + 300.0 - 30.0;
        nav_bit_at(&sat[nsat], toe + 300.0 + 0.001);  /* force la page qui commence à toe+300 */
        printf("satellite PRN %2d  élévation %4.1f°\n", e.prn, el * 180.0 / M_PI);
        nsat++;
    }

    fft_init();
    receiver_init(&rcv);
    rcv.verbose = 0;

    for (k = 0; k < nsamp; k++) {
        /* temps GPS vrai de l'échantillon k (horloge d'échantillonnage décalée du TCXO) */
        const double t = t0 + k / fs_true;
        double I = gauss(), Q = gauss();
        const uint64_t ms = k / GNSS_SAMPLES_MS;
        if (k % GNSS_SAMPLES_MS == 0) {        /* délais recalculés chaque ms, interpolés */
            for (i = 0; i < nsat; i++) {
                sat_delay(&sat[i], t, &tau0[i], &dts0[i]);
                sat_delay(&sat[i], t0 + (double)(ms + 1) * GNSS_SAMPLES_MS / fs_true, &tau1[i], &dts1[i]);
            }
        }
        {
            const double a = (double)(k % GNSS_SAMPLES_MS) / GNSS_SAMPLES_MS;
            for (i = 0; i < nsat; i++) {
                const double tau = tau0[i] + a * (tau1[i] - tau0[i]);
                const double dts = dts0[i] + a * (dts1[i] - dts0[i]);
                const double tsv = t - tau + dts;            /* temps satellite émis */
                const int chip = (int)(fmod(tsv, 1e-3) * GPS_CODE_RATE) % 1023;
                const int sgn = (sat[i].code[chip] ^ nav_bit_at(&sat[i], tsv)) ? -1 : 1;
                /* porteuse : -L1 tau (Doppler) et décalage du LO lié au TCXO */
                const double ph = -GPS_L1_HZ * tau - GPS_L1_HZ * TCXO_PPM * 1e-6 * (t - t0);
                const double phr = 2.0 * M_PI * (ph - floor(ph));
                I += sgn * amp * cos(phr);
                Q += sgn * amp * sin(phr);
            }
        }
        (void)clk_bias;
        /* octet DCMI : bit1 = signe I, bit3 = 1 si Q > 0 (convention du FX2 / Pocket SDR) */
        raw[nraw++] = (uint8_t)((I < 0.0) << 1 | (Q > 0.0) << 3);
        if (nraw == CHUNK) {
            pack_out_t po = { wi, wq, NULL, NULL };
            sample_pack(raw, CHUNK, &po);
            receiver_push(&rcv, wi, wq, CHUNK / 32);
            if (receiver_poll(&rcv)) {
                const pvt_sol_t *s = &rcv.sol;
                err = sqrt((s->pos[0] - rx[0]) * (s->pos[0] - rx[0]) + (s->pos[1] - rx[1]) * (s->pos[1] - rx[1]) +
                           (s->pos[2] - rx[2]) * (s->pos[2] - rx[2]));
                nsol++;
                printf("t=%5.1f s  fix %d sat  erreur %.1f m  HDOP %.1f\n", (t - t0), s->nsat, err, s->hdop);
            }
            nraw = 0;
        }
        if (k % (uint64_t)(5 * GNSS_FS_HZ) == 0) {
            int c;
            printf("t=%4.0f s :", (t - t0));
            for (c = 0; c < TRK_NUM_CH; c++) {
                const channel_t *ch = &rcv.ch[c];
                if (ch->state != TRK_IDLE)
                    printf(" [PRN%d %s C/N0 %.0f bit%d tow%d eph%d]", ch->prn,
                           ch->state == TRK_LOCKED ? "L" : "P", ch->cn0.cn0, ch->bs.locked, ch->tow_valid, ch->nav.eph.valid);
            }
            printf("\n");
            fflush(stdout);
        }
    }
    printf("%s : %d solutions, dernière erreur %.1f m\n", (nsol > 0 && err < 30.0) ? "TEST RÉUSSI" : "TEST EN ÉCHEC", nsol, err);
    return !(nsol > 0 && err < 30.0);
}
