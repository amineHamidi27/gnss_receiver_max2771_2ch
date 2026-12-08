// Offline replay of a RINEX capture through the EliseSDR single-point chain
// (update_sol() of sdr_pvt.c: dedupe, Hatch smoothing, pntpos IFLC/Klobuchar) and the EKF.
// Usage: replay obs nav ref.pos [inject_sat inject_start_s inject_slope_mps [eval_skip_s]]
// Prints only metres (offsets to the reference taken from the last line of ref.pos).
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "rtklib.h"
#include "hatch_smooth.h"
#include "ekf_pvt.h"

#define MAXEP 4000
static obs_t obs; static nav_t nav; static sta_t sta;

typedef struct { int smooth, slip, ekf; const char *name; } variant_t;

static int sat_from_id(const char *id) { return satid2no(id); }

int main(int argc, char **argv)
{
    if (argc < 4) { fprintf(stderr, "usage\n"); return 1; }
    double ref[3] = {0}; char line[1024], last[1024] = "";
    FILE *fp = fopen(argv[3], "r");
    while (fp && fgets(line, sizeof(line), fp)) if (line[0] != '%' && strlen(line) > 20) strcpy(last, line);
    if (fp) fclose(fp);
    int wk; double tow;
    if (sscanf(last, "%d %lf %lf %lf %lf", &wk, &tow, ref, ref + 1, ref + 2) != 5) { fprintf(stderr, "ref\n"); return 1; }
    double rpos[3]; ecef2pos(ref, rpos);
    int inj_sat = argc > 4 ? sat_from_id(argv[4]) : 0;
    double inj_t0 = argc > 5 ? atof(argv[5]) : 0.0, inj_slope = argc > 6 ? atof(argv[6]) : 0.0;
    if (getenv("EKF_NODOP")) ekf_use_doppler = 0;
    if (getenv("EKF_SD")) ekf_sig_dop = atof(getenv("EKF_SD"));
    if (getenv("EKF_SR")) ekf_sig_rate = atof(getenv("EKF_SR"));
    if (getenv("EKF_SC")) ekf_sig_code = atof(getenv("EKF_SC"));
    if (getenv("EKF_CN0")) ekf_cn0_weight = atoi(getenv("EKF_CN0"));
    if (getenv("EKF_CN0K")) ekf_cn0_k = atof(getenv("EKF_CN0K"));
    double skip = argc > 7 ? atof(argv[7]) : 20.0;

    if (readrnx(argv[1], 1, "", &obs, &nav, &sta) <= 0 || readrnx(argv[2], 1, "", &obs, &nav, &sta) < 0) { fprintf(stderr, "rinex\n"); return 1; }
    uniqnav(&nav); sortobs(&obs);
    // ionosphere parameters: none in these files (header without IONOSPHERIC CORR) -> RTKLIB uses defaults
    int nep = 0; int ie[MAXEP + 1];
    for (int i = 0; i < obs.n; i++) if (i == 0 || timediff(obs.data[i].time, obs.data[i - 1].time) != 0.0) { if (nep < MAXEP) ie[nep++] = i; }
    ie[nep] = obs.n;
    gtime_t t0 = obs.data[0].time;

    variant_t V[] = {
        {0, 0, 0, "A pntpos raw"},
        {1, 0, 0, "B +Hatch (old)"},
        {1, 1, 0, "C +Hatch slip check"},
        {1, 1, 1, "D +Hatch slip +EKF"},
        {0, 0, 1, "E raw pntpos +EKF"},
    };
    printf("%s: %d epochs, inject %s %.0fs %.2f m/s, eval from %.0f s\n", argv[1] + (strrchr(argv[1], '/') ? strrchr(argv[1], '/') - argv[1] + 1 : 0), nep,
           inj_sat ? argv[4] : "none", inj_t0, inj_slope, skip);
    printf("%-22s %4s %7s %7s %7s %7s %7s %7s %7s %6s %5s %5s\n", "variant", "n", "mE", "mN", "mU", "std3D", "rms3D", "rms2D", "step", "max3D", "slip", "ekf%");
    for (unsigned v = 0; v < sizeof(V) / sizeof(V[0]); v++) {
        prcopt_t opt = prcopt_default;
        opt.navsys |= SYS_GLO | SYS_GAL | SYS_QZS | SYS_CMP | SYS_IRN;
        opt.err[1] = opt.err[2] = 0.015; opt.ionoopt = IONOOPT_BRDC; opt.tropopt = TROPOPT_SAAS;
        opt.elmin = 15.0 * D2R; opt.posopt[4] = 1;
        hatch_smooth_reset(); hatch_slip_check = V[v].slip;
        int last_slip = 0;
        ekf_pvt_t ekf; memset(&ekf, 0, sizeof(ekf)); ekf_pvt_reset(&ekf);
        static ssat_t ssat[MAXSAT]; memset(ssat, 0, sizeof(ssat));
        double sum[3] = {0}, sq[3] = {0}, rms3 = 0, rms2 = 0, stp = 0, maxd = 0, prev[3] = {0}; int n = 0, nstep = 0, have_prev = 0, nekf = 0, nsol = 0;
        for (int e = 0; e < nep; e++) {
            double tsec = timediff(obs.data[ie[e]].time, t0);
            obsd_t o[MAXSAT]; int nobs = 0, mask[MAXSAT + 1] = {0};
            for (int i = ie[e]; i < ie[e + 1] && nobs < MAXSAT; i++) {
                obsd_t d = obs.data[i];
                if (d.P[0] == 0.0 || mask[d.sat]) continue;
                if (inj_sat && d.sat == inj_sat && tsec >= inj_t0 && d.L[0] != 0.0) {   // carrier drift the receiver does not flag
                    d.L[0] -= inj_slope * (tsec - inj_t0) / (CLIGHT / sat2freq(d.sat, d.code[0], &nav));
                }
                mask[d.sat] = 1; o[nobs++] = d;
            }
            if (V[v].smooth) hatch_smooth_obs(o, nobs, &nav, 100.0, 1.0);
            int nd = 0; for (int i = 0; i < nobs; i++) if (o[i].P[0] > 0.0 && o[i].P[1] > 0.0) nd++;
            sol_t sol = {{0}}; char msg[128] = ""; int ok = 0;
            if (nd >= 4 && nd == nobs) { opt.ionoopt = IONOOPT_IFLC; ok = pntpos(o, nobs, &nav, &opt, &sol, NULL, ssat, msg); }
            if (!ok) { opt.ionoopt = IONOOPT_BRDC; ok = pntpos(o, nobs, &nav, &opt, &sol, NULL, ssat, msg); }
            if (!ok) continue;
            nsol++;
            if (getenv("VELDBG") && v == 0 && nsol % 10 == 0) { double ve[3]; ecef2enu(rpos, sol.rr + 3, ve); printf("vel_enu %.3f %.3f %.3f ns=%d\n", ve[0], ve[1], ve[2], sol.ns); }
            double rr[3] = {sol.rr[0], sol.rr[1], sol.rr[2]};
            if (V[v].ekf) {
                if (hatch_slip_count() != last_slip) { ekf_pvt_reset(&ekf); last_slip = hatch_slip_count(); }   // state contaminated by the undetected slip
                double re[3]; if (ekf_pvt_step(&ekf, o, nobs, &nav, &sol, ssat, V[v].smooth ? hatch_slip_flags() : NULL, re)) { memcpy(rr, re, sizeof(rr)); nekf++; } }
            if (tsec < skip) continue;
            double d[3] = {rr[0] - ref[0], rr[1] - ref[1], rr[2] - ref[2]}, enu[3];
            ecef2enu(rpos, d, enu);
            for (int k = 0; k < 3; k++) { sum[k] += enu[k]; sq[k] += enu[k] * enu[k]; }
            double h = sqrt(enu[0] * enu[0] + enu[1] * enu[1]), r3 = sqrt(h * h + enu[2] * enu[2]);
            rms3 += r3 * r3; rms2 += h * h; if (r3 > maxd) maxd = r3; n++;
            if (have_prev) { double s2 = 0; for (int k = 0; k < 3; k++) s2 += SQR(enu[k] - prev[k]); stp += s2; nstep++; }
            memcpy(prev, enu, sizeof(prev)); have_prev = 1;
        }
        double var = 0; for (int k = 0; k < 3; k++) var += sq[k] / n - SQR(sum[k] / n);
        printf("%-22s %4d %7.2f %7.2f %7.2f %7.2f %7.2f %7.2f %7.2f %6.1f %5d %5.0f\n", V[v].name, n, sum[0] / n, sum[1] / n, sum[2] / n,
               sqrt(var), sqrt(rms3 / n), sqrt(rms2 / n), sqrt(stp / nstep), maxd, hatch_slip_count(), nsol ? 100.0 * nekf / nsol : 0.0);
    }
    return 0;
}
