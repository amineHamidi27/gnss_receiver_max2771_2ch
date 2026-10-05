/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef LOOP_FILTER_H
#define LOOP_FILTER_H

/* FLL du 2e ordre : suit une fréquence et sa dérive (Doppler variable + dérive du TCXO)
 * sans erreur statique. */
typedef struct {
    double bw;      /* bande de bruit (Hz) */
    double freq;    /* fréquence NCO (Hz) */
    double rate;    /* dérive estimée (Hz/s) */
} fll_filter_t;

void   fll_filter_init(fll_filter_t *f, double bw, double f0);
void   fll_filter_set_bw(fll_filter_t *f, double bw);
/* err = erreur de fréquence mesurée (Hz), dt = intervalle (s) ; retourne la fréquence NCO */
double fll_filter_update(fll_filter_t *f, double err, double dt);

/* DLL du 1er ordre (aidée par la porteuse) : correction de code en chips */
double dll_filter_update(double bw, double err_chip, double dt);

#endif /* LOOP_FILTER_H */
