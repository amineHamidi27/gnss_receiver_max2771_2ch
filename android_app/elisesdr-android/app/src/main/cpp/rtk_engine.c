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

#define JNI_FN(name) Java_com_hamidi_pocketsdr_core_NativeSdr_##name
#define NST 26                      // size of the status array returned to Kotlin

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
    // a satellite joins ambiguity resolution only after 30 s of continuous lock: a rising or
    // reacquired satellite broke a 236 s fix at once (2026-10-14); 60 s left too few Galileo
    popt.minlock = 30;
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

JNIEXPORT void JNICALL JNI_FN(nativeRtkStart)(JNIEnv *env, jclass cls)
{
    pthread_mutex_lock(&mtx);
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

// Called by sdr_pvt_udsol() (Pocket SDR) after each single-point solution,
// with the PVT mutex held. Runs rtkpos() if base data are available.
void sdr_pvt_epoch_hook(const obs_t *obs, const nav_t *nav, const sol_t *sol)
{
    static obsd_t buf[MAXOBS * 2];
    int nu = 0, mask[MAXSAT] = {0};

    pthread_mutex_lock(&mtx);
    rover_sol = *sol;
    if (!enabled || !rtk_ready || base_n <= 0 || norm(base_rr, 3) < 1e6) {
        if (enabled) set_msg(base_n <= 0 ? "no base observation yet" : "base position unknown");
        pthread_mutex_unlock(&mtx);
        return;
    }
    // rover: one L1 observation set per satellite (several RF channels may track it)
    for (int i = 0; i < obs->n && nu < MAXOBS; i++) {
        const obsd_t *d = obs->data + i;
        if (d->P[0] == 0.0 || mask[d->sat - 1]) continue;
        buf[nu] = *d;
        buf[nu++].rcv = 1;
        mask[d->sat - 1] = 1;
    }
    if (nu < 4) {
        char m[64];
        snprintf(m, sizeof(m), "rover: %d satellites with pseudorange (4 needed)", nu);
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
    int ok = rtkpos(&rtk, buf, nu + base_n, &nv);
    if (rtk.neb > 0) {
        take_rtk_msg();
        char m[160];
        snprintf(m, sizeof(m), "%s | rover %d sats, %d in RTK systems, %d with ephemeris",
                 last_msg, nu, nsel, neph);
        set_msg(m);
    } else if (ok) {
        char m[96];
        snprintf(m, sizeof(m), "rover %d obs, base %d obs, %s", nu, base_n,
                 rtk.sol.stat == SOLQ_FIX ? "fixed" : rtk.sol.stat == SOLQ_FLOAT ? "float" : "no RTK");
        set_msg(m);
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
