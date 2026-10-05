/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Estimateur M2M4 (Pauluzzi & Beaulieu, 2000) :
 *   Pd = sqrt(2 M2^2 - M4), Pn = M2 - Pd, C/N0 = Pd / (Pn t_int).
 */
#include <math.h>
#include "cn0_estimator.h"

void cn0_init(cn0_est_t *e, int len, double t_int)
{
    e->m2 = e->m4 = 0.0;
    e->n = 0;
    e->len = len;
    e->t_int = t_int;
    e->cn0 = 0.0;
}

int cn0_update(cn0_est_t *e, double ip, double qp)
{
    const double p = ip * ip + qp * qp;
    e->m2 += p;
    e->m4 += p * p;
    if (++e->n < e->len) return 0;

    {
        const double m2 = e->m2 / e->n, m4 = e->m4 / e->n;
        const double d = 2.0 * m2 * m2 - m4;
        const double pd = d > 0.0 ? sqrt(d) : 0.0;
        const double pn = m2 - pd;
        e->cn0 = (pd > 0.0 && pn > 0.0) ? 10.0 * log10(pd / (pn * e->t_int)) : 0.0;
    }
    e->m2 = e->m4 = 0.0;
    e->n = 0;
    return 1;
}
