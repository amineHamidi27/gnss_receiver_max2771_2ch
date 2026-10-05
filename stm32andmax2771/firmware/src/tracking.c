/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Poursuite d'un satellite, une période de code (1 ms) à la fois :
 *  - corrélation E/P/L 1 bit sur la fenêtre [début de code, début suivant[ ;
 *  - FLL du 2e ordre (pas de PLL : le TCXO de la carte dérive trop) ;
 *  - DLL du 1er ordre aidée par la porteuse (même TCXO pour le LO et l'ADC) ;
 *  - synchro bit, puis bits de 20 ms lus par démodulation différentielle ;
 *  - décodage LNAV et datation des débuts de code en temps GPS.
 */
#include <math.h>
#include <string.h>
#include "tracking.h"
#include "acquisition.h"
#include "carrier.h"
#include "correlator.h"
#include "discriminators.h"

void trk_start(channel_t *ch, int prn, double doppler, double epoch)
{
    memset(ch, 0, sizeof(*ch));
    ch->prn = prn;
    code_replica_gen(&ch->rep, prn, GNSS_FS_HZ);
    ch->carr_freq = doppler;
    ch->tab_freq = 1e9;                         /* force la génération de la table */
    ch->epoch = epoch;
    fll_filter_init(&ch->fll, TRK_FLL_BW_WIDE, doppler);
    cn0_init(&ch->cn0, TRK_CN0_AVG_MS, 1e-3);
    bit_sync_init(&ch->bs);
    nav_lnav_init(&ch->nav, prn);
    ch->state = TRK_PULLIN;
}

static void nav_bit(channel_t *ch)
{
    if (ch->has_last_bit) {
        /* démodulation différentielle : inversion de signe d'un bit au suivant */
        const int flip = (ch->bit_i * ch->last_bit_i + ch->bit_q * ch->last_bit_q) < 0.0;
        ch->cur_bit ^= flip;
        if (!ch->nav_started) {
            ch->nav_started = 1;
            ch->navbit0_ms = ch->bit_start_ms;
        }
        if (nav_lnav_push_bit(&ch->nav, ch->cur_bit)) {
            ch->tow_ref = ch->nav.tow;
            ch->tow_ref_ms = ch->navbit0_ms + NAV_BIT_MS * ch->nav.sf_first_bit;
            ch->tow_valid = 1;
        }
    }
    ch->last_bit_i = ch->bit_i;
    ch->last_bit_q = ch->bit_q;
    ch->has_last_bit = 1;
}

static void one_period(channel_t *ch, const uint32_t *ring_i, const uint32_t *ring_q,
                       uint32_t ring_bits, double s, int j, uint32_t n)
{
    const double d_chip = CORR_HALF_SPACING * GPS_CODE_RATE / GNSS_FS_HZ;
    const uint32_t sbit = (uint32_t)((uint64_t)s % ring_bits);
    corr_t c;
    double ip, qp, cp, sp, dll_err, dt;
    const uint32_t ms = ch->ms;

    if (fabs(ch->carr_freq - ch->tab_freq) > CARR_TAB_TOL_HZ) {
        carrier_gen(ch->carr_freq, GNSS_FS_HZ, GNSS_WIN_MAX, ch->cosw, ch->sinw);
        ch->tab_freq = ch->carr_freq;
    }
    correlate_epl(ring_i, ring_q, sbit, n, ch->cosw, ch->sinw, ch->rep.rep[j],
                  CODE_MARGIN + CORR_HALF_SPACING, CODE_MARGIN, CODE_MARGIN - CORR_HALF_SPACING, &c);

    /* dérotation par la phase NCO au début de la fenêtre */
    cp = cos(2.0 * M_PI * ch->carr_phase);
    sp = sin(2.0 * M_PI * ch->carr_phase);
    ip = c.ip * cp + c.qp * sp;
    qp = c.qp * cp - c.ip * sp;
    ch->carr_phase += ch->tab_freq * n / GNSS_FS_HZ;
    ch->carr_phase -= floor(ch->carr_phase);

    /* FLL : l'erreur mesurée est relative à la fréquence de la table */
    dt = n / GNSS_FS_HZ;
    if (ch->has_prev) {
        const double err = fll_disc_atan(ch->ip, ch->qp, ip, qp, ch->prev_n / GNSS_FS_HZ)
                         + ch->tab_freq - ch->carr_freq;
        ch->carr_freq = fll_filter_update(&ch->fll, err, dt);
    }
    ch->ip = ip;
    ch->qp = qp;
    ch->prev_n = n;
    ch->has_prev = 1;

    /* DLL */
    dll_err = dll_disc_nelp(c.ie, c.qe, c.il, c.ql, d_chip);
    ch->code_rate = GPS_CODE_RATE * (1.0 + ch->carr_freq / GPS_L1_HZ);
    ch->last_epoch = ch->epoch;
    ch->last_ms = ms;
    ch->epoch += GPS_CODE_LEN / ch->code_rate * GNSS_FS_HZ
               - dll_filter_update(TRK_DLL_BW, dll_err, dt) * GNSS_FS_HZ / ch->code_rate;
    ch->ms++;

    /* C/N0 et perte de signal */
    if (cn0_update(&ch->cn0, ip, qp)) {
        if (ch->state == TRK_PULLIN && ch->cn0.cn0 < TRK_CN0_PULLIN_MIN) { ch->state = TRK_IDLE; return; }
        if (ch->cn0.cn0 < TRK_CN0_LOST) ch->low_cn0_ms += TRK_CN0_AVG_MS;
        else ch->low_cn0_ms = 0;
        if (ch->low_cn0_ms >= TRK_LOST_MS) { ch->state = TRK_IDLE; return; }
    }
    if (ch->state == TRK_PULLIN && ch->ms >= TRK_PULLIN_MS) {
        fll_filter_set_bw(&ch->fll, TRK_FLL_BW_NARROW);
        ch->state = TRK_LOCKED;
    }

    /* bits de navigation */
    if (!ch->bs.locked) {
        if (ch->state == TRK_LOCKED) bit_sync_update(&ch->bs, ms, ip, qp);
        return;
    }
    if ((ms + 20 - (uint32_t)ch->bs.edge) % 20 == 0) {   /* début d'un bit */
        if (ch->bit_n == NAV_BIT_MS) nav_bit(ch);
        ch->bit_i = ch->bit_q = 0.0;
        ch->bit_n = 0;
        ch->bit_start_ms = ms;
    }
    ch->bit_i += ip;
    ch->bit_q += qp;
    ch->bit_n++;
}

int trk_process(channel_t *ch, const uint32_t *ring_i, const uint32_t *ring_q,
                uint32_t ring_bits, double avail)
{
    int count = 0;

    while (ch->state != TRK_IDLE) {
        const double period = GPS_CODE_LEN / (GPS_CODE_RATE * (1.0 + ch->carr_freq / GPS_L1_HZ)) * GNSS_FS_HZ;
        uint32_t s, s_next;
        int j, j_next;
        double base;

        /* la fenêtre doit être entièrement écrite (+ un mot de marge de lecture) */
        if (ch->epoch + period + 64.0 > avail) break;
        /* et ne pas avoir été écrasée */
        if (ch->epoch < avail - ring_bits + 64.0) { ch->state = TRK_IDLE; break; }

        base = floor(ch->epoch) - 1.0;   /* travail en relatif pour garder la précision */
        acq_window_split(ch->epoch - base, &s, &j);
        acq_window_split(ch->epoch + period - base, &s_next, &j_next);
        one_period(ch, ring_i, ring_q, ring_bits, base + s, j, s_next - s);
        count++;
    }
    return count;
}

int trk_tx_time(const channel_t *ch, double S, double *tx)
{
    double t;
    if (!ch->tow_valid || ch->state == TRK_IDLE) return 0;
    t = ch->tow_ref + ((double)ch->last_ms - (double)ch->tow_ref_ms) * 1e-3
      + (S - ch->last_epoch) * ch->code_rate / (GNSS_FS_HZ * GPS_CODE_RATE);
    if (t < 0.0) t += 604800.0;
    if (t >= 604800.0) t -= 604800.0;
    *tx = t;
    return 1;
}
