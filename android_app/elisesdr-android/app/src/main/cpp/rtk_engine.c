// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses RTKLIB and the Pocket SDR core by Tomoji Takasu (BSD-2-Clause)
//
// RTK engine: rover observations from the Pocket SDR PVT (hook called once per
// epoch from sdr_pvt_udsol), base observations decoded from the NTRIP RTCM3
// stream pushed by the app, relative positioning with RTKLIB rtkpos().

#include <jni.h>
#include <math.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pocket_sdr.h"
#include "slip_tdcp.h"
#include "rtkext.h"

#define JNI_FN(name) Java_com_hamidi_pocketsdr_core_NativeSdr_##name
#define NST 26                      // size of the status array returned to Kotlin
#define STARTUP_LOCK 30             // epochs before a phase bias new to the filter enters AR

static pthread_mutex_t mtx = PTHREAD_MUTEX_INITIALIZER;
static int enabled = 0;
static rtk_t rtk;
static int rtk_ready = 0;
static prcopt_t popt;
static solopt_t sopt;
static FILE *fp_pos = NULL;

static rtcm_t rtcm;                 // base RTCM3 decoder
static int rtcm_ready = 0;
static obsd_t base_obs[MAXOBS];
static int base_n = 0;
static gtime_t base_time;
static int base_pos_rtcm = 1;       // 1: base position from RTCM 1005/1006, 0: manual
static double base_rr[3];           // base position (ECEF) in use, 0 if unknown
static long base_epochs = 0, base_bytes = 0;

// Experimental per-satellite correction of the rover GPS L2 carrier phase (cycles).
// On 2026-10-19 (base ENSMM, L2S rover vs L2X base) each GPS satellite showed a constant
// non-integer L2 double-difference offset that repeated after re-acquisition; it breaks the
// L1+L2 ambiguity resolution. When a table is set, satellites in the table get L2 - corr,
// the others lose their L2 data (L1 only). Empty table: L2 used as is (previous behaviour).
static double l2corr[MAXSAT];
static uint8_t l2corr_set[MAXSAT];
static int l2corr_n = 0;

// L2 antenna phase-centre offset of the rover (E, N, U in metres, L2 antenna minus L1 antenna).
// With two separate antennas (CH1 = L1, CH2 = L2, ~10 cm apart) the L2 range differs from the L1
// range by -e.off per satellite direction, which shows up as per-satellite L2 double-difference
// offsets. RTKLIB removes it in antmodel() through pcvr[0].off[1] (pcv_t.off is E/N/U for a
// receiver antenna, see readantex()); it applies to L2 code and phase. Alternative to l2corr:
// the app passes an empty table when this offset is set.
static double l2ant[3] = {0.0, 0.0, 0.0};

static double fix_guard_s = 0.0;    // start-up guard (s): no FIX before t_first + fix_guard_s
static gtime_t t_first;             // time of the first RTK solution since nativeRtkStart

static eph_t *eph_buf = NULL;       // rover + base ephemerides for rtkpos()
static int eph_max = 0;
static sol_t rover_sol;             // last single-point solution (GGA for VRS)
static long n_sol = 0, n_fix = 0;
static char last_msg[160] = "";     // last diagnostic (shown in the RTK tab)

static void set_msg(const char *m)
{
    snprintf(last_msg, sizeof(last_msg), "%s", m);
}

// last line of the rtkpos() error buffer
static void take_rtk_msg(void)
{
    if (rtk.neb <= 0) return;
    rtk.errbuf[rtk.neb < MAXERRMSG ? rtk.neb : MAXERRMSG - 1] = '\0';
    char *e = rtk.errbuf + strlen(rtk.errbuf);
    while (e > rtk.errbuf && (e[-1] == '\n' || e[-1] == '\r')) *--e = '\0';
    char *l = strrchr(rtk.errbuf, '\n');
    set_msg(l ? l + 1 : rtk.errbuf);
    rtk.neb = 0;
}

// ---------------------------------------------------------------------------
static void close_pos(void)
{
    if (fp_pos) fclose(fp_pos);
    fp_pos = NULL;
}

// JNI: configure the engine (call before nativeRtkStart)
//   mode 0:kinematic 1:static ; armode 0:off 1:continuous 2:instantaneous 3:fix-and-hold
//   nf 1:L1 2:L1+L2/L5 ; navsys RTKLIB SYS_* mask ; baseLlh deg,deg,m (manual base)
JNIEXPORT void JNICALL JNI_FN(nativeRtkConfig)(JNIEnv *env, jclass cls,
    jint mode, jint armode, jint nf, jdouble ratio, jint navsys, jdouble elmask,
    jboolean baseFromRtcm, jdouble blat, jdouble blon, jdouble bhgt, jstring posPath)
{
    const char *path = (*env)->GetStringUTFChars(env, posPath, NULL);
    pthread_mutex_lock(&mtx);

    popt = prcopt_default;
    popt.mode    = mode == 1 ? PMODE_STATIC : PMODE_KINEMA;
    popt.nf      = nf < 1 ? 1 : (nf > 2 ? 2 : nf);
    popt.navsys  = navsys;
    popt.elmin   = elmask * D2R;
    // ambiguity resolution only with satellites above 15 deg (low ones are noisy and reflected
    // from one window; they still help the float solution above elmask). RTKLIB default: 0.
    popt.elmaskar  = (elmask > 15.0 ? elmask : 15.0) * D2R;
    popt.elmaskhold = popt.elmaskar;
    // a satellite joins ambiguity resolution after 5 s of continuous lock (30 s until 2026-12-05:
    // a rising satellite broke a 236 s fix on 2026-10-14, but that was with the CH1 LO phase hits,
    // fixed since by RDIV=20). Code/phase error ratio 300 (RTKLIB default 100): the double-difference
    // code is 3-8 m (multipath) and pulled the float solution. Host replay of rtk_engine.c on
    // 2026-12-05 (3 data sets, static, L1+L2, minAmb 6): stable fix 375 s instead of 460 s, 104 fixes
    // instead of 0 on the 10-min capture, no false fix, same precision (~1 cm). With minAmb 0 and
    // L1 only, a fix 2 s after the start can be wrong (18 m): keep minAmb >= 6 and a fix guard of 60 s.
    // See experiments/261205_rtk_sauts_phase.
    popt.minlock = 5;
    popt.eratio[0] = popt.eratio[1] = 300.0;
    popt.modear  = armode;
    popt.glomodear = 0;
    popt.thresar[0] = ratio;
    popt.ionoopt = IONOOPT_BRDC;
    popt.tropopt = TROPOPT_SAAS;
    popt.refpos  = POSOPT_POS;
    popt.maxtdiff = 30.0;
    // same measurement errors as Pocket SDR (sdr_pvt.c STD_ERR): code 1.5 m, carrier 15 mm.
    // RTKLIB defaults (0.3 m) make the chi-square test reject every rover single point.
    popt.err[1] = popt.err[2] = 0.015;
    popt.posopt[4] = 1;             // RAIM-FDE, as in Pocket SDR
    popt.outsingle = 1;             // report SINGLE (not NONE) when no RTK solution
    sopt = solopt_default;
    sopt.posf = SOLF_LLH;
    sopt.timef = 1;
    sopt.outhead = 1;

    base_pos_rtcm = baseFromRtcm ? 1 : 0;
    memset(base_rr, 0, sizeof(base_rr));
    if (!base_pos_rtcm) {
        double pos[3] = {blat * D2R, blon * D2R, bhgt};
        pos2ecef(pos, base_rr);
    }
    close_pos();
    if (path && *path) {
        if ((fp_pos = fopen(path, "w"))) outsolhead(fp_pos, &sopt);
    }
    pthread_mutex_unlock(&mtx);
    (*env)->ReleaseStringUTFChars(env, posPath, path);
}

// JNI: per-satellite L2 phase correction table "G05=-0.35,G14=0.27,..." (cycles), "" = off
JNIEXPORT void JNICALL JNI_FN(nativeRtkL2Corr)(JNIEnv *env, jclass cls, jstring table)
{
    const char *s = (*env)->GetStringUTFChars(env, table, NULL);
    char buf[1024], *p, *save = NULL;
    snprintf(buf, sizeof(buf), "%s", s ? s : "");
    if (s) (*env)->ReleaseStringUTFChars(env, table, s);

    pthread_mutex_lock(&mtx);
    memset(l2corr, 0, sizeof(l2corr));
    memset(l2corr_set, 0, sizeof(l2corr_set));
    l2corr_n = 0;
    for (p = strtok_r(buf, ",; \t\n", &save); p; p = strtok_r(NULL, ",; \t\n", &save)) {
        char *eq = strchr(p, '=');
        if (!eq) continue;
        *eq = '\0';
        int sat = satid2no(p);
        if (sat <= 0 || sat > MAXSAT) continue;
        l2corr[sat - 1] = atof(eq + 1);
        l2corr_set[sat - 1] = 1;
        l2corr_n++;
    }
    pthread_mutex_unlock(&mtx);
}

// JNI: opt-in TDCP cycle-slip detector on the rover observations (slip_tdcp.c). The receiver does
// not flag all slips (L2 half cycles, receiver-wide L2 jumps): a detected slip sets LLI bit 0 so
// that rtkpos() resets the ambiguity. on = 0: off (default). thr: residual threshold in metres
// (<= 0: 0.05), mode 0: greedy robust fit, 1: consensus fit (see slip_tdcp.h).
JNIEXPORT void JNICALL JNI_FN(nativeRtkTdcp)(JNIEnv *env, jclass cls, jint on, jdouble thr, jint mode)
{
    pthread_mutex_lock(&mtx);
    slip_tdcp_config(on, thr, 0, mode);
    pthread_mutex_unlock(&mtx);
}

// JNI: start-up guard, no FIX output during the first `sec` seconds after nativeRtkStart (the
// float solution has not converged yet: on 2026-10-22 a 10.5 m false fix with ratio 3.2-3.5
// came ~30 s after the start). 0 = off.
JNIEXPORT void JNICALL JNI_FN(nativeRtkFixGuard)(JNIEnv *env, jclass cls, jdouble sec)
{
    pthread_mutex_lock(&mtx);
    fix_guard_s = sec > 0.0 ? sec : 0.0;
    pthread_mutex_unlock(&mtx);
}

// JNI: opt-in C/N0 weighting of the rover code (rtkext.h N2): var += k*10^(-(C/N0-snr0)/10) m^2.
// k fitted on the DD code residuals of 2026-10-22/25 (L1 4.8, L2 2.5 m^2 at 45 dB-Hz); phase has no
// C/N0 dependence, so phase terms stay 0. Replay of 2026-10-27 (17 min, new data): L1 false fixes
// -29 % (kinematic) / -40 % (static). on = 0: off (default). Call before nativeRtkStart.
JNIEXPORT void JNICALL JNI_FN(nativeRtkCn0Weight)(JNIEnv *env, jclass cls, jint on,
    jdouble kc1, jdouble kc2, jdouble snr0)
{
    pthread_mutex_lock(&mtx);
    g_rtkext.n2_k[0] = g_rtkext.n2_k[1] = 0.0;
    g_rtkext.n2_k[2] = on ? kc1 : 0.0;
    g_rtkext.n2_k[3] = on ? kc2 : 0.0;
    g_rtkext.n2_snr0 = snr0;
    pthread_mutex_unlock(&mtx);
}

// JNI: no FIX with fewer than n double-difference ambiguities (rtkext.h minnb, 0 = off). On
// 2026-10-27 the app held a 0.45 m false fix with 6 satellites and ratio 3.6-9.8; n = 8 removes it
// and costs 2-4 % of fixes on 2026-10-22/25 (no added false fix). Call before nativeRtkStart.
JNIEXPORT void JNICALL JNI_FN(nativeRtkMinAmb)(JNIEnv *env, jclass cls, jint n)
{
    pthread_mutex_lock(&mtx);
    g_rtkext.minnb = n > 0 ? n : 0;
    pthread_mutex_unlock(&mtx);
}

// JNI: rover L2 antenna offset E,N,U in metres relative to the L1 antenna (call before
// nativeRtkStart; 0,0,0 = single antenna)
JNIEXPORT void JNICALL JNI_FN(nativeRtkL2AntOffset)(JNIEnv *env, jclass cls,
    jdouble e, jdouble n, jdouble u)
{
    pthread_mutex_lock(&mtx);
    l2ant[0] = e; l2ant[1] = n; l2ant[2] = u;
    pthread_mutex_unlock(&mtx);
}

JNIEXPORT void JNICALL JNI_FN(nativeRtkStart)(JNIEnv *env, jclass cls)
{
    pthread_mutex_lock(&mtx);
    memset(&popt.pcvr[0], 0, sizeof(popt.pcvr[0]));     // L1 offset 0, base (pcvr[1]) untouched
    for (int i = 0; i < 3; i++) popt.pcvr[0].off[1][i] = l2ant[i];
    if (rtk_ready) rtkfree(&rtk);
    rtkinit(&rtk, &popt);
    rtk_ready = 1;
    if (rtcm_ready) free_rtcm(&rtcm);
    init_rtcm(&rtcm);
    rtcm_ready = 1;
    if (base_pos_rtcm) memset(base_rr, 0, sizeof(base_rr));
    base_n = 0;
    base_epochs = base_bytes = 0;
    n_sol = n_fix = 0;
    t_first.time = 0; t_first.sec = 0.0;
    last_msg[0] = '\0';
    enabled = 1;
    pthread_mutex_unlock(&mtx);
}

// JNI: RTKLIB trace file (level 0 = off), for debugging the relative solution
JNIEXPORT void JNICALL JNI_FN(nativeRtkTrace)(JNIEnv *env, jclass cls, jstring jpath, jint level)
{
    const char *path = (*env)->GetStringUTFChars(env, jpath, NULL);
    pthread_mutex_lock(&mtx);
    traceclose();
    if (level > 0 && path && *path) {
        traceopen(path);
        tracelevel(level);
    } else {
        tracelevel(0);
    }
    pthread_mutex_unlock(&mtx);
    (*env)->ReleaseStringUTFChars(env, jpath, path);
}

JNIEXPORT void JNICALL JNI_FN(nativeRtkStop)(JNIEnv *env, jclass cls)
{
    pthread_mutex_lock(&mtx);
    enabled = 0;
    tracelevel(0);
    traceclose();
    close_pos();
    pthread_mutex_unlock(&mtx);
}

// JNI: base RTCM3 bytes from the NTRIP client
JNIEXPORT void JNICALL JNI_FN(nativeRtkInput)(JNIEnv *env, jclass cls,
    jbyteArray data, jint len)
{
    jbyte *b = (*env)->GetByteArrayElements(env, data, NULL);
    pthread_mutex_lock(&mtx);
    if (rtcm_ready) {
        base_bytes += len;
        for (int i = 0; i < len; i++) {
            int ret = input_rtcm3(&rtcm, (uint8_t)b[i]);
            if (ret == 1 && rtcm.obs.n > 0) {          // complete observation epoch
                base_n = rtcm.obs.n < MAXOBS ? rtcm.obs.n : MAXOBS;
                memcpy(base_obs, rtcm.obs.data, sizeof(obsd_t) * base_n);
                for (int j = 0; j < base_n; j++) base_obs[j].rcv = 2;
                base_time = base_obs[0].time;
                base_epochs++;
            } else if (ret == 5 && base_pos_rtcm) {     // station position (1005/1006)
                if (norm(rtcm.sta.pos, 3) > 1e6) memcpy(base_rr, rtcm.sta.pos, sizeof(base_rr));
            }
        }
    }
    pthread_mutex_unlock(&mtx);
    (*env)->ReleaseByteArrayElements(env, data, b, JNI_ABORT);
}

static int rcm_neph(void) { return rtcm_ready ? rtcm.nav.n : 0; }

// sort observations by satellite number: rtkpos() pairs rover and base satellites with a
// merge (selsat), which only works when both lists are in ascending sat order. Pocket SDR
// lists them in channel order (order of the selected signals: E1B before L1CA gives
// GAL before GPS) and casters may send MSM messages in any order.
static int cmp_obs_sat(const void *a, const void *b)
{
    return ((const obsd_t *)a)->sat - ((const obsd_t *)b)->sat;
}

// L1 code of the base observation of satellite sat (0: satellite not seen by the base)
static uint8_t base_l1_code(int sat)
{
    for (int i = 0; i < base_n; i++) {
        if (base_obs[i].sat == sat) return base_obs[i].code[0];
    }
    return 0;
}

// L1 phase family of a code: pairs from different families have different carrier-phase
// references and leave non-integer double-difference ambiguities. Base ENSMM (C1C/L1C,
// C1X/L1X), 2026-10-19, 15 min, rnx2rtkp combined: GPS + E1C 0 % fix, GPS + E1B 33 % fix,
// at the position of the static GPS-only solution. 0: family not known (no judgement).
static int l1_family(int sys, uint8_t code)
{
    if (sys == SYS_GAL) {
        if (code == CODE_L1B || code == CODE_L1X) return 1;        // E1 data / data+pilot
        if (code == CODE_L1C) return 2;                            // E1 pilot
    }
    if (sys == SYS_GPS || sys == SYS_QZS) {
        if (code == CODE_L1C) return 1;                            // L1 C/A
        if (code == CODE_L1S || code == CODE_L1L || code == CODE_L1X) return 2;   // L1C D/P
    }
    return 0;
}

// Score of a rover L1 observation in slot k against the base L1 code (higher is better,
// 0: not usable): same code 3, same phase family 2, known different family 0, otherwise the
// previous behaviour (slot 0 only) so that untested code pairs (e.g. C/A vs P(Y)) still work.
static int code_match(int sys, uint8_t rov, uint8_t base, int k)
{
    if (rov == base) return 3;
    int fr = l1_family(sys, rov), fb = l1_family(sys, base);
    if (fr && fb) return fr == fb ? 2 : 0;
    return k == 0 ? 1 : 0;
}

// slot-1 (L2/E5b) code of the base observation of satellite sat (0: none)
static uint8_t base_l2_code(int sat)
{
    for (int i = 0; i < base_n; i++) {
        if (base_obs[i].sat == sat) return base_obs[i].P[1] != 0.0 || base_obs[i].L[1] != 0.0 ?
                                           base_obs[i].code[1] : 0;
    }
    return 0;
}

// Score of a rover slot-1 code against the base slot-1 code (higher is better, 0: not usable):
// same code 3, same phase family 2, known different family 0, otherwise 1. Families are judged
// only for Galileo E5b (I data / X data+pilot vs Q pilot, as E1B/E1X vs E1C on L1). GPS L2 is not
// judged here: L2C against a P(Y) base is handled by the per-satellite l2corr calibration below.
static int l2_code_match(int sys, uint8_t rov, uint8_t base)
{
    if (rov == base) return 3;
    if (sys == SYS_GAL) {
        int fr = (rov == CODE_L7I || rov == CODE_L7X) ? 1 : rov == CODE_L7Q ? 2 : 0;
        int fb = (base == CODE_L7I || base == CODE_L7X) ? 1 : base == CODE_L7Q ? 2 : 0;
        if (fr && fb) return fr == fb ? 2 : 0;
    }
    return 1;
}

// Called by sdr_pvt_udsol() (Pocket SDR) after each single-point solution,
// with the PVT mutex held. Runs rtkpos() if base data are available.
extern void elise_iono_epoch(const obs_t *obs, const nav_t *nav);   // pocketsdr_jni.c, display only

void sdr_pvt_epoch_hook(const obs_t *obs, const nav_t *nav, const sol_t *sol)
{
    static obsd_t buf[MAXOBS * 2];
    int nu = 0, ndrop = 0, mask[MAXSAT] = {0};

    elise_iono_epoch(obs, nav);     // L1/L2 ionosphere average for the Tracking screen
    pthread_mutex_lock(&mtx);
    rover_sol = *sol;
    if (!enabled || !rtk_ready || base_n <= 0 || norm(base_rr, 3) < 1e6) {
        if (enabled) set_msg(base_n <= 0 ? "no base observation yet" : "base position unknown");
        pthread_mutex_unlock(&mtx);
        return;
    }
    // rover: one L1 observation set per satellite. Several signals of the same band
    // (L1CA / L1CP, E1B / E1C) share slot 0 or go to the extended slots, in the order of the
    // selected signals: pick the one whose code matches the base, wherever it is.
    for (int i = 0; i < obs->n && nu < MAXOBS; i++) {
        int sat = obs->data[i].sat, sys = satsys(sat, NULL);
        if (sat <= 0 || sat > MAXSAT || mask[sat - 1]) continue;
        mask[sat - 1] = 1;
        uint8_t bc = base_l1_code(sat);
        int bi = -1, bk = -1, bs = 0;
        for (int j = i; j < obs->n; j++) {
            const obsd_t *e = obs->data + j;
            if (e->sat != sat) continue;
            for (int k = 0; k < NFREQ + NEXOBS; k++) {
                if (k > 0 && k < NFREQ) continue;                  // L1: slot 0 or extended slots
                if (e->P[k] == 0.0 || !e->code[k] || code2idx(sys, e->code[k]) != 0) continue;
                int s = bc ? code_match(sys, e->code[k], bc, k) : (k == 0);
                if (s > bs) { bs = s; bi = j; bk = k; }
            }
        }
        if (bi < 0) {                                               // no L1 phase compatible with the base
            if (bc) ndrop++;
            continue;
        }
        obsd_t o = obs->data[bi];
        if (bk != 0) {
            o.P[0] = o.P[bk]; o.L[0] = o.L[bk]; o.D[0] = o.D[bk];
            o.SNR[0] = o.SNR[bk]; o.LLI[0] = o.LLI[bk]; o.code[0] = o.code[bk];
        }
        for (int k = NFREQ; k < NFREQ + NEXOBS; k++) {
            o.P[k] = 0.0; o.L[k] = 0.0; o.D[k] = 0.0f; o.code[k] = 0;
        }
        // L2 slot: the entry of the satellite whose slot-1 code best matches the base (same test as
        // L1). Before 2026-11-14 the first entry was taken without any test. Only Galileo E5b
        // families are judged (l2_code_match); BeiDou/GLONASS/QZSS slot-1 codes are taken as before.
        // At equal score an entry with carrier phase wins over a code-only entry.
        o.P[1] = 0.0; o.L[1] = 0.0; o.D[1] = 0.0f; o.SNR[1] = 0; o.LLI[1] = 0; o.code[1] = 0;
        uint8_t bc2 = base_l2_code(sat);
        for (int j = 0, bs2 = 0; j < obs->n; j++) {
            const obsd_t *e = obs->data + j;
            if (e->sat != sat || e->P[1] == 0.0 || !e->code[1]) continue;
            int s = bc2 ? l2_code_match(sys, e->code[1], bc2) : 1;
            if (s == 0) continue;
            s = 2 * s + (e->L[1] != 0.0);                           // phase breaks ties
            if (s <= bs2) continue;
            bs2 = s;
            o.P[1] = e->P[1]; o.L[1] = e->L[1]; o.D[1] = e->D[1];
            o.SNR[1] = e->SNR[1]; o.LLI[1] = e->LLI[1]; o.code[1] = e->code[1];
        }
        if (l2corr_n > 0 && sys == SYS_GPS && (o.P[1] != 0.0 || o.L[1] != 0.0)) {
            if (l2corr_set[sat - 1]) {
                if (o.L[1] != 0.0) o.L[1] -= l2corr[sat - 1];            // calibrated: L2 - corr
            } else {
                o.P[1] = 0.0; o.L[1] = 0.0; o.D[1] = 0.0f; o.code[1] = 0; // not calibrated: L1 only
            }
        }
        buf[nu] = o;
        buf[nu++].rcv = 1;
    }
    if (nu < 4) {
        char m[96];
        snprintf(m, sizeof(m), "rover: %d satellites with pseudorange (4 needed), %d L1 code incompatible with base",
                 nu, ndrop);
        set_msg(m);
        pthread_mutex_unlock(&mtx);
        return;
    }
    memcpy(buf + nu, base_obs, sizeof(obsd_t) * base_n);
    qsort(buf, nu, sizeof(obsd_t), cmp_obs_sat);              // rover
    qsort(buf + nu, base_n, sizeof(obsd_t), cmp_obs_sat);     // base

    // ephemerides of both receivers
    int ne = nav->n + rcm_neph();
    if (ne > eph_max) {
        free(eph_buf);
        eph_buf = (eph_t *)calloc(ne, sizeof(eph_t));
        eph_max = eph_buf ? ne : 0;
    }
    if (!eph_buf) { pthread_mutex_unlock(&mtx); return; }
    nav_t nv = *nav;
    memcpy(eph_buf, nav->eph, sizeof(eph_t) * nav->n);
    if (rcm_neph() > 0) memcpy(eph_buf + nav->n, rtcm.nav.eph, sizeof(eph_t) * rcm_neph());
    nv.eph = eph_buf;
    nv.n = nv.nmax = ne;

    rtk.opt.rb[0] = base_rr[0];
    rtk.opt.rb[1] = base_rr[1];
    rtk.opt.rb[2] = base_rr[2];
    // diagnostic: rover satellites usable by RTKLIB (selected systems, broadcast ephemeris)
    int nsel = 0, neph = 0;
    for (int i = 0; i < nu; i++) {
        if (!(satsys(buf[i].sat, NULL) & rtk.opt.navsys)) continue;
        nsel++;
        for (int j = 0; j < ne; j++) {
            if (eph_buf[j].sat == buf[i].sat && fabs(timediff(eph_buf[j].toe, buf[i].time)) < 7200.0) { neph++; break; }
        }
    }
    rtk.neb = 0;
    if (slip_tdcp_enabled()) {      // approximate position: last RTK/single solution of rtkpos(), else PVT
        const double *rr = norm(rtk.sol.rr, 3) > 1e6 ? rtk.sol.rr : sol->rr;
        slip_tdcp_check(buf, nu, &nv, rr);
    }
    // Start-up lock: RTKLIB applies minlock only after a slip or an outage (udbias); a phase bias
    // that is not in the filter yet has lock = 0 and enters ambiguity resolution after 1 s. At
    // start-up the float solution is still metres off and a fix with ratio > 3 can be wrong
    // (2026-12-05 live: 4.9 m at 17 s with 7 satellites and minAmb 6). A bias new to the filter
    // (start-up, rising satellite) now waits STARTUP_LOCK epochs; after a slip minlock (5) still
    // applies. Host replay, 14 cold starts of 2026-12-05: worst fix 10.7 m -> 0.30 m (0.06 m with
    // L2 U = -2 cm), same time to fix on the other data sets (see experiments/261205_rtk_sauts_phase).
    {
        const int nr = (rtk.opt.dynamics == 0 ? 3 : 9) + (rtk.opt.ionoopt != IONOOPT_EST ? 0 : MAXSAT) +
                       (rtk.opt.tropopt < TROPOPT_EST ? 0 : (rtk.opt.tropopt < TROPOPT_ESTG ? 2 : 6)) +
                       (rtk.opt.glomodear != 2 ? 0 : NFREQGLO);   // = NR(opt) of rtkpos.c, IB(s,f) = nr+MAXSAT*f+s-1
        for (int i = 0; i < nu; i++) {
            int s = buf[i].sat;
            for (int f = 0; f < rtk.opt.nf; f++) {
                if (rtk.x[nr + MAXSAT * f + s - 1] == 0.0 && rtk.ssat[s - 1].lock[f] >= 0)
                    rtk.ssat[s - 1].lock[f] = -STARTUP_LOCK;
            }
        }
    }
    int ok = rtkpos(&rtk, buf, nu + base_n, &nv);
    if (rtk.neb > 0) {
        take_rtk_msg();
        char m[160];
        snprintf(m, sizeof(m), "%s | rover %d sats, %d in RTK systems, %d with ephemeris",
                 last_msg, nu, nsel, neph);
        set_msg(m);
    } else if (ok) {
        char m[128];
        snprintf(m, sizeof(m), "rover %d obs (%d dropped: L1 code incompatible with base), base %d obs, %s",
                 nu, ndrop, base_n,
                 rtk.sol.stat == SOLQ_FIX ? "fixed" : rtk.sol.stat == SOLQ_FLOAT ? "float" : "no RTK");
        set_msg(m);
    }
    if (ok && rtk.sol.stat != SOLQ_NONE && t_first.time == 0) t_first = rtk.sol.time;
    if (ok && rtk.sol.stat == SOLQ_FIX && fix_guard_s > 0.0 &&
        timediff(rtk.sol.time, t_first) < fix_guard_s) {   // start-up guard: report the float solution
        for (int i = 0; i < 3; i++) rtk.sol.rr[i] = rtk.x[i];
        rtk.sol.stat = SOLQ_FLOAT;
    }
    if (ok) {
        if (rtk.sol.stat == SOLQ_FIX || rtk.sol.stat == SOLQ_FLOAT) {
            n_sol++;
            if (rtk.sol.stat == SOLQ_FIX) n_fix++;
        }
        if (fp_pos) {
            outsol(fp_pos, &rtk.sol, rtk.rb, &sopt);
            fflush(fp_pos);
        }
    }
    pthread_mutex_unlock(&mtx);
}

// JNI: status, see NST and RtkStatus.kt for the layout
JNIEXPORT jdoubleArray JNICALL JNI_FN(nativeRtkStatus)(JNIEnv *env, jclass cls)
{
    double s[NST] = {0}, pos[3], bpos[3], P[9], Q[9];
    int week;

    pthread_mutex_lock(&mtx);
    const sol_t *sol = &rtk.sol;
    s[0] = enabled;
    s[1] = rtk_ready ? sol->stat : 0;
    if (rtk_ready && sol->stat != SOLQ_NONE && norm(sol->rr, 3) > 1e6) {
        ecef2pos(sol->rr, pos);
        s[2] = pos[0] * R2D; s[3] = pos[1] * R2D; s[4] = pos[2];
        P[0] = sol->qr[0]; P[4] = sol->qr[1]; P[8] = sol->qr[2];
        P[1] = P[3] = sol->qr[3]; P[5] = P[7] = sol->qr[4]; P[2] = P[6] = sol->qr[5];
        covenu(pos, P, Q);
        s[5] = sqrt(fabs(Q[0])); s[6] = sqrt(fabs(Q[4])); s[7] = sqrt(fabs(Q[8]));
        s[8] = sol->ratio;
        s[9] = sol->ns;
        s[10] = sol->age;
        if (norm(base_rr, 3) > 1e6) {
            double d[3] = {sol->rr[0] - base_rr[0], sol->rr[1] - base_rr[1], sol->rr[2] - base_rr[2]};
            s[11] = norm(d, 3);
        }
        s[20] = time2gpst(sol->time, &week);
    }
    if (norm(base_rr, 3) > 1e6) {
        ecef2pos(base_rr, bpos);
        s[12] = bpos[0] * R2D; s[13] = bpos[1] * R2D; s[14] = bpos[2];
        s[21] = 1;
    }
    s[15] = base_epochs;
    s[16] = rtcm_ready ? rtcm.staid : 0;
    s[17] = n_fix;
    s[18] = n_sol;
    s[19] = base_bytes;
    s[22] = base_n;
    s[23] = base_n > 0 ? time2gpst(base_time, &week) : 0;
    s[24] = rtk_ready ? rtk.nfix : 0;
    s[25] = rover_sol.stat;
    pthread_mutex_unlock(&mtx);

    jdoubleArray a = (*env)->NewDoubleArray(env, NST);
    (*env)->SetDoubleArrayRegion(env, a, 0, NST, s);
    return a;
}

// JNI: last diagnostic message
JNIEXPORT jstring JNICALL JNI_FN(nativeRtkMessage)(JNIEnv *env, jclass cls)
{
    char m[160];
    pthread_mutex_lock(&mtx);
    snprintf(m, sizeof(m), "%s", last_msg);
    pthread_mutex_unlock(&mtx);
    return (*env)->NewStringUTF(env, m);
}

// JNI: $GPGGA of the rover single-point solution, for VRS mountpoints ("" if none)
JNIEXPORT jstring JNICALL JNI_FN(nativeRtkGga)(JNIEnv *env, jclass cls)
{
    uint8_t buff[256] = "";
    pthread_mutex_lock(&mtx);
    if (rover_sol.stat != SOLQ_NONE && norm(rover_sol.rr, 3) > 1e6) {
        int n = outnmea_gga(buff, &rover_sol);
        buff[n < 255 ? n : 255] = '\0';
    }
    pthread_mutex_unlock(&mtx);
    return (*env)->NewStringUTF(env, (const char *)buff);
}
