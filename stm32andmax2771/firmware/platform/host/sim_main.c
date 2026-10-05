/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Rejoue une capture pocket_dump (INT8X2, I/Q) dans le récepteur du STM32, sur PC.
 * La capture est rééchantillonnée à 4,092 MHz (moyenne glissante puis signe) et
 * reconvertie en octets DCMI, pour passer exactement par le même code que sur la carte.
 *
 *   ./sim capture.bin [fs_MHz] [durée_s]
 *   ./sim ch1.bin 12 60
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "receiver.h"
#include "sample_pack.h"
#include "fft.h"

#define CHUNK 4096    /* octets DCMI par bloc (comme un demi-tampon DMA) */

static receiver_t rcv;

int main(int argc, char **argv)
{
    FILE *fp;
    double fs_in = 12e6, dur = 1e9, t_in = 0.0, acc_i = 0.0, acc_q = 0.0;
    const double step_in = 1.0 / fs_in;
    uint8_t raw[CHUNK];
    uint32_t wi[CHUNK / 32], wq[CHUNK / 32];
    int8_t iq[2 * 8192];
    size_t nraw = 0;
    uint64_t nout = 0;
    long nacc = 0;
    clock_t c0 = clock();

    if (argc < 2) {
        fprintf(stderr, "usage: %s capture.bin [fs_MHz=12] [durée_s]\n", argv[0]);
        return 1;
    }
    if (argc > 2) fs_in = atof(argv[2]) * 1e6;
    if (argc > 3) dur = atof(argv[3]);
    if (!(fp = fopen(argv[1], "rb"))) { perror(argv[1]); return 1; }
    (void)step_in;

    fft_init();
    receiver_init(&rcv);
    rcv.verbose = 1;

    for (;;) {
        const size_t n = fread(iq, 2, sizeof(iq) / 2, fp);
        size_t k;
        if (n == 0) break;
        for (k = 0; k < n; k++) {
            /* moyenne des échantillons d'entrée tombant dans la période de sortie */
            acc_i += iq[2 * k];
            acc_q += iq[2 * k + 1];
            nacc++;
            t_in += 1.0 / fs_in;
            if (t_in * GNSS_FS_HZ >= (double)(nout + 1)) {
                const double I = acc_i / nacc, Q = acc_q / nacc;
                /* mêmes bits que le port du FX2 : bit1 = signe I, bit3 = signe Q (fichier) */
                raw[nraw++] = (uint8_t)((I < 0.0) << 1 | (I < -2.0 || I > 2.0)
                                      | (Q < 0.0) << 3 | (Q < -2.0 || Q > 2.0) << 2);
                acc_i = acc_q = 0.0;
                nacc = 0;
                nout++;
                if (nraw == CHUNK) {
                    pack_out_t po = { wi, wq, NULL, NULL };
                    sample_pack(raw, CHUNK, &po);
                    receiver_push(&rcv, wi, wq, CHUNK / 32);
                    receiver_poll(&rcv);
                    nraw = 0;
                }
            }
        }
        if (nout / GNSS_FS_HZ >= dur) break;
    }
    fclose(fp);
    printf("# %.2f s de signal traités en %.2f s de CPU (PC)\n",
           nout / GNSS_FS_HZ, (double)(clock() - c0) / CLOCKS_PER_SEC);
    if (rcv.sol.valid) {
        printf("# dernière position : lat %.7f lon %.7f h %.1f m, %d sat, HDOP %.1f\n",
               rcv.sol.llh[0] * 180.0 / M_PI, rcv.sol.llh[1] * 180.0 / M_PI, rcv.sol.llh[2],
               rcv.sol.nsat, rcv.sol.hdop);
    }
    return 0;
}
