/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Filtres de boucle (Kaplan & Hegarty, table 5.6) :
 *  - FLL 2e ordre : deux intégrateurs, w0 = Bn / 0.53, a2 = 1.414 ;
 *  - DLL 1er ordre : gain 4 Bn dt.
 */
#include "loop_filter.h"

void fll_filter_init(fll_filter_t *f, double bw, double f0)
{
    f->bw = bw;
    f->freq = f0;
    f->rate = 0.0;
}

void fll_filter_set_bw(fll_filter_t *f, double bw)
{
    f->bw = bw;
}

double fll_filter_update(fll_filter_t *f, double err, double dt)
{
    const double w0 = f->bw / 0.53;
    f->rate += w0 * w0 * dt * err;
    f->freq += dt * (f->rate + 1.414 * w0 * err);
    return f->freq;
}

double dll_filter_update(double bw, double err_chip, double dt)
{
    return 4.0 * bw * dt * err_chip;
}
