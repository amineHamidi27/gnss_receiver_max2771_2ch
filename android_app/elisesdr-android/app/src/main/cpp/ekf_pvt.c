// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses RTKLIB by Tomoji Takasu (BSD-2-Clause)
//
// Static EKF after pntpos(), see ekf_pvt.h.
//
// Measurements come from pntpos itself: for a satellite used in the solution,
//   resp = P - (r + dtr + isb - c*dts + dion + dtrp)             (pntpos.c rescode)
// so the corrected pseudorange (satellite clock, group delay, ionosphere and troposphere
// removed, as pntpos computed them) is
//   z = r(sol.rr) + resp + c*(dtr[0] + dtr[sys])
// independent of the filter state. The filter model is h = |S - r| + b_sys.
// Doppler (RINEX sign, positive when approaching), as estvel() in pntpos.c:
//   -lambda*D + c*dts' = e.(vs - v) + earth rotation term + clock drift
#include <math.h>
#include <string.h>
#include "ekf_pvt.h"

#define IPOS   0
#define IVEL   3
#define IDRF   6
#define IBIAS  7

int ekf_use_doppler = 1;       // 0: pseudoranges only (tests)
// Replay of 6 sessions with C/N0 (2026-10-13 .. 10-28, test/native/replay.c, 3D rms to the RTK reference):
// Hatch + EKF: mode 0 5.93 m, mode 1 4.43 m, mode 2 4.63 m (better than mode 0 on 6/6);
// raw + EKF:   mode 0 5.75 m, mode 1 6.56 m (one session 5.8 -> 12.7 m, max 102 m), mode 2 5.03 m.
// Mode 1 trusts strong signals too much (1.2 m at 50 dB-Hz while the slow code error is 2-4 m).
int ekf_cn0_weight = 2;        // 0: elevation law, 1: C/N0 law, 2: C/N0 law + EKF_CN0_FLOOR (default)
double ekf_cn0_k = EKF_CN0_K;
double ekf_sig_dop = EKF_SIG_DOP, ekf_sig_rate = EKF_SIG_RATE, ekf_sig_code = EKF_SIG_CODE;   // tunable for the offline tests

// system index of the clock bias (QZS is treated as GPS by pntpos)
static int sys_idx(int sys)
{
    switch (sys) {
        case SYS_GPS: case SYS_QZS: return 0;
        case SYS_GLO: return 1;
        case SYS_GAL: return 2;
        case SYS_CMP: return 3;
        case SYS_IRN: return 4;
    }
    return -1;
}

void ekf_pvt_reset(ekf_pvt_t *e)
{
    int n_reset = e->n_reset, n_skip = e->n_skip;
    memset(e, 0, sizeof(*e));
    e->n_reset = n_reset; e->n_skip = n_skip;
}

static void init_state(ekf_pvt_t *e, gtime_t t, const double *rr)
{
    if (e->valid) e->n_reset++;
    // the previous-epoch data (carrier phase difference) is kept
    memset(e->x, 0, sizeof(e->x)); memset(e->P, 0, sizeof(e->P)); memset(e->bias_init, 0, sizeof(e->bias_init));
    e->nupd = e->nrej = e->n_meas = e->n_gated = 0;
    e->valid = 1; e->time = t; e->t_upd = t;
    for (int i = 0; i < 3; i++) { e->x[IPOS + i] = rr[i]; e->P[i][i] = 100.0; e->P[IVEL + i][IVEL + i] = 10.0; }
    e->P[IDRF][IDRF] = 1e4;
}

// after a signal outage of a converged static filter: the position is kept (sigma 10 m), the
// velocity, clock drift and clock biases restart (the biases from the next pntpos solution)
static void keep_position(ekf_pvt_t *e)
{
    double pos[3] = {e->x[IPOS], e->x[IPOS + 1], e->x[IPOS + 2]};
    e->n_reset++;
    memset(e->x, 0, sizeof(e->x)); memset(e->P, 0, sizeof(e->P)); memset(e->bias_init, 0, sizeof(e->bias_init));
    for (int i = 0; i < 3; i++) { e->x[IPOS + i] = pos[i]; e->P[i][i] = 100.0; e->P[IVEL + i][IVEL + i] = 10.0; }
    e->P[IDRF][IDRF] = 1e4;
}

// x = F x, P = F P F' + Q (constant velocity, common oscillator for all the biases)
static void predict(ekf_pvt_t *e, double dt)
{
    double F[EKF_NX][EKF_NX] = {{0}}, FP[EKF_NX][EKF_NX], Q[EKF_NX][EKF_NX] = {{0}};
    for (int i = 0; i < EKF_NX; i++) F[i][i] = 1.0;
    for (int i = 0; i < 3; i++) F[IPOS + i][IVEL + i] = dt;
    for (int j = 0; j < EKF_NSYS; j++) F[IBIAS + j][IDRF] = dt;
    
    double q = EKF_Q_ACC, d2 = dt * dt, d3 = d2 * dt;
    for (int i = 0; i < 3; i++) {
        Q[i][i] = q * d3 / 3.0;
        Q[i][IVEL + i] = Q[IVEL + i][i] = q * d2 / 2.0;
        Q[IVEL + i][IVEL + i] = q * dt;
    }
    Q[IDRF][IDRF] = EKF_Q_DRIFT * dt;
    for (int j = 0; j < EKF_NSYS; j++) {
        int a = IBIAS + j;
        Q[a][a] = EKF_Q_BIAS * dt + EKF_Q_DRIFT * d3 / 3.0;
        Q[a][IDRF] = Q[IDRF][a] = EKF_Q_DRIFT * d2 / 2.0;
        for (int k = 0; k < EKF_NSYS; k++) if (k != j) Q[a][IBIAS + k] = EKF_Q_DRIFT * d3 / 3.0;
    }
    double xn[EKF_NX];
    for (int i = 0; i < EKF_NX; i++) {
        xn[i] = 0.0;
        for (int j = 0; j < EKF_NX; j++) xn[i] += F[i][j] * e->x[j];
    }
    memcpy(e->x, xn, sizeof(xn));
    for (int i = 0; i < EKF_NX; i++) for (int j = 0; j < EKF_NX; j++) {
        FP[i][j] = 0.0;
        for (int k = 0; k < EKF_NX; k++) FP[i][j] += F[i][k] * e->P[k][j];
    }
    for (int i = 0; i < EKF_NX; i++) for (int j = 0; j < EKF_NX; j++) {
        double s = Q[i][j];
        for (int k = 0; k < EKF_NX; k++) s += FP[i][k] * F[j][k];
        e->P[i][j] = s;
    }
}

typedef struct {
    double H[EKF_NX];           // sparse in practice (<= 10 entries)
    double z, h, var;           // measurement, prediction, variance
    int dop;                    // 1: Doppler
    int ok;                     // passed the gate
} meas_t;

// P += -K H P for one scalar measurement, x += K nu, nu given
static void scalar_update(ekf_pvt_t *e, const double *H, double nu, double var)
{
    double PH[EKF_NX], S = var;
    for (int i = 0; i < EKF_NX; i++) {
        PH[i] = 0.0;
        for (int j = 0; j < EKF_NX; j++) PH[i] += e->P[i][j] * H[j];
        S += H[i] * PH[i];
    }
    if (!(S > 0.0)) return;
    double K[EKF_NX];
    for (int i = 0; i < EKF_NX; i++) K[i] = PH[i] / S;
    for (int i = 0; i < EKF_NX; i++) e->x[i] += K[i] * nu;
    for (int i = 0; i < EKF_NX; i++) for (int j = 0; j < EKF_NX; j++) e->P[i][j] -= K[i] * PH[j];
    for (int i = 0; i < EKF_NX; i++) for (int j = i + 1; j < EKF_NX; j++) {
        double m = 0.5 * (e->P[i][j] + e->P[j][i]);
        e->P[i][j] = e->P[j][i] = m;
    }
}

static int step_core(ekf_pvt_t *e, const obsd_t *obs, int n, const nav_t *nav, const sol_t *sol,
                     const ssat_t *ssat, const uint8_t *carrier_bad, double *rr_out, const double *rs,
                     const double *dts)
{
    meas_t M[2 * MAXOBS];                   // 2 * 96 * ~130 B on the stack
    gtime_t t = obs[0].time;
    
    // (re)start: first epoch, time gap, too many rejected epochs.
    // Since 2026-11-15 a converged filter holds its (static) position instead of giving the epoch
    // back to pntpos: on 2026-11-15 the oscillator jumped by 15-30 Hz in 1 s, every channel lost
    // lock, and the pntpos solutions around each event were 90-670 m away and went to the map.
    double dt = e->valid ? timediff(t, e->time) : 0.0;
    int conv = e->valid && e->nupd >= EKF_MIN_UPD;
    // the hold is limited by the time since the last accepted update (e->t_upd), not since the last
    // call, and keep_position() keeps nrej: sparse wrong epochs still lead to a restart (reviewer)
    if (!e->valid || dt <= 0.0 || e->nrej >= EKF_MAX_REJ ||
        (dt > EKF_GAP_S && !(conv && timediff(t, e->t_upd) <= EKF_HOLD_S))) {
        init_state(e, t, sol->rr);
        return 0;
    }
    double pos0[3] = {e->x[IPOS], e->x[IPOS + 1], e->x[IPOS + 2]};   // held epochs do not move (static)
    if (dt > EKF_GAP_S) keep_position(e);   // signal outage of a static receiver: clock states restart
    else predict(e, dt);
    e->time = t;
    
    // pntpos farther than 100 m from the (static) state: the filter or the solution is wrong.
    // A converged filter counts a rejected epoch (restart after EKF_MAX_REJ of them in a row).
    double d2 = 0.0;
    for (int i = 0; i < 3; i++) d2 += SQR(sol->rr[i] - e->x[IPOS + i]);
    if (d2 > SQR(EKF_JUMP_M)) {
        if (!conv) {
            init_state(e, t, sol->rr);
            return 0;
        }
        e->nrej++; e->n_skip++;
        for (int i = 0; i < 3; i++) rr_out[i] = e->x[IPOS + i] = pos0[i];
        return 1;
    }
    double vel[3] = {e->x[IVEL], e->x[IVEL + 1], e->x[IVEL + 2]};
    int nm = 0;
    // Known limit (reviewer 2026-11-15): the C/N0 law was fitted on single-frequency L1 code, but
    // when every satellite is dual-frequency update_sol() (sdr_pvt.c) gives the L1/L2 iono-free
    // pseudorange, about 3 times noisier. Two guards were tried on the 6 replays (elevation law, or
    // variance x 9, on those epochs): both made raw+EKF diverge on rtk_pll5_1028 (4.5 -> 13.2 m,
    // max 102 m) where the mix of laws changes from epoch to epoch. Left without guard.
    for (int i = 0; i < n; i++) {
        int sat = obs[i].sat, sys = satsys(sat, NULL), si = sys_idx(sys);
        if (sat < 1 || sat > MAXSAT || si < 0 || !ssat[sat - 1].vs) continue;
        if (norm(rs + 6 * i, 3) <= 0.0) continue;
        double el = ssat[sat - 1].azel[1], w = 1.0 / fmax(sin(el), 0.1), ex[3];
        double r_sol = geodist(rs + 6 * i, sol->rr, ex);
        if (r_sol <= 0.0) continue;
        double bias_lsq = CLIGHT * (sol->dtr[0] + (si > 0 ? sol->dtr[si] : 0.0));
        
        // bias of a system seen for the first time: pntpos value
        if (!e->bias_init[si]) {
            e->x[IBIAS + si] = bias_lsq;
            for (int j = 0; j < EKF_NX; j++) e->P[IBIAS + si][j] = e->P[j][IBIAS + si] = 0.0;
            e->P[IBIAS + si][IBIAS + si] = 100.0;
            e->bias_init[si] = 1;
        }
        double r = geodist(rs + 6 * i, e->x + IPOS, ex);
        if (r <= 0.0) continue;
        
        // pseudorange
        meas_t *m = M + nm++;
        memset(m, 0, sizeof(*m));
        m->H[IPOS] = -ex[0]; m->H[IPOS + 1] = -ex[1]; m->H[IPOS + 2] = -ex[2];
        m->H[IBIAS + si] = 1.0;
        m->z = r_sol + ssat[sat - 1].resp[0] + bias_lsq;
        m->h = r + e->x[IBIAS + si];
        m->var = SQR(ekf_sig_code * w);
        if (ekf_cn0_weight && obs[i].SNR[0] > 0) {
            double cn0 = fmin(fmax(obs[i].SNR[0] * SNR_UNIT, EKF_CN0_MIN), EKF_CN0_MAX);
            m->var = ekf_cn0_k * pow(10.0, -(cn0 - 45.0) / 10.0);
            if (ekf_cn0_weight == 2) m->var += SQR(EKF_CN0_FLOOR);   // + slow code error (not C/N0 dependent)
        }
        
        // range rate. Preferred: carrier phase difference over the last epoch (as the Python
        // receiver), which is far less noisy than the instantaneous Doppler of the tracking loop:
        //   (dphi + c*d(dts) - [r(S_t,x) - r(S_t-1,x)]) / dt = -e.v + drift
        // Fallback: Doppler D (RINEX sign), as estvel() in pntpos.c:
        //   -lambda*D + c*dts' = e.(vs - v) + earth rotation term + drift
        double lam = 0.0, fq = sat2freq(sat, obs[i].code[0], nav);
        if (fq > 0.0) lam = CLIGHT / fq;
        if (lam <= 0.0 || !ekf_use_doppler) continue;
        const double *s = rs + 6 * i;
        if (!(carrier_bad && carrier_bad[sat - 1]) && e->sat_epoch[sat - 1] == e->epoch - 1 && e->epoch > 1 && obs[i].L[0] != 0.0 && e->L_prev[sat - 1] != 0.0 &&
            !(obs[i].LLI[0] & 3) && e->code_prev[sat - 1] == obs[i].code[0] && dt > 0.0 && dt < 2.5) {
            double ex2[3], r_prev = geodist(e->rs_prev[sat - 1], e->x + IPOS, ex2), r_now = r;
            if (r_prev > 0.0) {
                m = M + nm++;
                memset(m, 0, sizeof(*m));
                m->dop = 1;
                m->H[IVEL] = -ex[0]; m->H[IVEL + 1] = -ex[1]; m->H[IVEL + 2] = -ex[2];
                m->H[IDRF] = 1.0;
                m->z = (lam * (obs[i].L[0] - e->L_prev[sat - 1]) + CLIGHT * (dts[2 * i] - e->dts_prev[sat - 1])
                        - (r_now - r_prev)) / dt;
                m->h = -(ex[0] * vel[0] + ex[1] * vel[1] + ex[2] * vel[2]) + e->x[IDRF];
                m->var = SQR(ekf_sig_rate * w);
                continue;
            }
        }
        if (obs[i].D[0] != 0.0f && norm(s + 3, 3) > 0.0) {
            const double *vs = s + 3, k = OMGE / CLIGHT;
            double rate = (vs[0] - vel[0]) * ex[0] + (vs[1] - vel[1]) * ex[1] + (vs[2] - vel[2]) * ex[2]
                        + k * (vs[1] * e->x[IPOS] + s[1] * vel[0] - vs[0] * e->x[IPOS + 1] - s[0] * vel[1]);
            m = M + nm++;
            memset(m, 0, sizeof(*m));
            m->dop = 1;
            m->H[IVEL] = -ex[0] + k * s[1]; m->H[IVEL + 1] = -ex[1] - k * s[0]; m->H[IVEL + 2] = -ex[2];
            m->H[IDRF] = 1.0;
            m->z = -lam * obs[i].D[0] + CLIGHT * dts[1 + 2 * i];
            m->h = rate + e->x[IDRF];
            m->var = SQR(ekf_sig_dop * w);
        }
    }
    // 5-sigma gate on the innovations of the prediction
    int ncode = 0, ntot = 0;
    for (int i = 0; i < nm; i++) {
        double S = M[i].var, nu = M[i].z - M[i].h;
        for (int a = 0; a < EKF_NX; a++) {
            if (M[i].H[a] == 0.0) continue;
            for (int b = 0; b < EKF_NX; b++) S += M[i].H[a] * e->P[a][b] * M[i].H[b];
        }
        M[i].ok = fabs(nu) < EKF_GATE * sqrt(S);
        if (M[i].ok) { ntot++; if (!M[i].dop) ncode++; }
    }
    e->n_meas = ntot; e->n_gated = nm - ntot;
    if (ncode < EKF_MIN_MEAS || ntot < EKF_MIN_MEAS) {      // not enough: skip the update
        e->nrej++; e->n_skip++;
        if (!conv) return 0;
        for (int i = 0; i < 3; i++) rr_out[i] = e->x[IPOS + i] = pos0[i];   // hold the static position
        return 1;
    }
    // sequential scalar updates with the linearisation of the prediction (same as a batch update)
    double x0[EKF_NX];
    memcpy(x0, e->x, sizeof(x0));
    for (int i = 0; i < nm; i++) {
        if (!M[i].ok) continue;
        double nu = M[i].z - M[i].h;
        for (int a = 0; a < EKF_NX; a++) nu -= M[i].H[a] * (e->x[a] - x0[a]);
        scalar_update(e, M[i].H, nu, M[i].var);
    }
    e->nrej = 0; e->nupd++; e->t_upd = t;
    if (e->nupd < EKF_MIN_UPD) return 0;
    for (int i = 0; i < 3; i++) rr_out[i] = e->x[IPOS + i];
    return 1;
}

int ekf_pvt_step(ekf_pvt_t *e, const obsd_t *obs, int n, const nav_t *nav, const sol_t *sol,
                 const ssat_t *ssat, const uint8_t *carrier_bad, double *rr_out)
{
    double rs[6 * MAXOBS], dts[2 * MAXOBS], var[MAXOBS];
    int svh[MAXOBS];
    
    if (n <= 0 || n > MAXOBS || !ssat || sol->stat == SOLQ_NONE || sol->ns < 4) return 0;
    
    // satellite positions, velocities and clocks as in pntpos()
    satposs(obs[0].time, obs, n, nav, EPHOPT_BRDC, rs, dts, var, svh);
    e->epoch++;
    int stat = step_core(e, obs, n, nav, sol, ssat, carrier_bad, rr_out, rs, dts);
    
    // keep this epoch for the carrier phase difference of the next one (also after a restart)
    for (int i = 0; i < n; i++) {
        int k = obs[i].sat - 1;
        if (k < 0 || k >= MAXSAT || norm(rs + 6 * i, 3) <= 0.0) continue;
        memcpy(e->rs_prev[k], rs + 6 * i, sizeof(double) * 3);
        e->dts_prev[k] = dts[2 * i]; e->L_prev[k] = obs[i].L[0]; e->code_prev[k] = obs[i].code[0];
        e->sat_epoch[k] = e->epoch;
    }
    e->tprev = obs[0].time;
    return stat;
}

void ekf_pvt_vel(const ekf_pvt_t *e, double *vel)
{
    for (int i = 0; i < 3; i++) vel[i] = e->x[IVEL + i];
}

double ekf_pvt_sigma(const ekf_pvt_t *e)
{
    double s = 0.0;
    for (int i = 0; i < 3; i++) s += e->P[i][i];
    return sqrt(s > 0.0 ? s : 0.0);
}
