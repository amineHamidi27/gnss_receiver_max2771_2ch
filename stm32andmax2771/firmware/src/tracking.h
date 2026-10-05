/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef TRACKING_H
#define TRACKING_H

#include <stdint.h>
#include "gnss_config.h"
#include "code_replica.h"
#include "loop_filter.h"
#include "bit_sync.h"
#include "cn0_estimator.h"
#include "nav_lnav.h"

typedef enum { TRK_IDLE = 0, TRK_PULLIN, TRK_LOCKED } trk_state_t;

typedef struct {
    trk_state_t state;
    int prn;

    /* répliques */
    code_replica_t rep;
    uint32_t cosw[GNSS_WIN_WORDS], sinw[GNSS_WIN_WORDS];
    double tab_freq;           /* fréquence de la table de porteuse actuelle */

    /* NCO */
    double epoch;              /* indice absolu (fractionnaire) du prochain début de code */
    double carr_freq;          /* Hz */
    double carr_phase;         /* cycles, au début de la prochaine fenêtre */
    double code_rate;          /* chips/s */
    fll_filter_t fll;

    /* dernière période traitée (pour les mesures) */
    double last_epoch;
    uint32_t last_ms;
    uint32_t ms;               /* périodes de code traitées */
    double ip, qp;             /* dernier prompt (dérotaté) */
    int has_prev;
    uint32_t prev_n;

    /* qualité */
    cn0_est_t cn0;
    uint32_t low_cn0_ms;

    /* bits de navigation */
    bit_sync_t bs;
    double bit_i, bit_q, last_bit_i, last_bit_q;
    int bit_n, has_last_bit, cur_bit;
    uint32_t bit_start_ms;     /* ms de début du bit en cours */
    uint32_t navbit0_ms;       /* ms de début du bit d'indice 0 du décodeur */
    int nav_started;
    nav_lnav_t nav;

    /* temps GPS */
    int tow_valid;
    double tow_ref;            /* temps GPS au début de la période de code tow_ref_ms */
    uint32_t tow_ref_ms;
} channel_t;

/* démarre la poursuite à partir d'un résultat d'acquisition */
void trk_start(channel_t *ch, int prn, double doppler, double epoch);

/*
 * Traite toutes les périodes de code disponibles dans le tampon circulaire.
 *   ring_i/ring_q : flux empaquetés, le bit (S mod ring_bits) contient l'échantillon absolu S
 *   avail         : indice absolu du premier échantillon non encore écrit
 * Retourne le nombre de périodes traitées.
 */
int trk_process(channel_t *ch, const uint32_t *ring_i, const uint32_t *ring_q,
                uint32_t ring_bits, double avail);

/* instant d'émission (temps GPS, s de la semaine) à l'échantillon absolu S ; 0 si inconnu */
int trk_tx_time(const channel_t *ch, double S, double *tx);

#endif /* TRACKING_H */
