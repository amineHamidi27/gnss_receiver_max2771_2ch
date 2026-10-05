/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef CODE_REPLICA_H
#define CODE_REPLICA_H

#include <stdint.h>
#include "gnss_config.h"

/*
 * Code C/A échantillonné à fs, empaqueté 1 bit, pour CODE_NFRAC décalages fractionnaires.
 * Bit m de rep[j] = chip( floor((m - CODE_MARGIN - j/CODE_NFRAC) * Rc / fs) mod 1023 ).
 * Pour une fenêtre qui commence f échantillon (f ~ j/CODE_NFRAC) après le début du code,
 * le prompt se lit à partir du bit CODE_MARGIN, l'early à CODE_MARGIN + d, le late à CODE_MARGIN - d.
 */
typedef struct {
    int prn;
    uint32_t rep[CODE_NFRAC][CODE_REP_WORDS];
} code_replica_t;

int code_replica_gen(code_replica_t *r, int prn, double fs);

#endif /* CODE_REPLICA_H */
