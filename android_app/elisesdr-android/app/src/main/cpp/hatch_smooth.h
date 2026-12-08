// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses RTKLIB by Tomoji Takasu (BSD-2-Clause)
//
// Carrier smoothing of the L1 pseudoranges (Hatch filter) with a code-minus-carrier slope check.
// Moved out of sdr_pvt.c so that it can be replayed offline (see tools/port_ekf in the notes).
#ifndef HATCH_SMOOTH_H
#define HATCH_SMOOTH_H

#include "rtklib.h"

// Slope check: a satellite whose (code - carrier range) drifts steadily is a carrier cycle slip
// the receiver did not flag (the one-epoch 30 m jump test cannot see it). The slope is a least
// squares fit over the last HATCH_SLIP_WIN s (1 Hz samples). The thresholds come from the
// capture of 2026-10-12 (Pocket SDR RINEX, 40 s windows, healthy satellites: p99 0.27 m/s,
// max 0.34 m/s; the satellite with the slip: 0.79 m/s).
#define HATCH_SLIP_WIN   40.0   // fit window (s)
#define HATCH_SLIP_MINN  30     // min number of samples in the window
#define HATCH_SLIP_THR   0.40   // |slope| above which smoothing restarts (m/s)

extern int hatch_slip_check;    // 1: slope check on, 0: off (default, previous validated behaviour)

// smooth obs[i].P[0] in place. smooth_s: filter length (s), epoch_s: epoch interval (s)
void hatch_smooth_obs(obsd_t *obs, int n, const nav_t *nav, double smooth_s, double epoch_s);
// forget all satellites (new session / test)
void hatch_smooth_reset(void);
// number of satellites flagged by the slope check since the last reset (a satellite counts again
// each time it is flagged after having been released)
int hatch_slip_count(void);
// 1 while satellite sat (1..MAXSAT) is flagged by the slope check (its carrier is not trusted)
int hatch_slip_flag(int sat);
// the flags of all satellites, indexed sat - 1 (valid until the next call of hatch_smooth_obs)
const uint8_t *hatch_slip_flags(void);

#endif
