/*
 * SPDX-License-Identifier: BSD-2-Clause
 * Copyright (c) 2026 Mohamed Amine Hamidi Touati
 * Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
 *
 * Calcul de position (point unique) : moindres carrés itératifs sur x, y, z et le biais
 * d'horloge, avec rotation de la Terre pendant la propagation (Sagnac), corrections
 * d'horloge satellite, troposphère, ionosphère, masque d'élévation, DOP et exclusion
 * du satellite au plus grand résidu si le résidu rms reste anormal.
 */
#include <math.h>
#include <string.h>
#include "pvt.h"
#include "atmosphere.h"
#include "coordinates.h"
#include "gnss_config.h"

#define OMEGA_E   7.2921151467e-5
#define MAX_OBS   16
#define MAX_ITER  10
#define RMS_MAX   50.0      /* m : au-delà on tente d'exclure un satellite */

/* résout A x = b (4x4) et calcule l'inverse de A ; retourne 0 si singulière */
static int solve4(double A[4][4], double b[4], double x[4], double Ainv[4][4])
{
    double M[4][8];
    int i, j, k;

    for (i = 0; i < 4; i++) {
        for (j = 0; j < 4; j++) { M[i][j] = A[i][j]; M[i][j + 4] = (i == j); }
    }
    for (k = 0; k < 4; k++) {
        int p = k;
        for (i = k + 1; i < 4; i++) if (fabs(M[i][k]) > fabs(M[p][k])) p = i;
        if (fabs(M[p][k]) < 1e-12) return 0;
        if (p != k) for (j = 0; j < 8; j++) { double t = M[k][j]; M[k][j] = M[p][j]; M[p][j] = t; }
        for (j = k + 1; j < 8; j++) M[k][j] /= M[k][k];
        M[k][k] = 1.0;
        for (i = 0; i < 4; i++) {
            if (i == k) continue;
            const double f = M[i][k];
            for (j = k; j < 8; j++) M[i][j] -= f * M[k][j];
        }
    }
    for (i = 0; i < 4; i++) {
        x[i] = 0.0;
        for (j = 0; j < 4; j++) { Ainv[i][j] = M[i][j + 4]; x[i] += Ainv[i][j] * b[j]; }
    }
    return 1;
}

typedef struct {
    double rs[3], dts;
} satstate_t;

static int lsq(const gnss_obs_t *obs, const satstate_t *ss, const int *use, int n,
               const gps_iono_t *iono, double x[4], double Q[4][4], double *rms,
               int *nused, int *worst)
{
    int it, i, j, k;

    for (it = 0; it < MAX_ITER; it++) {
        double HtH[4][4] = {{0}}, Htv[4] = {0}, dx[4], llh[3] = {0};
        double vmax = 0.0, vsum = 0.0;
        const int have_pos = sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2]) > 1e6;
        int m = 0;

        if (have_pos) ecef2llh(x, llh);
        for (i = 0; i < n; i++) {
            double rs[3], d[3], r, az, el, h[4], v, tau;
            if (!use[i]) continue;
            /* rotation de la Terre pendant le trajet */
            tau = sqrt((ss[i].rs[0] - x[0]) * (ss[i].rs[0] - x[0]) +
                       (ss[i].rs[1] - x[1]) * (ss[i].rs[1] - x[1]) +
                       (ss[i].rs[2] - x[2]) * (ss[i].rs[2] - x[2])) / CLIGHT;
            rs[0] =  cos(OMEGA_E * tau) * ss[i].rs[0] + sin(OMEGA_E * tau) * ss[i].rs[1];
            rs[1] = -sin(OMEGA_E * tau) * ss[i].rs[0] + cos(OMEGA_E * tau) * ss[i].rs[1];
            rs[2] = ss[i].rs[2];
            for (k = 0; k < 3; k++) d[k] = rs[k] - x[k];
            r = sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
            v = obs[i].pr - (r + x[3] - CLIGHT * ss[i].dts);
            if (have_pos) {
                sat_azel(x, rs, &az, &el);
                if (el < PVT_EL_MASK_DEG * M_PI / 180.0) continue;
                v -= tropo_delay(llh, el) + iono_delay(iono, obs[i].tx_time, llh, az, el);
            }
            h[0] = -d[0] / r; h[1] = -d[1] / r; h[2] = -d[2] / r; h[3] = 1.0;
            for (j = 0; j < 4; j++) {
                Htv[j] += h[j] * v;
                for (k = 0; k < 4; k++) HtH[j][k] += h[j] * h[k];
            }
            vsum += v * v;
            if (fabs(v) > vmax) { vmax = fabs(v); *worst = i; }
            m++;
        }
        *nused = m;
        if (m < PVT_MIN_SAT) return 0;
        if (!solve4(HtH, Htv, dx, Q)) return 0;
        for (j = 0; j < 4; j++) x[j] += dx[j];
        *rms = sqrt(vsum / m);
        if (sqrt(dx[0] * dx[0] + dx[1] * dx[1] + dx[2] * dx[2]) < 1e-3 && it > 0) return 1;
    }
    return 1;
}

int pvt_solve(const gnss_obs_t *obs, int n, const gps_iono_t *iono, pvt_sol_t *sol)
{
    satstate_t ss[MAX_OBS];
    int use[MAX_OBS];
    double x[4], Q[4][4], rms = 0.0, llh[3];
    int i, nused = 0, worst = -1, tries;

    if (n > MAX_OBS) n = MAX_OBS;
    if (n < PVT_MIN_SAT) { sol->valid = 0; return 0; }

    for (i = 0; i < n; i++) {
        const double t = obs[i].tx_time - eph_sat_clock(obs[i].eph, obs[i].tx_time);
        eph_sat_pos(obs[i].eph, t, ss[i].rs, &ss[i].dts);
        use[i] = obs[i].eph && obs[i].eph->svh == 0;
    }

    for (tries = 0; tries < 3; tries++) {
        if (sol->valid) { memcpy(x, sol->pos, sizeof(sol->pos)); x[3] = sol->clk_bias; }
        else { x[0] = x[1] = x[2] = x[3] = 0.0; }
        if (!lsq(obs, ss, use, n, iono, x, Q, &rms, &nused, &worst)) {
            if (sol->valid && tries == 0) { sol->valid = 0; continue; }   /* repart de zéro */
            sol->valid = 0;
            return 0;
        }
        if (rms < RMS_MAX || nused <= PVT_MIN_SAT) break;
        use[worst] = 0;                                   /* exclusion d'une mesure aberrante */
    }
    if (rms >= RMS_MAX * 4.0) { sol->valid = 0; return 0; }

    memcpy(sol->pos, x, sizeof(sol->pos));
    sol->clk_bias = x[3];
    ecef2llh(x, llh);
    memcpy(sol->llh, llh, sizeof(llh));
    sol->nsat = nused;
    sol->rms = rms;
    /* t_rx = t_tx + pr/c, puis on retire le biais d'horloge */
    sol->tow = obs[0].tx_time + obs[0].pr / CLIGHT - x[3] / CLIGHT;
    if (sol->tow < 0.0) sol->tow += 604800.0;
    if (sol->tow >= 604800.0) sol->tow -= 604800.0;
    sol->week = obs[0].eph->week;
    sol->gdop = sqrt(Q[0][0] + Q[1][1] + Q[2][2] + Q[3][3]);
    sol->pdop = sqrt(Q[0][0] + Q[1][1] + Q[2][2]);
    {   /* HDOP / VDOP dans le repère local */
        const double sp = sin(llh[0]), cp = cos(llh[0]), sl = sin(llh[1]), cl = cos(llh[1]);
        const double E[3][3] = {{-sl, cl, 0.0}, {-sp * cl, -sp * sl, cp}, {cp * cl, cp * sl, sp}};
        double Ql[3][3];
        int a, b, c, d;
        for (a = 0; a < 3; a++) for (b = 0; b < 3; b++) {
            Ql[a][b] = 0.0;
            for (c = 0; c < 3; c++) for (d = 0; d < 3; d++) Ql[a][b] += E[a][c] * Q[c][d] * E[b][d];
        }
        sol->hdop = sqrt(Ql[0][0] + Ql[1][1]);
        sol->vdop = sqrt(Ql[2][2] > 0.0 ? Ql[2][2] : 0.0);
    }
    sol->valid = 1;
    return 1;
}
