/* EliseSDR RTK extensions (opt-in, compiled only with -DELISESDR_RTK_EXT).
 * All members zero = RTKLIB 2.4.3 behaviour. Single rtk_t instance assumed. */
#ifndef RTKEXT_H
#define RTKEXT_H
typedef struct {
    /* M1: position-domain false-fix checks */
    double chi2pos;   /* reject fix if (xfix-xfloat)'Pf^-1(xfix-xfloat) > chi2pos (3 dof); 0=off */
    int    nconsist;  /* fix output only after this many consecutive consistent candidate fixes; 0=off */
    double jump0;     /* consistency: allowed epoch-to-epoch fix jump (m) */
    double vmax;      /* consistency: + vmax*dt (m/s), 0 in static use */
    double tstart;    /* no fix during the first tstart s after filter start; 0=off */
    int    minnb;     /* no fix with fewer than minnb DD ambiguities; 0=off */
    /* M2: partial ambiguity resolution */
    int    par;       /* 0=off, 1=drop lowest elevation, 2=drop largest ambiguity variance,
                         3=drop largest normalized fixed-float residual */
    double parratio;  /* ratio-test threshold for reduced sets (multiple-hypothesis compensation), 0=thresar[0] */
    int    parmin;    /* minimum number of DD ambiguities kept by PAR (>=2) */
    /* M3: robust down-weighting (IGG-III) of post-fit standardized DD residuals */
    double igg0,igg1; /* thresholds k0,k1; igg1=0 -> off */
    /* N1: demo5-style satellite exclusion for AR (pos2-mindropsats, RTKLIB demo5 b34 manage_amb_LAMBDA).
       When the full-set ratio test fails and there are >= n1_mindrop DD ambiguities, one satellite is
       excluded per epoch (round-robin); the reduced set is accepted if its ratio passes thresar[0] and is
       >= n1_ratio times the full-set ratio. The satellite then stays excluded while AR keeps passing
       (at most n1_hold epochs). */
    int    n1_mindrop; /* 0=off */
    double n1_ratio;   /* required improvement factor (demo5 uses 1.5) */
    double n1_thr;     /* minimum ratio of the reduced set (0 = thresar[0]); counters the multiple-hypothesis effect */
    int    n1_hold;    /* maximum number of epochs an accepted exclusion is kept */
    /* N2: extra measurement variance from rover C/N0 (SIGMA-epsilon form): per satellite
       var += n2_k[i]*10^(-(snr-n2_snr0)/10) (m^2), i = 0:phase f1, 1:phase f2, 2:code f1, 3:code f2; 0=off */
    double n2_k[4];
    double n2_snr0;    /* reference C/N0 (dB-Hz), 0 = 45; a missing C/N0 counts as n2_snr0-15 */
    /* W1: wide-lane-first (cascaded) ambiguity resolution, nf>=2 only. Per satellite arc (reset on LLI/slip/gap) the
       single-difference Melbourne-Wubbena combination (rover-base, in WL cycles) is averaged. A double-difference WL
       ambiguity N1-N2 is declared fixed when both averages have >= wl_nmin epochs, the DD standard error is <= wl_sigmax
       (cycles) and the mean is within wl_thr (cycles) of an integer. The fixed WL values constrain the float N1-N2
       (pseudo-observation, std wl_sigc cycles, on a copy of x,P) before LAMBDA and the usual ratio test.
       0 = off (RTKLIB behaviour), 1 = on. */
    int    wl_mode;
    int    wl_nmin;    /* minimum epochs of the MW average per satellite, 0 = 30 */
    double wl_thr;     /* max |mean - round(mean)| in cycles, 0 = 0.15 */
    double wl_sigmax;  /* max DD standard error of the MW mean in cycles, 0 = 0.12 */
    double wl_sigc;    /* std of the WL pseudo-observation in cycles, 0 = 0.02 */
} rtkext_t;
extern rtkext_t g_rtkext;
/* W1 statistics: [0] WL pairs offered, [1] WL pairs fixed, [2] epochs with a WL constraint applied */
extern long g_wl_stat[3];
#endif
