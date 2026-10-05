/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef NAV_LNAV_H
#define NAV_LNAV_H

#include <stdint.h>
#include "ephemeris.h"

/* décodeur du message de navigation GPS LNAV (50 bit/s) d'un satellite */
typedef struct {
    uint8_t buf[302];        /* D29* D30* du mot précédent + 300 bits de sous-trame */
    int nbuf;
    uint32_t nbits;          /* bits reçus depuis le début */

    /* dernière sous-trame décodée */
    int sfid;
    double tow;              /* temps GPS au début de cette sous-trame (s de la semaine) */
    uint32_t sf_first_bit;   /* indice (nbits) du premier bit de cette sous-trame */

    /* assemblage des éphémérides */
    gps_eph_t eph_tmp, eph;
    int have_sf1, have_sf2, have_sf3;
    gps_iono_t iono;
} nav_lnav_t;

void nav_lnav_init(nav_lnav_t *n, int prn);
/* ajoute un bit (0/1, polarité quelconque) ; retourne l'ID de sous-trame (1..5)
 * quand une sous-trame complète et valide vient d'être décodée, 0 sinon */
int  nav_lnav_push_bit(nav_lnav_t *n, int bit);

/* contrôle de parité d'un mot (bits 31..30 = D29* D30*, 29..0 = D1..D30) ;
 * retourne 1 si correct et écrit les 24 bits de données remis à l'endroit */
int  nav_lnav_word(uint32_t word, uint32_t *data);

#endif /* NAV_LNAV_H */
