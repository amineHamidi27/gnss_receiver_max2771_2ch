/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Ordonnancement du récepteur :
 *  1. les échantillons empaquetés arrivent dans un tampon circulaire (32 ms) ;
 *  2. chaque canal de poursuite traite les périodes de code disponibles ;
 *  3. l'acquisition avance d'une étape par appel, sur ses propres instantanés ;
 *  4. chaque seconde : pseudo-distances à un instant commun, position, sortie NMEA.
 */
#include <stdio.h>
#include <string.h>
#include "receiver.h"
#include "nmea.h"
#include "platform.h"

#define RING_BITS ((uint32_t)RING_WORDS * 32u)

void receiver_init(receiver_t *r)
{
    memset(r, 0, sizeof(*r));
    r->next_pvt = (uint64_t)(GNSS_FS_HZ * PVT_RATE_MS / 1000.0);
}

void receiver_push(receiver_t *r, const uint32_t *wi, const uint32_t *wq, uint32_t nwords)
{
    uint32_t k;
    for (k = 0; k < nwords; k++) {
        const uint32_t idx = (uint32_t)(r->nwords % RING_WORDS);
        r->ring_i[idx] = wi[k];
        r->ring_q[idx] = wq[k];
        if (idx < RING_MIRROR) {                 /* miroir : fenêtres contiguës malgré le bouclage */
            r->ring_i[RING_WORDS + idx] = wi[k];
            r->ring_q[RING_WORDS + idx] = wq[k];
        }
        r->nwords++;
    }
}

/* copie les nw derniers mots complets ; retourne l'indice absolu du 1er échantillon copié */
static double ring_snapshot(const receiver_t *r, uint32_t nw, uint32_t *di, uint32_t *dq)
{
    const uint64_t first = r->nwords - nw;
    uint32_t k;
    for (k = 0; k < nw; k++) {
        const uint32_t idx = (uint32_t)((first + k) % RING_WORDS);
        di[k] = r->ring_i[idx];
        dq[k] = r->ring_q[idx];
    }
    return (double)first * 32.0;
}

static int prn_tracked(const receiver_t *r, int prn)
{
    int i;
    for (i = 0; i < TRK_NUM_CH; i++) if (r->ch[i].state != TRK_IDLE && r->ch[i].prn == prn) return 1;
    return 0;
}

static int free_channel(const receiver_t *r)
{
    int i;
    for (i = 0; i < TRK_NUM_CH; i++) if (r->ch[i].state == TRK_IDLE) return i;
    return -1;
}

static void acquisition_step(receiver_t *r)
{
    const double avail = (double)r->nwords * 32.0;
    char msg[96];

    switch (r->acq.state) {
    case ACQ_IDLE:
    case ACQ_FOUND:
    case ACQ_NOT_FOUND: {
        int tries;
        if (free_channel(r) < 0 || r->nwords < ACQ_REF_WORDS) return;
        for (tries = 0; tries < GPS_NUM_PRN; tries++) {
            r->acq_prn = r->acq_prn % GPS_NUM_PRN + 1;
            if (!prn_tracked(r, r->acq_prn)) break;
        }
        if (tries == GPS_NUM_PRN) return;
        {
            const double s0 = ring_snapshot(r, ACQ_SNAP_WORDS, r->snap_i, r->snap_q);
            acq_start(&r->acq, r->acq_prn, r->snap_i, r->snap_q, s0);
        }
        break;
    }
    case ACQ_NEED_REFINE: {
        const double s0 = ring_snapshot(r, ACQ_REF_WORDS, r->snap_i, r->snap_q);
        acq_refine_load(&r->acq, r->snap_i, r->snap_q, s0);
        break;
    }
    default:
        if (acq_step(&r->acq) == ACQ_FOUND) {
            const int c = free_channel(r);
            const double period = GNSS_FS_HZ * 1e-3 / (1.0 + r->acq.doppler / GPS_L1_HZ);
            double epoch = r->acq.epoch;
            if (c < 0) return;
            /* ramène le début de code près des données les plus récentes */
            while (epoch + period < avail - 4.0 * GNSS_SAMPLES_MS) epoch += period;
            trk_start(&r->ch[c], r->acq.prn, r->acq.doppler, epoch);
            if (r->verbose) {
                snprintf(msg, sizeof(msg), "ACQ PRN %2d  Doppler %+7.0f Hz  C/N0 %4.1f dB-Hz -> canal %d\r\n",
                         r->acq.prn, r->acq.doppler, r->acq.cn0, c);
                plat_puts(msg);
            }
        }
        break;
    }
}

static int compute_pvt(receiver_t *r, double S)
{
    gnss_obs_t obs[TRK_NUM_CH];
    double tmax = -1.0;
    int i, n = 0;

    for (i = 0; i < TRK_NUM_CH; i++) {
        channel_t *ch = &r->ch[i];
        double tx;
        if (ch->state != TRK_LOCKED || !ch->nav.eph.valid || !trk_tx_time(ch, S, &tx)) continue;
        if (ch->nav.iono.valid) r->iono = ch->nav.iono;
        obs[n].prn = ch->prn;
        obs[n].tx_time = tx;
        obs[n].eph = &ch->nav.eph;
        obs[n].cn0 = ch->cn0.cn0;
        if (tx > tmax) tmax = tx;
        n++;
    }
    if (n < PVT_MIN_SAT) return 0;
    for (i = 0; i < n; i++) {
        double dt = tmax + 0.075 - obs[i].tx_time;   /* temps de réception provisoire */
        if (dt > 302400.0) dt -= 604800.0;           /* passage de semaine */
        obs[i].pr = dt * CLIGHT;
    }
    return pvt_solve(obs, n, &r->iono, &r->sol);
}

int receiver_poll(receiver_t *r)
{
    const double avail = (double)r->nwords * 32.0;
    char line[128];
    int i, newsol = 0;

    for (i = 0; i < TRK_NUM_CH; i++) {
        trk_process(&r->ch[i], r->ring_i, r->ring_q, RING_BITS, avail);
    }
    acquisition_step(r);

    if ((uint64_t)avail >= r->next_pvt + 2u * GNSS_WIN_MAX) {
        const double S = (double)r->next_pvt;
        r->next_pvt += (uint64_t)(GNSS_FS_HZ * PVT_RATE_MS / 1000.0);
        newsol = compute_pvt(r, S);
        if (newsol) {
            nmea_gga(&r->sol, line, sizeof(line));
            plat_puts(line);
            nmea_rmc(&r->sol, line, sizeof(line));
            plat_puts(line);
        }
        if (r->verbose) {
            for (i = 0; i < TRK_NUM_CH; i++) {
                const channel_t *ch = &r->ch[i];
                if (ch->state == TRK_IDLE) continue;
                snprintf(line, sizeof(line),
                         "  ch%d PRN %2d %s f=%+7.1f Hz C/N0=%4.1f bit=%d tow=%d eph=%d\r\n",
                         i, ch->prn, ch->state == TRK_LOCKED ? "LOCK" : "PULL", ch->carr_freq,
                         ch->cn0.cn0, ch->bs.locked, ch->tow_valid, ch->nav.eph.valid);
                plat_puts(line);
            }
        }
    }
    return newsol;
}
