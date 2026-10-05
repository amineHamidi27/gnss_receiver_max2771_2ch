/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 */
#ifndef FFT_H
#define FFT_H

/* FFT complexe en place, taille ACQ_FFT_N, données entrelacées re, im (float).
 * Sur STM32 compilé avec USE_CMSIS_DSP : arm_cfft_f32 ; sinon radix-2 portable.
 * La FFT inverse n'est pas normalisée (seuls des rapports de puissance sont utilisés). */
void fft_init(void);
void fft_forward(float *buf);
void fft_inverse(float *buf);

#endif /* FFT_H */
