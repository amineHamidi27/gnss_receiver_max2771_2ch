/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef DISCRIMINATORS_H
#define DISCRIMINATORS_H

/* DLL early-minus-late normalisé (enveloppe) ; d = demi-espacement en chips.
 * Retour en chips, > 0 quand le signal est en avance sur la réplique prompt. */
double dll_disc_nelp(double ie, double qe, double il, double ql, double d);

/* FLL produit croisé / produit scalaire, insensible aux bits de navigation.
 * (i1,q1) puis (i2,q2) séparés de dt secondes ; retour en Hz (plage ±1/(4 dt)). */
double fll_disc_atan(double i1, double q1, double i2, double q2, double dt);

#endif /* DISCRIMINATORS_H */
