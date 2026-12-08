"""Cycle slip detection by time-differenced carrier phase (TDCP), rover only.

Between two consecutive epochs, the phase change of every satellite is explained by 4 unknowns
(receiver displacement dx, dy, dz and clock change); the satellite motion and clock come from the
ephemeris and an approximate (metre level) receiver position. A satellite whose residual exceeds
the threshold after a least-squares fit has slipped. No base station and no exact position are
needed, so the same test can run live in the receiver.

usage: python3 -I tools/tdcp_slip.py rover.obs nav [THRESHOLD_M] [--times HH:MM:SS,...]
"""
import sys, math, collections, datetime
import numpy as np
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from l2_ddfrac import parse_obs, parse_nav, geom, elev, rx_clock, LAM, C

CODES = {"L1C": 1, "L2S": 2}
ELMIN = 5.0   # deg: TDCP works on low satellites too (no troposphere/multipath model needed over 1 s)


def main():
    rov_fn, nav_fn = sys.argv[1:3]
    thr = float(sys.argv[3]) if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else 0.05
    marks = set(sys.argv[sys.argv.index("--times") + 1].split(",")) if "--times" in sys.argv else set()
    rpos, R = parse_obs(rov_fn); eph = parse_nav(nav_fn)
    for l in open(rov_fn):
        if l.startswith(">"):
            p = l[1:].split(); day = datetime.date(int(p[0]), int(p[1]), int(p[2])); break
    sow0 = ((day.weekday() + 1) % 7) * 86400.0
    rx = np.array(rpos)
    ts = sorted(R)
    prev = None; allres = collections.defaultdict(list); events = []
    for t in ts:
        ro = R[t]
        dtr = rx_clock(eph, sow0, ro, tuple(rx), t)
        cur = {}
        if dtr is not None:
            for s, v in ro.items():
                if not eph.get(s): continue
                e = min(eph[s], key=lambda e: abs(e["toc_sod"] - t))
                rho, dts, sp = geom(e, sow0, tuple(rx), t - dtr)
                if elev(tuple(rx), sp) < ELMIN: continue
                u = (np.array(sp) - rx) / rho
                for code, f in CODES.items():
                    if code in v: cur[(s, f)] = (v[code] * LAM[f] - rho + C * dts, u)
        if prev is not None and t - prev[0] < 1.5:
            # displacement + clock from L1 (more satellites), robust: reject the worst until all fit
            k1 = [k for k in cur if k[1] == 1 and k in prev[1]]
            if len(k1) >= 5:
                y1 = np.array([cur[k][0] - prev[1][k][0] for k in k1])
                A1 = np.array([np.r_[-cur[k][1], 1.0] for k in k1])
                use = np.ones(len(k1), bool)
                while True:
                    x, *_ = np.linalg.lstsq(A1[use], y1[use], rcond=None)
                    rr = np.where(use, np.abs(y1 - A1 @ x), 0)
                    j = int(np.argmax(rr))
                    if rr[j] > thr and use.sum() > 5: use[j] = False
                    else: break
                hh = f"{int(t//3600):02d}:{int(t%3600//60):02d}:{int(t%60):02d}"
                # L2 shares displacement and clock change (inter-frequency bias is constant)
                k2 = [k for k in cur if k[1] == 2 and k in prev[1]]
                y2 = np.array([cur[k][0] - prev[1][k][0] for k in k2]) if k2 else np.zeros(0)
                A2 = np.array([np.r_[-cur[k][1], 1.0] for k in k2]) if k2 else np.zeros((0, 4))
                r2 = y2 - A2 @ x if k2 else np.zeros(0)
                for keys, r, f in ((k1, y1 - A1 @ x, 1), (k2, r2, 2)):
                    for i, k in enumerate(keys):
                        if abs(r[i]) > thr: events.append((hh, f, k[0], r[i] / LAM[f]))
                        else: allres[f].append(abs(r[i]))
        prev = (t, cur)
    for f, L in allres.items():
        good = sorted(L)
        n = len(good)
        print(f"L{f} : résidu TDCP des satellites gardés : médiane {1000*good[n//2]:.1f} mm, 99 % {1000*good[int(.99*n)]:.1f} mm, max {1000*good[-1]:.0f} mm ({n} mesures)")
    print(f"sauts détectés (seuil {thr*100:.0f} cm) : {len(events)}")
    for hh, f, s, cyc in events:
        print(f"  {hh} L{f} {s} {cyc:+.2f} cycle" + ("   <== aussi vu par l'audit" if hh in marks else ""))


if __name__ == "__main__":
    main()
