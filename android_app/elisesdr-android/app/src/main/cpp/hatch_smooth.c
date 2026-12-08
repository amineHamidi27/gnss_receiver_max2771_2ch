// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses RTKLIB by Tomoji Takasu (BSD-2-Clause)
//
// Hatch filter: Ps = P / n + (n - 1) / n * (Ps_prev + lambda * (L - L_prev)), n <= smooth_s / epoch_s.
// Slot 0 (L1) and, since 2026-11-14, slot 1 (L2/E5b, own state, restarted with L1).
// Applied only to the copy of the observations given to pntpos(): the raw observations (log, RTCM,
// RTK) are not changed. Restart on a cycle slip or unknown half cycle (LLI), a gap, a change of
// signal, a code/carrier jump (e.g. the 20 ms pseudorange step when the TOW is corrected), or a
// steady drift of code minus carrier (slope check, see hatch_smooth.h).
// Test on the capture of 2026-10-12: 2D spread 25.9 m -> 5.9 m (own solver, 100 s);
// gnss-sdr with carrier smoothing: 11.3 m -> 8.1 m.
#include <math.h>
#include <string.h>
#include "hatch_smooth.h"

#define NSLOPE 64               // samples kept per satellite (1 Hz, > HATCH_SLIP_WIN)

int hatch_slip_check = 0;   // off by default until field-tested (reviewer 2026-10-21: false alarms possible on weak signals)

static double Ps[MAXSAT], Pr[MAXSAT], Lr[MAXSAT], ns[MAXSAT];
static gtime_t ts[MAXSAT];
static uint8_t cs[MAXSAT];
static double st[MAXSAT][NSLOPE], sv[MAXSAT][NSLOPE];   // time (s) and code - carrier range (m)
static int sn[MAXSAT];                                   // number of samples (oldest first)
static uint8_t slipped[MAXSAT];                          // 1: code-minus-carrier drifts (carrier not trusted)
static int n_slip = 0;

// second frequency (slot 1, e.g. GPS L2C, Galileo E5b): same filter, own state. Before 2026-11-14
// only L1 was smoothed, and the dual-frequency iono-free solution of sdr_pvt.c (IFLC) combined the
// smoothed L1 with the raw L2, whose noise the combination amplifies by 1.5.
static double Ps2[MAXSAT], Pr2[MAXSAT], Lr2[MAXSAT], ns2[MAXSAT];
static gtime_t ts2[MAXSAT];
static uint8_t cs2[MAXSAT];

void hatch_smooth_reset(void)
{
    memset(Ps, 0, sizeof(Ps)); memset(Pr, 0, sizeof(Pr)); memset(Lr, 0, sizeof(Lr));
    memset(ns, 0, sizeof(ns)); memset(ts, 0, sizeof(ts)); memset(cs, 0, sizeof(cs));
    memset(sn, 0, sizeof(sn)); memset(slipped, 0, sizeof(slipped));
    memset(Ps2, 0, sizeof(Ps2)); memset(Pr2, 0, sizeof(Pr2)); memset(Lr2, 0, sizeof(Lr2));
    memset(ns2, 0, sizeof(ns2)); memset(ts2, 0, sizeof(ts2)); memset(cs2, 0, sizeof(cs2));
    n_slip = 0;
}

// Hatch filter of slot 1 (no slope check: the L1 check flags the satellite for the EKF).
// The L2 filter also restarts when the L1 filter of the satellite restarts (reset1), so that both
// frequencies of the iono-free combination are smoothed over the same interval. Known limit
// (reviewer 2026-11-14): an L2-only restart (L2 slip or gap) does not restart L1, so for up to
// nmax epochs L1 and L2 have different lengths and the iono-divergence bias of the two smoothed
// codes no longer cancels exactly in IFLC. Restarting L1 too would lose the L1 smoothing at every
// L2 gap (30 % of L2 epochs missing on 2026-10-22), which costs more in the usual L1-only mode.
static void smooth_l2(obsd_t *d, const nav_t *nav, int nmax, double epoch_s, int reset1)
{
    int k = d->sat - 1;
    double fr = d->code[1] ? sat2freq(d->sat, d->code[1], nav) : 0.0;
    double lam = fr > 0.0 ? CLIGHT / fr : 0.0;
    if (nmax <= 1 || d->P[1] == 0.0 || d->L[1] == 0.0 || !(lam > 0.0 && lam < 1.0)) {
        ns2[k] = 0.0;
        return;
    }
    double dt = timediff(d->time, ts2[k]);
    double dL = lam * (d->L[1] - Lr2[k]);
    double P = d->P[1];
    int reset = reset1 || ns2[k] <= 0.0 || (d->LLI[1] & 3) || cs2[k] != d->code[1] ||
                dt <= 0.0 || dt > 1.5 * epoch_s + 0.5 ||
                fabs((P - Pr2[k]) - dL) > 30.0;
    if (reset) {
        ns2[k] = 1.0; Ps2[k] = P;
    } else {
        if (ns2[k] < nmax) ns2[k] += 1.0;
        Ps2[k] = P / ns2[k] + (ns2[k] - 1.0) / ns2[k] * (Ps2[k] + dL);
    }
    Pr2[k] = P; Lr2[k] = d->L[1]; ts2[k] = d->time; cs2[k] = d->code[1];
    d->P[1] = Ps2[k];
}

int hatch_slip_count(void) { return n_slip; }

int hatch_slip_flag(int sat) { return sat >= 1 && sat <= MAXSAT ? slipped[sat - 1] : 0; }

const uint8_t *hatch_slip_flags(void) { return slipped; }

// push one (t, code - carrier) sample, keep the last HATCH_SLIP_WIN s, 1 Hz at most
static void slope_push(int k, double t, double cmc)
{
    if (sn[k] > 0 && t - st[k][sn[k] - 1] < 0.9) return;
    if (sn[k] >= NSLOPE) {
        memmove(st[k], st[k] + 1, sizeof(double) * (NSLOPE - 1));
        memmove(sv[k], sv[k] + 1, sizeof(double) * (NSLOPE - 1));
        sn[k]--;
    }
    st[k][sn[k]] = t; sv[k][sn[k]] = cmc; sn[k]++;
}

// least squares slope (m/s) of the samples of the last HATCH_SLIP_WIN s, 0 with too few samples
static double slope_get(int k)
{
    int n = sn[k], i0 = 0;
    while (i0 < n && st[k][n - 1] - st[k][i0] > HATCH_SLIP_WIN) i0++;
    int m = n - i0;
    if (m < HATCH_SLIP_MINN) return 0.0;
    double t0 = st[k][i0], mt = 0.0, mv = 0.0, sxy = 0.0, sxx = 0.0;
    for (int i = i0; i < n; i++) { mt += st[k][i] - t0; mv += sv[k][i]; }
    mt /= m; mv /= m;
    for (int i = i0; i < n; i++) {
        double dt = st[k][i] - t0 - mt;
        sxy += dt * (sv[k][i] - mv); sxx += dt * dt;
    }
    return sxx > 0.0 ? sxy / sxx : 0.0;
}

void hatch_smooth_obs(obsd_t *obs, int n, const nav_t *nav, double smooth_s, double epoch_s)
{
    int nmax = (int)(smooth_s / (epoch_s > 0.0 ? epoch_s : 1.0) + 0.5);
    
    for (int i = 0; i < n; i++) {
        obsd_t *d = obs + i;
        int k = d->sat - 1;
        if (k < 0 || k >= MAXSAT) continue;
        double lam = CLIGHT / sat2freq(d->sat, d->code[0], nav);
        if (nmax <= 1 || d->P[0] == 0.0 || d->L[0] == 0.0 || !(lam > 0.0 && lam < 1.0)) {
            ns[k] = 0.0; sn[k] = 0; slipped[k] = 0;
            ns2[k] = 0.0;                                   // no L1 smoothing: keep L2 raw too
            continue;
        }
        double dt = timediff(d->time, ts[k]);
        double dL = lam * (d->L[0] - Lr[k]);
        int reset = ns[k] <= 0.0 || (d->LLI[0] & 3) || cs[k] != d->code[0] ||
                    dt <= 0.0 || dt > 1.5 * epoch_s + 0.5 ||
                    fabs((d->P[0] - Pr[k]) - dL) > 30.0;
        double P = d->P[0];
        
        // slope of code - carrier: history restarts together with the filter. While the slope stays
        // above the threshold the carrier is not trusted: the satellite keeps the raw code (the
        // filter is restarted every epoch) and the flag is given to the EKF; it is released when
        // the window is clean again or after a flagged cycle slip.
        double tsec = (double)d->time.time + d->time.sec;
        if (reset) { sn[k] = 0; slipped[k] = 0; }
        slope_push(k, tsec, P - lam * d->L[0]);
        if (!reset && hatch_slip_check) {
            int bad = fabs(slope_get(k)) > HATCH_SLIP_THR;
            if (bad && !slipped[k]) n_slip++;
            slipped[k] = bad;
            if (bad) reset = 1;
        } else if (!hatch_slip_check) {
            slipped[k] = 0;
        }
        if (reset) {
            ns[k] = 1.0; Ps[k] = P;
        } else {
            if (ns[k] < nmax) ns[k] += 1.0;
            Ps[k] = P / ns[k] + (ns[k] - 1.0) / ns[k] * (Ps[k] + dL);
        }
        Pr[k] = P; Lr[k] = d->L[0]; ts[k] = d->time; cs[k] = d->code[0];
        d->P[0] = Ps[k];
        smooth_l2(d, nav, nmax, epoch_s, reset);
    }
}
