/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef CN0_ESTIMATOR_H
#define CN0_ESTIMATOR_H

/* Estimateur C/N0 par les moments M2/M4 (insensible à la phase et aux bits),
 * calculé sur des prompts cohérents de durée t_int. */
typedef struct {
    double m2, m4;
    int n, len;
    double t_int;
    double cn0;     /* dernière valeur (dB-Hz), 0 avant la première */
} cn0_est_t;

void cn0_init(cn0_est_t *e, int len, double t_int);
/* ajoute un prompt ; retourne 1 quand une nouvelle valeur est disponible */
int  cn0_update(cn0_est_t *e, double ip, double qp);

#endif /* CN0_ESTIMATOR_H */
