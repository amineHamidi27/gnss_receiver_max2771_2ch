/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Paramètres du récepteur GPS L1 C/A minimal (STM32F767ZI + MAX2771).
 */
#ifndef GNSS_CONFIG_H
#define GNSS_CONFIG_H

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

/* --- échantillonnage --------------------------------------------------------
 * MAX2771 en I/Q zéro-IF, horloge ADC = 24 MHz * 341 / 2000 = 4,092 MHz
 * (diviseur fractionnaire ADCCLK_L_CNT = 341, ADCCLK_M_CNT = 2437, voir max2771.c).
 * 4,092 MHz = 4 échantillons par chip C/A. */
#define GNSS_FS_HZ            4092000.0
#define GNSS_SAMPLES_MS       4092          /* échantillons par ms (nominal) */
#define GNSS_WIN_MAX          (GNSS_SAMPLES_MS + 8)   /* fenêtre max d'une période de code */
#define GNSS_WIN_WORDS        ((GNSS_WIN_MAX + 31) / 32 + 1)

/* --- signal GPS L1 C/A ------------------------------------------------------ */
#define GPS_L1_HZ             1575.42e6
#define GPS_CODE_RATE         1.023e6
#define GPS_CODE_LEN          1023
#define GPS_NUM_PRN           32
#define CLIGHT                299792458.0

/* --- corrélateur ------------------------------------------------------------ */
#define CORR_HALF_SPACING     2   /* E/L à ±2 échantillons = ±0,5 chip à 4,092 MHz */
#define CODE_NFRAC            4   /* phases fractionnaires de la réplique de code (1/4 éch.) */
#define CODE_MARGIN           (CORR_HALF_SPACING + 2)
#define CODE_REP_BITS         (GNSS_WIN_MAX + 2 * CODE_MARGIN + 32)
#define CODE_REP_WORDS        ((CODE_REP_BITS + 31) / 32 + 1)
#define CARR_TAB_TOL_HZ       20.0 /* écart toléré avant de régénérer la table de porteuse */

/* --- acquisition ------------------------------------------------------------ */
#define ACQ_DECIM             2      /* acquisition à fs/2 = 2,046 MHz */
#define ACQ_N                 (GNSS_SAMPLES_MS / ACQ_DECIM)   /* 2046 éch. par ms */
#define ACQ_FFT_N             4096   /* >= 2 * ACQ_N, puissance de 2 */
#define ACQ_FFT_LOG2          12
#define ACQ_DOPPLER_MAX       8000.0 /* Hz : Doppler satellite + décalage du TCXO */
#define ACQ_DOPPLER_STEP      500.0
#define ACQ_NONCOH            8      /* blocs de 1 ms sommés en puissance */
#define ACQ_SNAP_MS           (ACQ_NONCOH + 2)
#define ACQ_CN0_MIN           37.0   /* dB-Hz : seuil de détection (bruit seul : max ~35,5) */
#define ACQ_REFINE_MS         10     /* ms intégrées par point de l'affinage */
#define ACQ_REFINE_SPAN_HZ    300.0
#define ACQ_REFINE_STEP_HZ    50.0
#define ACQ_REFINE_CODE_SPAN  12     /* ±12 échantillons = ±3 chips */

/* --- poursuite (mêmes valeurs que Pocket SDR réglé pour ce TCXO) ------------ */
#define TRK_NUM_CH            8
#define TRK_FLL_BW_WIDE       20.0   /* Hz, pendant l'accrochage */
#define TRK_FLL_BW_NARROW     10.0   /* Hz, ensuite */
#define TRK_DLL_BW            0.5    /* Hz */
#define TRK_PULLIN_MS         1000
#define TRK_CN0_LOST          28.0   /* dB-Hz : en dessous pendant TRK_LOST_MS -> canal libéré */
#define TRK_LOST_MS           2000
#define TRK_CN0_AVG_MS        200
#define TRK_CN0_PULLIN_MIN    32.0   /* dB-Hz : 1re estimation plus basse -> fausse acquisition */

/* --- synchro bit / navigation ----------------------------------------------- */
#define BITSYNC_MIN_EDGES     20
#define NAV_BIT_MS            20

/* --- position --------------------------------------------------------------- */
#define PVT_RATE_MS           1000
#define PVT_EL_MASK_DEG       10.0
#define PVT_MIN_SAT           4
#define GPS_LEAP_SECONDS      18
#define GPS_WEEK_ROLLOVER     2048   /* semaine GPS sur 10 bits + 2048 (valable 2019-2038) */

/* --- tampon circulaire d'échantillons --------------------------------------- */
#define RING_MS               32
#define RING_WORDS            (RING_MS * GNSS_SAMPLES_MS / 32)   /* 4092 mots */
#define RING_MIRROR           (CODE_REP_WORDS + GNSS_WIN_WORDS + 8)

#endif /* GNSS_CONFIG_H */
