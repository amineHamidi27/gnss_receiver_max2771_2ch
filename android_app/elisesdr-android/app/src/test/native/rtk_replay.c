// Offline replay of rover + base RINEX through rtkpos() with the options of rtk_engine.c
// (nativeRtkConfig / nativeRtkStart), including the rover L2 antenna offset (pcvr[0].off[1]).
// Usage: rtk_replay rover.obs base.obs rover.nav base.nav mode(0 kin,1 static) nf e n u(m) ref_xyz.txt [rover_rnxopt]
// ref_xyz.txt: "x y z" ECEF of the L1 antenna. Prints only counts and offsets in metres.
// Build with -DELISESDR_RTK_EXT to enable the opt-in extensions, set by environment (all default 0 = RTKLIB 2.4.3):
//   X_CHI2 X_NCONS X_JUMP0 X_VMAX X_TSTART X_MINNB (M1)  X_PAR X_PARMIN X_PARRATIO (M2)  X_IGG0 X_IGG1 X_ERR X_ERATIO (M3)
//   X_N1 (= mindropsats, 0 off) X_N1RATIO (1.5) X_N1HOLD (epochs, 30) X_N1THR (reduced-set ratio threshold, 0=thresar)           N1: demo5-style round-robin satellite exclusion for AR
//   X_WLMODE=1 X_WLN X_WLTHR X_WLSIG X_WLSIGC (W1 wide-lane-first AR, 0 off; defaults 30 epochs, 0.15 cyc, 0.12 cyc, 0.02 cyc)
//   X_N2KP1 X_N2KP2 X_N2KC1 X_N2KC2 (m^2 at X_N2SNR0 dB-Hz, 0 off) X_N2SNR0 (45)  N2: C/N0 variance term (rover obs SNR needed in the RINEX)
// X_TDCP=1 enables the TDCP cycle-slip detector (slip_tdcp.c, same code as the app; X_TDCP_THR in m, default 0.05;
// X_TDCP_SYS = SYS_ mask, default GPS; X_TDCP_MODE 0 greedy, 1 consensus = default), default off. RTK_TSKIP=n starts the filter at epoch n; RTK_VERBOSE=1 lists wrong fixes; RTK_SUMMARY=1 prints one line per half.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "rtklib.h"
#include "slip_tdcp.h"
#ifdef ELISESDR_RTK_EXT
#include "rtkext.h"
static double envd(const char *n, double d) { const char *v = getenv(n); return v ? atof(v) : d; }
#endif

static obs_t robs, bobs; static nav_t nav; static sta_t rsta, bsta;

int main(int argc, char **argv)
{
    if (argc < 12) { fprintf(stderr, "usage: see header\n"); return 1; }
    int mode = atoi(argv[5]), nf = atoi(argv[6]);
    double off[3] = {atof(argv[7]), atof(argv[8]), atof(argv[9])}, ref[3];
    FILE *fp = fopen(argv[10], "r");
    if (!fp || fscanf(fp, "%lf %lf %lf", ref, ref + 1, ref + 2) != 3) { fprintf(stderr, "ref\n"); return 1; }
    fclose(fp);
    const char *ropt = argc > 11 ? argv[11] : "";   // was argv[12]: the documented option string (argv[11]) was ignored
    if (readrnx(argv[1], 1, ropt, &robs, &nav, &rsta) <= 0 || readrnx(argv[2], 2, "", &bobs, &nav, &bsta) <= 0 ||
        readrnx(argv[3], 1, "", NULL, &nav, NULL) < 0 || readrnx(argv[4], 2, "", NULL, &nav, NULL) < 0) {
        fprintf(stderr, "rinex\n"); return 1; }
    uniqnav(&nav); sortobs(&robs); sortobs(&bobs);
    if (getenv("X_NOL2SYS")) {   // drop the second-frequency slot of the rover for these systems (SYS_ mask: GPS 1, GAL 8, BDS 32): E5b/B2 use test
        int m = atoi(getenv("X_NOL2SYS"));
        for (int i = 0; i < robs.n; i++) if (satsys(robs.data[i].sat, NULL) & m) {
            robs.data[i].P[1] = robs.data[i].L[1] = 0.0; robs.data[i].D[1] = 0.0f; robs.data[i].code[1] = 0; robs.data[i].LLI[1] = 0; robs.data[i].SNR[1] = 0; }
    }

    prcopt_t popt = prcopt_default;                 // same settings as nativeRtkConfig
    popt.mode = mode == 1 ? PMODE_STATIC : PMODE_KINEMA;
    popt.nf = nf; popt.navsys = (int)envd("X_NAVSYS", SYS_GPS | SYS_GAL); popt.elmin = 15.0 * D2R;   // X_NAVSYS=41 adds BeiDou
    popt.elmaskar = popt.elmaskhold = 15.0 * D2R; popt.minlock = 30;
    popt.modear = 1; popt.glomodear = 0; popt.thresar[0] = 3.0;
    popt.ionoopt = IONOOPT_BRDC; popt.tropopt = TROPOPT_SAAS; popt.refpos = POSOPT_POS;
    popt.maxtdiff = 30.0; popt.err[1] = popt.err[2] = 0.015; popt.posopt[4] = 1; popt.outsingle = 1;
    memset(&popt.pcvr[0], 0, sizeof(popt.pcvr[0]));  // as nativeRtkStart
    for (int i = 0; i < 3; i++) popt.pcvr[0].off[1][i] = off[i];
    for (int i = 0; i < 3; i++) popt.rb[i] = bsta.pos[i];

#ifdef ELISESDR_RTK_EXT
    g_rtkext.chi2pos = envd("X_CHI2", 0); g_rtkext.nconsist = (int)envd("X_NCONS", 0);
    g_rtkext.jump0 = envd("X_JUMP0", 0.10); g_rtkext.vmax = envd("X_VMAX", 2.0);
    g_rtkext.tstart = envd("X_TSTART", 0); g_rtkext.minnb = (int)envd("X_MINNB", 0);
    g_rtkext.par = (int)envd("X_PAR", 0); g_rtkext.parmin = (int)envd("X_PARMIN", 4); g_rtkext.parratio = envd("X_PARRATIO", 0);
    g_rtkext.igg0 = envd("X_IGG0", 1.5); g_rtkext.igg1 = envd("X_IGG1", 0);
    g_rtkext.n1_mindrop = (int)envd("X_N1", 0); g_rtkext.n1_ratio = envd("X_N1RATIO", 1.5); g_rtkext.n1_hold = (int)envd("X_N1HOLD", 30); g_rtkext.n1_thr = envd("X_N1THR", 0);
    g_rtkext.n2_k[0] = envd("X_N2KP1", 0); g_rtkext.n2_k[1] = envd("X_N2KP2", 0);
    g_rtkext.n2_k[2] = envd("X_N2KC1", 0); g_rtkext.n2_k[3] = envd("X_N2KC2", 0); g_rtkext.n2_snr0 = envd("X_N2SNR0", 45.0);
    g_rtkext.wl_mode = (int)envd("X_WLMODE", 0); g_rtkext.wl_nmin = (int)envd("X_WLN", 0);   // W1 wide-lane first (rtkext.h)
    g_rtkext.wl_thr = envd("X_WLTHR", 0); g_rtkext.wl_sigmax = envd("X_WLSIG", 0); g_rtkext.wl_sigc = envd("X_WLSIGC", 0);
    if (getenv("X_ERR")) popt.err[1] = popt.err[2] = envd("X_ERR", 0.015);
    if (getenv("X_ERATIO")) popt.eratio[0] = envd("X_ERATIO", 100.0);
    if (getenv("X_ERATIO2")) popt.eratio[1] = envd("X_ERATIO2", 100.0);   // L2 code error ratio (eratio[1])
#endif
    if (getenv("X_RATIO")) popt.thresar[0] = atof(getenv("X_RATIO"));
    FILE *flog = getenv("RTK_FIXLOG") ? fopen(getenv("RTK_FIXLOG"), "w") : NULL;   // t(s) err(m) ratio ns per fix
    if (getenv("X_TDCP") && atoi(getenv("X_TDCP")))
        slip_tdcp_config(1, getenv("X_TDCP_THR") ? atof(getenv("X_TDCP_THR")) : 0.0,
                         getenv("X_TDCP_SYS") ? atoi(getenv("X_TDCP_SYS")) : 0,
                         getenv("X_TDCP_MODE") ? atoi(getenv("X_TDCP_MODE")) : 1);
    int tskip = getenv("RTK_TSKIP") ? atoi(getenv("RTK_TSKIP")) : 0;
    rtk_t rtk; rtkinit(&rtk, &popt);
    int nsol = 0, nfix = 0, nbad = 0, nbad10 = 0, nep = 0, ib = 0, iep = 0; double maxoff = 0.0, ttff = -1.0;
    int hnep[2] = {0}, hfix[2] = {0}, hbad[2] = {0}; gtime_t t0 = {0}; char badt[16384] = ""; int nbt = 0;
    for (int i = 0; i < robs.n; ) {
        int j = i; while (j < robs.n && timediff(robs.data[j].time, robs.data[i].time) == 0.0) j++;
        while (ib < bobs.n && timediff(bobs.data[ib].time, robs.data[i].time) < -0.05) ib++;
        int jb = ib; while (jb < bobs.n && timediff(bobs.data[jb].time, bobs.data[ib].time) == 0.0) jb++;
        if (ib < bobs.n && fabs(timediff(bobs.data[ib].time, robs.data[i].time)) < 0.05 && j - i + jb - ib <= 2 * MAXOBS) {
            static obsd_t buf[2 * MAXOBS]; int nu = j - i, nb = jb - ib;
            memcpy(buf, robs.data + i, nu * sizeof(obsd_t));
            memcpy(buf + nu, bobs.data + ib, nb * sizeof(obsd_t));
            rtk.neb = 0;
            if (iep++ < tskip) { i = j; continue; }
            if (!t0.time) t0 = robs.data[i].time;
            double tel = timediff(robs.data[i].time, t0); int h = tel >= 660.0 ? 1 : 0;
            nep++; hnep[h]++;
            if (slip_tdcp_enabled()) {   // rover obs as given to rtkpos, position from the previous epoch
                uint8_t l0[MAXOBS][2];
                for (int k = 0; k < nu; k++) { l0[k][0] = buf[k].LLI[0]; l0[k][1] = buf[k].LLI[1]; }
                slip_tdcp_check(buf, nu, &nav, rtk.sol.rr);
                if (getenv("TDCP_LIST"))     // detections: time, satellite, frequency
                    for (int k = 0; k < nu; k++) for (int f = 0; f < 2; f++) {
                        char id[8];
                        if ((buf[k].LLI[f] & 1) && !(l0[k][f] & 1)) { satno2id(buf[k].sat, id); printf("TDCP %s %s L%d\n", time_str(buf[k].time, 0) + 11, id, f + 1); }
                    }
            }
            if (rtkpos(&rtk, buf, nu + nb, &nav) && (rtk.sol.stat == SOLQ_FIX || rtk.sol.stat == SOLQ_FLOAT)) {
                nsol++;
                if (rtk.sol.stat == SOLQ_FIX) {
                    double d[3] = {rtk.sol.rr[0] - ref[0], rtk.sol.rr[1] - ref[1], rtk.sol.rr[2] - ref[2]};
                    double n3 = norm(d, 3);
                    nfix++; hfix[h]++; if (n3 > 0.05) { nbad++; hbad[h]++; } if (n3 > 0.10) nbad10++; if (n3 > maxoff) maxoff = n3;
                    if (flog) fprintf(flog, "%.0f %.3f %.1f %d\n", tel, n3, rtk.sol.ratio, rtk.sol.ns);
                    if (n3 <= 0.05 && ttff < 0.0) ttff = tel;
                    if (n3 > 0.05 && nbt < 16000) nbt += sprintf(badt + nbt, "%s ", time_str(rtk.sol.time, 0) + 11);   // wrong-fix times
                    if (n3 > 0.05 && getenv("RTK_VERBOSE"))     // list the wrong fixes
                        printf("  wrong fix %s ns=%d ratio=%.1f offset %.3f m\n", time_str(rtk.sol.time, 0),
                               rtk.sol.ns, rtk.sol.ratio, n3);
                }
            }
        }
        i = j;
    }
    if (slip_tdcp_enabled()) {
        slip_tdcp_stat_t st; slip_tdcp_get_stat(&st);
        fprintf(stderr, "tdcp: %ld epochs tested, slips L1 %ld L2 %ld (GPS %ld GAL %ld)\n",
                st.n_epoch, st.n_slip[0], st.n_slip[1], st.n_sys[0], st.n_sys[1]);
    }
#ifdef ELISESDR_RTK_EXT
    if (g_rtkext.wl_mode) fprintf(stderr, "wl: pairs offered %ld, fixed %ld, epochs constrained %ld\n", g_wl_stat[0], g_wl_stat[1], g_wl_stat[2]);
#endif
    if (getenv("RTK_SUMMARY"))
        printf("%s nf=%d | fix %d (%.1f%%) | bad5 %d | bad10 %d | max %.3f | ttff %.0f s | H1 %d/%d bad %d | H2 %d/%d bad %d | bad: %s\n",
               mode ? "static" : "kin", nf, nfix, nep ? 100.0 * nfix / nep : 0.0, nbad, nbad10, maxoff, ttff,
               hfix[0], hnep[0], hbad[0], hfix[1], hnep[1], hbad[1], badt);
    else
    printf("%s nf=%d L2 offset E%+.3f N%+.3f U%+.3f: epochs %d, solutions %d, FIX %d (%.1f%%), FIX >5cm from ref %d, max FIX offset %.3f m\n",
           mode ? "static" : "kinematic", nf, off[0], off[1], off[2], nep, nsol, nfix, nep ? 100.0 * nfix / nep : 0.0, nbad, maxoff);
    return 0;
}
