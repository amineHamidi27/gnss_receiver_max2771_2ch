// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Cycle-slip detector by time-differenced carrier phase (TDCP), rover only, opt-in.
// Used by rtk_engine.c (app) and test/native/rtk_replay.c (offline) on the rover observations
// given to rtkpos(). Reference implementation in Python: tools/tdcp_slip.py.

#ifndef SLIP_TDCP_H
#define SLIP_TDCP_H

#include "rtklib.h"

#define SLIP_TDCP_THR   0.05        // default residual threshold (m)

typedef struct {
    long n_epoch;                   // epochs tested (>= 5 L1 satellites, previous epoch <= 1.5 s before)
    long n_slip[2];                 // slips flagged per frequency (L1, L2)
    long n_sys[2];                  // ... of which GPS, Galileo
} slip_tdcp_stat_t;

// enable the detector (0: off, default), threshold thr (m, <= 0: SLIP_TDCP_THR) and the
// satellite systems tested (SYS_xxx mask, 0: GPS only) and the robust fit: mode 0 drops the
// worst residual one by one (reference Python), mode 1 first looks for the largest set of
// satellites consistent with one displacement + clock (exhaustive 4-satellite subsets), which
// also works when several satellites slip at once. Resets the state.
void slip_tdcp_config(int on, double thr, int sysmask, int mode);
int slip_tdcp_enabled(void);
void slip_tdcp_reset(void);
void slip_tdcp_get_stat(slip_tdcp_stat_t *st);

// Test the rover epoch obs[0..n-1] (all of the same time, one entry per satellite) with the
// approximate receiver position rr (ECEF, m; metre level is enough, NULL or |rr| < 1e6: unknown).
// A slip on frequency f sets bit 0 of obs[i].LLI[f] (RTKLIB then resets that ambiguity).
// Returns the number of slips flagged. Does nothing when disabled.
int slip_tdcp_check(obsd_t *obs, int n, const nav_t *nav, const double *rr);

#endif
