/* Host replay of the EliseSDR RTK engine (rtk_engine.c unchanged except eratio/minlock macros).
 * rover RTCM3 (app output) + base RTCM3 (NTRIP capture), fed in time order.
 * usage: replay rover.rtcm3 base.rtcm3 out.pos mode nf elmask minamb ratio */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "jni.h"
#include "rtklib.h"
#define F(n) Java_com_hamidi_pocketsdr_core_NativeSdr_##n
void F(nativeRtkConfig)(JNIEnv *, jclass, jint, jint, jint, jdouble, jint, jdouble, jboolean, jdouble, jdouble, jdouble, jstring);
void F(nativeRtkL2Corr)(JNIEnv *, jclass, jstring);
void F(nativeRtkL2AntOffset)(JNIEnv *, jclass, jdouble, jdouble, jdouble);
void F(nativeRtkTdcp)(JNIEnv *, jclass, jint, jdouble, jint);
void F(nativeRtkFixGuard)(JNIEnv *, jclass, jdouble);
void F(nativeRtkCn0Weight)(JNIEnv *, jclass, jint, jdouble, jdouble, jdouble);
void F(nativeRtkMinAmb)(JNIEnv *, jclass, jint);
void F(nativeRtkStart)(JNIEnv *, jclass);
void F(nativeRtkTrace)(JNIEnv *, jclass, jstring, jint);
void F(nativeRtkInput)(JNIEnv *, jclass, jbyteArray, jint);
void sdr_pvt_epoch_hook(const obs_t *obs, const nav_t *nav, const sol_t *sol);
void elise_iono_epoch(const obs_t *obs, const nav_t *nav) {}

static const char *gs(void *e, jstring s, void *c) { return s; }
static void rs(void *e, jstring s, const char *p) {}
static jbyte *gb(void *e, jbyteArray a, void *c) { return a; }
static void rb(void *e, jbyteArray a, jbyte *p, jint m) {}
static const struct JNINativeInterface_ ifc = { gs, rs, gb, rb, NULL, NULL, NULL };
static JNIEnv envv = &ifc;

/* optional: rover clock offset per epoch (Pocket SDR $POS dtr) -> observations moved to the true epoch */
static double dtr_t[100000], dtr_v[100000]; static int ndtr = 0;
static double prevL[MAXSAT][NFREQ + NEXOBS]; static gtime_t prevT[MAXSAT];
static double dtr_at(double sow) { double b = 0, bd = 1e9; for (int i = 0; i < ndtr; i++) { double d = fabs(dtr_t[i] - sow); if (d < bd) { bd = d; b = dtr_v[i]; } } return bd < 1.5 ? b : 0.0; }
static void fix_clock(obs_t *o)
{
    if (!ndtr) return;
    for (int i = 0; i < o->n; i++) {
        obsd_t *d = o->data + i; int w; double sow = time2gpst(d->time, &w), dt = dtr_at(sow);
        int ok = prevT[d->sat - 1].time && fabs(timediff(d->time, prevT[d->sat - 1])) < 1.5;
        for (int k = 0; k < NFREQ + NEXOBS; k++) {
            double fr = sat2freq(d->sat, d->code[k], NULL), rate = 0.0;      /* geometric range rate (m/s) from L */
            if (fr <= 0) continue;
            if (ok && d->L[k] != 0.0 && prevL[d->sat - 1][k] != 0.0) rate = (d->L[k] - prevL[d->sat - 1][k]) / timediff(d->time, prevT[d->sat - 1]) * CLIGHT / fr;
            double Lraw = d->L[k];
            if (d->P[k] != 0.0) d->P[k] += -CLIGHT * dt + rate * dt;
            if (d->L[k] != 0.0) d->L[k] += (-CLIGHT * dt + rate * dt) * fr / CLIGHT;
            prevL[d->sat - 1][k] = Lraw;
        }
        prevT[d->sat - 1] = d->time;
    }
}
static unsigned char *slurp(const char *f, long *n)
{
    FILE *fp = fopen(f, "rb"); if (!fp) { perror(f); exit(1); }
    fseek(fp, 0, SEEK_END); *n = ftell(fp); rewind(fp);
    unsigned char *b = malloc(*n); if (fread(b, 1, *n, fp) != (size_t)*n) exit(1); fclose(fp); return b;
}

int main(int argc, char **argv)
{
    if (argc < 9) { fprintf(stderr, "usage\n"); return 1; }
    JNIEnv *env = &envv;
    int mode = atoi(argv[4]), nf = atoi(argv[5]), minamb = atoi(argv[7]);
    double elmask = atof(argv[6]), ratio = atof(argv[8]);
    int navsys = SYS_GPS | SYS_GAL | SYS_CMP | SYS_GLO;
    if (getenv("NAVSYS")) navsys = atoi(getenv("NAVSYS"));    /* RTKLIB SYS_ mask: 1 GPS, 8 GAL, 32 BDS */
    F(nativeRtkConfig)(env, NULL, mode, 1, nf, ratio, navsys, elmask, 1, 0, 0, 0, argv[3]);
    F(nativeRtkL2Corr)(env, NULL, "");
    { double e = 0.025, n = 0.097, u = -0.030;                   /* default: settings 2.5 / 9.7 / -3.0 cm */
      const char *a = getenv("L2ANT");                            /* L2ANT="E,N,U" in cm */
      if (a) { sscanf(a, "%lf,%lf,%lf", &e, &n, &u); e /= 100; n /= 100; u /= 100; }
      F(nativeRtkL2AntOffset)(env, NULL, e, n, u); }
    F(nativeRtkTdcp)(env, NULL, 0, 0.05, 1);
    F(nativeRtkFixGuard)(env, NULL, argc > 9 ? atof(argv[9]) : 0.0);
    F(nativeRtkCn0Weight)(env, NULL, 0, 4.8, 2.5, 45.0);
    F(nativeRtkMinAmb)(env, NULL, minamb);
    F(nativeRtkStart)(env, NULL);
    if (getenv("TRACE")) F(nativeRtkTrace)(env, NULL, getenv("TRACE"), getenv("TLEVEL") ? atoi(getenv("TLEVEL")) : 3);

    if (getenv("DTRFILE")) { FILE *fp = fopen(getenv("DTRFILE"), "r"); while (fp && ndtr < 100000 && fscanf(fp, "%lf %lf", dtr_t + ndtr, dtr_v + ndtr) == 2) ndtr++; if (fp) fclose(fp); fprintf(stderr, "dtr: %d\n", ndtr); }
    long nr, nb; unsigned char *R = slurp(argv[1], &nr), *B = slurp(argv[2], &nb);
    /* byte offsets where each base epoch completes */
    rtcm_t bt; init_rtcm(&bt);
    gtime_t t0 = epoch2time((double[]){2026, 12, 5, 13, 0, 0}); bt.time = t0;
    long *bend = malloc(sizeof(long) * 100000); gtime_t *btim = malloc(sizeof(gtime_t) * 100000); int nbe = 0;
    for (long i = 0; i < nb; i++) if (input_rtcm3(&bt, B[i]) == 1 && bt.obs.n > 0) { bend[nbe] = i + 1; btim[nbe++] = bt.obs.data[0].time; }
    free_rtcm(&bt);
    rtcm_t rv; init_rtcm(&rv); rv.time = t0;
    gtime_t tstart = {0};
    if (getenv("START")) { double h, mi, se; sscanf(getenv("START"), "%lf:%lf:%lf", &h, &mi, &se); tstart = epoch2time((double[]){2026, 12, 5, h, mi, se}); }
    long bpos = 0; int bi = 0, ne = 0; sol_t sol = {0};
    for (long i = 0; i < nr; i++) {
        int ret = input_rtcm3(&rv, R[i]);
        if (ret != 1 || rv.obs.n <= 0) continue;
        gtime_t t = rv.obs.data[0].time;
        if (tstart.time && timediff(t, tstart) < 0.0) continue;
        while (bi < nbe && timediff(btim[bi], t) <= 0.0) bi++;    /* feed base up to epoch <= t */
        if (bi > 0 && bend[bi - 1] > bpos) { F(nativeRtkInput)(env, NULL, (jbyteArray)(B + bpos), (jint)(bend[bi - 1] - bpos)); bpos = bend[bi - 1]; }
        if (bi == 0) continue;
        obs_t o = rv.obs;
        fix_clock(&o);
        sdr_pvt_epoch_hook(&o, &rv.nav, &sol);
        ne++;
    }
    fprintf(stderr, "rover epochs fed %d, base epochs %d, rover eph %d\n", ne, nbe, rv.nav.n);
    return 0;
}
