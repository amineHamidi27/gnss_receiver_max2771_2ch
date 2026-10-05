/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef SAMPLE_PACK_H
#define SAMPLE_PACK_H

#include <stdint.h>

/*
 * Octet brut reçu par le DCMI (même ordre que le port PB du FX2LP de la carte) :
 *   bit 0 I0_A (amplitude)  bit 1 I1_A (signe)  bit 2 Q0_A  bit 3 Q1_A   <- MAX2771 U1 (CH1)
 *   bit 4 I0_B              bit 5 I1_B          bit 6 Q0_B  bit 7 Q1_B   <- MAX2771 U2 (CH2)
 * Format signe-amplitude 2 bits. On ne garde que le signe (1 bit) ; Q est inversé
 * comme dans Pocket SDR (valQ = {-1,-3,+1,+3}), pour avoir le même sens de Doppler.
 *
 * Sortie : 4 flux de bits (1 = -1), 32 échantillons par mot, LSB d'abord.
 */
typedef struct {
    uint32_t *ia, *qa;   /* CH1 */
    uint32_t *ib, *qb;   /* CH2 (peut être NULL) */
} pack_out_t;

/* n = nombre d'octets, multiple de 32 ; écrit n/32 mots dans chaque flux */
void sample_pack(const uint8_t *raw, uint32_t n, const pack_out_t *out);

#endif /* SAMPLE_PACK_H */
