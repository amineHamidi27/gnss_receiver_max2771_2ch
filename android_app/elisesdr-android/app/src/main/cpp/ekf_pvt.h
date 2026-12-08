// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses RTKLIB by Tomoji Takasu (BSD-2-Clause)
//
// Static extended Kalman filter used as a smoothing stage after RTKLIB pntpos().
// Port of the FiltreKalman class of the Python receiver (kalman.py), with two fixes:
// an epoch with fewer than 4 measurements passing the gate is skipped (the Python version
// then accepted all of them) and the ionosphere is the one of pntpos (broadcast or L1/L2
// iono-free), never an L2-aided estimate.
//
// State (12): x y z (m), vx vy vz (m/s), receiver clock drift (m/s), clock bias per system (m)
// [GPS+QZS, GLONASS, Galileo, BeiDou, NavIC]. Measurements: the corrected pseudoranges of the
// satellites used by pntpos and the Doppler range rates. Tuned for a STATIONARY receiver
// (acceleration noise 0.01 m^2/s^3): a moving receiver is not followed.
#ifndef EKF_PVT_H
#define EKF_PVT_H

#include "rtklib.h"

#ifndef SQR
#define SQR(x) ((x) * (x))
#endif

#define EKF_NX      12
#define EKF_NSYS    5

// tuning (kalman.py: q_acc=0.01 sb=0.01 sd=0.1 sigma_code=4 sigma_vit=0.05)
#define EKF_Q_ACC       0.01    // acceleration noise (m^2/s^3)
#define EKF_Q_BIAS      0.01    // clock bias noise (m^2/s)
#define EKF_Q_DRIFT     0.1     // clock drift noise (m^2/s^3)
#define EKF_SIG_CODE    4.0     // pseudorange sigma at zenith (m)
#define EKF_SIG_RATE    0.05    // range rate from the carrier phase difference, sigma at zenith (m/s)
#define EKF_SIG_DOP     1.0     // range rate from the instantaneous Doppler (fallback), sigma (m/s)
#define EKF_GATE        5.0     // innovation gate (sigma)
#define EKF_MIN_MEAS    4       // min code measurements (and total) passing the gate
#define EKF_MIN_UPD     5       // updates before the output is used
#define EKF_JUMP_M      100.0   // pntpos farther than this from the state: restart (m)
#define EKF_GAP_S       10.0    // time gap: restart (s)
#define EKF_MAX_REJ     10      // consecutive rejected epochs: restart
#define EKF_HOLD_S      300.0   // converged filter: the position is kept over a gap up to this (s)

// C/N0 weighting of the pseudorange (2026-11-15): var = EKF_CN0_K * 10^(-(C/N0 - 45)/10) m^2, the law
// fitted on our own code residuals (data/l2_fit_1022/RESULTATS_N1_N2.md: R^2 0.99, k = 4.8 m^2 for
// L1 code, the elevation term became useless). Used when the observation carries a C/N0, else the
// elevation law above. Bounded to [EKF_CN0_MIN, EKF_CN0_MAX] dB-Hz.
#define EKF_CN0_K       4.8     // code variance at 45 dB-Hz (m^2)
#define EKF_CN0_FLOOR   3.0     // mode 2: slow code error added in quadrature (m), measured 2-4 m
#define EKF_CN0_MIN     25.0    // 30 was tried (reviewer, tighter gate): one replay went 4.5 -> 13.2 m, kept 25
#define EKF_CN0_MAX     50.0

extern int ekf_cn0_weight;      // 0: elevation law (before 2026-11-15), 1: C/N0 law, 2: C/N0 law + floor (default)
extern double ekf_cn0_k;
extern int ekf_use_doppler;
extern double ekf_sig_dop, ekf_sig_rate, ekf_sig_code;

typedef struct {
    int valid;                  // state initialised
    gtime_t time;               // state time
    gtime_t t_upd;              // time of the last accepted update (limit of the position hold)
    double x[EKF_NX];
    double P[EKF_NX][EKF_NX];
    int bias_init[EKF_NSYS];
    int nupd;                   // accepted updates since the last restart
    int nrej;                   // consecutive rejected epochs
    int n_meas, n_gated;        // last epoch: measurements used / rejected by the gate
    int n_reset;                // number of restarts (statistics)
    int n_skip;                 // number of skipped epochs (statistics)
    // previous epoch, for the range rate from the carrier phase difference
    gtime_t tprev;
    long epoch;                 // epoch counter
    long sat_epoch[MAXSAT];     // epoch counter of the stored data of each satellite (0: none)
    double rs_prev[MAXSAT][3], dts_prev[MAXSAT], L_prev[MAXSAT];
    uint8_t code_prev[MAXSAT];
} ekf_pvt_t;

// restart the filter
void ekf_pvt_reset(ekf_pvt_t *e);

// one epoch, call after a successful pntpos() with the same obs, nav, sol and ssat.
// rr: output position (ECEF, m). Returns 1 if rr is the filter position (converged and this
// epoch accepted), 0 otherwise (use the pntpos solution).
// carrier_bad: NULL or MAXSAT flags (index sat - 1), 1 = do not use the carrier phase of the satellite
// (undetected slip, see hatch_smooth.h); its range rate then comes from the Doppler only.
int ekf_pvt_step(ekf_pvt_t *e, const obsd_t *obs, int n, const nav_t *nav, const sol_t *sol,
                 const ssat_t *ssat, const uint8_t *carrier_bad, double *rr);

// filter velocity (ECEF, m/s) and 1-sigma position (m, sqrt of the trace of the position covariance)
void ekf_pvt_vel(const ekf_pvt_t *e, double *vel);
double ekf_pvt_sigma(const ekf_pvt_t *e);

#endif
