/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Opérations sur bits pour la corrélation 1 bit.
 * Convention : flux de bits rangés LSB d'abord (échantillon k -> mot k/32, bit k%32),
 * un bit à 1 vaut -1, un bit à 0 vaut +1.
 */
#ifndef BITOPS_H
#define BITOPS_H

#include <stdint.h>

/* nombre de bits à 1 (le Cortex-M7 n'a pas d'instruction dédiée) */
static inline uint32_t popcount32(uint32_t x)
{
#if defined(__GNUC__) && !defined(__arm__)
    return (uint32_t)__builtin_popcount(x);
#else
    x = x - ((x >> 1) & 0x55555555u);
    x = (x & 0x33333333u) + ((x >> 2) & 0x33333333u);
    x = (x + (x >> 4)) & 0x0F0F0F0Fu;
    return (x * 0x01010101u) >> 24;
#endif
}

/* lit 32 bits à partir du bit `bit` (lit aussi le mot suivant : prévoir 1 mot de marge) */
static inline uint32_t bits_read32(const uint32_t *a, uint32_t bit)
{
    uint32_t i = bit >> 5, s = bit & 31u;
    return s ? (a[i] >> s) | (a[i + 1] << (32u - s)) : a[i];
}

static inline void bit_set(uint32_t *a, uint32_t k, uint32_t v)
{
    if (v) a[k >> 5] |= 1u << (k & 31u);
    else   a[k >> 5] &= ~(1u << (k & 31u));
}

static inline uint32_t bit_get(const uint32_t *a, uint32_t k)
{
    return (a[k >> 5] >> (k & 31u)) & 1u;
}

#endif /* BITOPS_H */
