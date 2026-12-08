// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Cycle-slip detector by time-differenced carrier phase (TDCP), see slip_tdcp.h.
//
// Per satellite and frequency: z = lam * L - rho + c * dts (m), rho = geometric range with
// Sagnac to the approximate receiver position, dts = satellite clock (broadcast ephemeris).
// Between two epochs: y = z(t) - z(t-1) = -u . dx + dclk (u: unit vector receiver to satellite,
// dx: receiver displacement, dclk: receiver clock change, common to all satellites). dx and dclk
// are fitted on L1 (>= 5 satellites), dropping the worst residual while it is > thr and more than
// 5 satellites remain; L2 is then checked with the same dx and dclk (inter-frequency bias is
// constant). |residual| > thr flags a slip. GPS only by default: one clock term serves all
// tested satellites and adding Galileo gave mixed results (more false fixes in kinematic nf=2),
// see data/l2_fit_1022/RESULTATS_tdcp.md. Measured noise without slip (rover, 2026-10-22):
// L1 median 0.8 mm / 99 % 5 mm, L2 median 3.4 mm / 99 % 31 mm.

#include <math.h>
#include <string.h>
#include "slip_tdcp.h"

#define MAXTD   1.5                 // maximum time between two epochs (s)
#define MINSAT  5                   // minimum L1 satellites for the fit
#define ELMIN   (5.0 * D2R)         // satellites below this elevation are ignored (TDCP needs no
                                    // tropo/multipath model over 1 s; 15 deg left only 4 GPS sats
                                    // on 2026-10-25 and the detector was silent)

typedef struct {
    double z[2];                    // lam * L - rho + c * dts (m)
    double u[3];                    // unit vector receiver to satellite
    uint8_t ok[2];                  // phase of frequency f usable
} tsat_t;

static int g_on = 0, g_sys = SYS_GPS, g_mode = 0;
static double g_thr = SLIP_TDCP_THR;
static tsat_t g_prev[MAXSAT], g_cur[MAXSAT];
static gtime_t g_tprev;
static int g_have = 0;
static slip_tdcp_stat_t g_st;

void slip_tdcp_reset(void)
{
    memset(g_prev, 0, sizeof(g_prev));
    g_have = 0;
}

void slip_tdcp_config(int on, double thr, int sysmask, int mode)
{
    g_on = on;
    g_mode = mode;
    g_thr = thr > 0.0 ? thr : SLIP_TDCP_THR;
    g_sys = sysmask ? sysmask : SYS_GPS;
    memset(&g_st, 0, sizeof(g_st));
    slip_tdcp_reset();
}

int slip_tdcp_enabled(void) { return g_on; }

void slip_tdcp_get_stat(slip_tdcp_stat_t *st) { *st = g_st; }

// least squares fit of y = a . x (4 unknowns) on the satellites with use[] set
static int fit(const double *a, const double *y, const uint8_t *use, int n, double *x)
{
    double A[4 * MAXOBS], v[MAXOBS], Q[16];
    int m = 0;
    for (int i = 0; i < n; i++) {
        if (!use[i]) continue;
        for (int k = 0; k < 4; k++) A[k + 4 * m] = a[k + 4 * i];
        v[m++] = y[i];
    }
    return lsq(A, v, 4, m, x, Q) == 0;
}

static double resid(const double *a, double y, const double *x)
{
    return y - (a[0] * x[0] + a[1] * x[1] + a[2] * x[2] + a[3] * x[3]);
}

// Largest set of satellites consistent (|residual| <= thr) with one 4-parameter model, searched
// over all 4-satellite subsets (n <= MAXCON, 1820 subsets for 16). Ties: smallest sum of squares.
// Returns the number of inliers (use[] set), 0 if fewer than MINSAT.
#define MAXCON  16
static int consensus(const double *a, const double *y, int n, uint8_t *use)
{
    if (n > MAXCON) n = MAXCON;
    int best = 0; double bsse = 0.0;
    uint8_t sub[MAXOBS], in[MAXOBS];
    double x[4];
    for (int i = 0; i < n; i++) use[i] = 0;
    for (int p = 0; p < n - 3; p++) for (int q = p + 1; q < n - 2; q++)
    for (int r = q + 1; r < n - 1; r++) for (int s = r + 1; s < n; s++) {
        memset(sub, 0, sizeof(sub));
        sub[p] = sub[q] = sub[r] = sub[s] = 1;
        if (!fit(a, y, sub, n, x)) continue;
        int ni = 0; double sse = 0.0;
        for (int i = 0; i < n; i++) {
            double e = resid(a + 4 * i, y[i], x);
            in[i] = fabs(e) <= g_thr;
            if (in[i]) { ni++; sse += e * e; }
        }
        if (ni > best || (ni == best && sse < bsse)) {
            best = ni; bsse = sse;
            memcpy(use, in, n);
        }
    }
    return best >= MINSAT ? best : 0;
}

int slip_tdcp_check(obsd_t *obs, int n, const nav_t *nav, const double *rr)
{
    static double rs[6 * MAXOBS], dts[2 * MAXOBS], var[MAXOBS];
    static int svh[MAXOBS];
    int nslip = 0;

    if (!g_on || n <= 0) return 0;
    if (n > MAXOBS) n = MAXOBS;
    gtime_t t = obs[0].time;
    int dt_ok = g_have && fabs(timediff(t, g_tprev)) < MAXTD && timediff(t, g_tprev) > 0.0;
    memset(g_cur, 0, sizeof(g_cur));
    if (!rr || norm(rr, 3) < 1e6) {                  // no position: nothing to test, state lost
        g_have = 0;
        return 0;
    }
    double pos[3], azel[2], e[3];
    ecef2pos(rr, pos);
    satposs(t, obs, n, nav, EPHOPT_BRDC, rs, dts, var, svh);

    int idx[MAXOBS], ni = 0;                         // satellites with a usable model
    for (int i = 0; i < n; i++) {
        int sat = obs[i].sat, sys = satsys(sat, NULL);
        if (sat <= 0 || sat > MAXSAT || !(sys & g_sys) || svh[i] < 0) continue;
        if (norm(rs + 6 * i, 3) < 1e6 || dts[2 * i] == 0.0) continue;
        double rho = geodist(rs + 6 * i, rr, e);
        if (rho <= 0.0) continue;
        satazel(pos, e, azel);
        if (azel[1] < ELMIN) continue;
        tsat_t *c = &g_cur[sat - 1];
        for (int f = 0; f < 2; f++) {
            double fr = sat2freq(sat, obs[i].code[f], nav), lam = fr > 0.0 ? CLIGHT / fr : 0.0;
            if (obs[i].L[f] == 0.0 || lam <= 0.0) continue;
            c->z[f] = lam * obs[i].L[f] - rho + CLIGHT * dts[2 * i];
            c->ok[f] = 1;
        }
        for (int k = 0; k < 3; k++) c->u[k] = e[k];
        if (c->ok[0] || c->ok[1]) idx[ni++] = i;
    }
    if (dt_ok) {
        double a1[4 * MAXOBS], y1[MAXOBS], x[4];
        uint8_t use[MAXOBS];
        int k1[MAXOBS], n1 = 0;                      // L1 satellites present in both epochs
        for (int q = 0; q < ni; q++) {
            int s = obs[idx[q]].sat - 1;
            if (!g_cur[s].ok[0] || !g_prev[s].ok[0]) continue;
            for (int k = 0; k < 3; k++) a1[k + 4 * n1] = -g_cur[s].u[k];
            a1[3 + 4 * n1] = 1.0;
            y1[n1] = g_cur[s].z[0] - g_prev[s].z[0];
            k1[n1] = idx[q];
            use[n1++] = 1;
        }
        if (n1 >= MINSAT) {
            int nuse = n1, ok;
            double r1[MAXOBS];
            if (g_mode == 1 && n1 <= MAXCON && consensus(a1, y1, n1, use)) {
                nuse = 0;                            // keep the consensus set, refit on it
                for (int i = 0; i < n1; i++) nuse += use[i];
                if (nuse < MINSAT) for (int i = 0; i < n1; i++) use[i] = 1;
            }
            for (;;) {
                if (!(ok = fit(a1, y1, use, n1, x))) break;
                int worst = -1; double rw = 0.0;
                for (int i = 0; i < n1; i++) {
                    r1[i] = use[i] ? y1[i] - (a1[4 * i] * x[0] + a1[4 * i + 1] * x[1] + a1[4 * i + 2] * x[2] +
                                              a1[4 * i + 3] * x[3]) : 0.0;
                    if (fabs(r1[i]) > rw) { rw = fabs(r1[i]); worst = i; }
                }
                if (rw > g_thr && nuse > MINSAT) { use[worst] = 0; nuse--; }
                else break;
            }
            if (ok) {
                g_st.n_epoch++;
                for (int i = 0; i < n1; i++) {       // dropped ones: residual of the final fit
                    double r = y1[i] - (a1[4 * i] * x[0] + a1[4 * i + 1] * x[1] + a1[4 * i + 2] * x[2] +
                                        a1[4 * i + 3] * x[3]);
                    if (fabs(r) > g_thr) {
                        obsd_t *o = obs + k1[i];
                        o->LLI[0] |= 1; nslip++; g_st.n_slip[0]++;
                        g_st.n_sys[satsys(o->sat, NULL) == SYS_GAL ? 1 : 0]++;
                    }
                }
                for (int q = 0; q < ni; q++) {       // L2 with the dx, dclk of L1
                    int s = obs[idx[q]].sat - 1;
                    if (!g_cur[s].ok[1] || !g_prev[s].ok[1]) continue;
                    const double *u = g_cur[s].u;
                    double y = g_cur[s].z[1] - g_prev[s].z[1];
                    double r = y - (-u[0] * x[0] - u[1] * x[1] - u[2] * x[2] + x[3]);
                    if (fabs(r) > g_thr) {
                        obsd_t *o = obs + idx[q];
                        o->LLI[1] |= 1; nslip++; g_st.n_slip[1]++;
                        g_st.n_sys[satsys(o->sat, NULL) == SYS_GAL ? 1 : 0]++;
                    }
                }
            }
        }
    }
    memcpy(g_prev, g_cur, sizeof(g_prev));
    g_tprev = t;
    g_have = 1;
    return nslip;
}
