"""Search the offset of the L2 antenna (CH2, J4) from the L1 antenna (CH1, J1) that explains the
per-satellite L2 phase offsets of the rover.

If the L2 offsets come only from the two antennas being at different places, one offset vector
b (ENU) brings every L2 double-difference residual to an integer for every satellite and epoch.
A per-satellite bias of the receiver would not.

usage:
  python3 -I tools/l2_antfit.py rover.obs base.obs nav "x y z" REF
    "x y z": ECEF of the L1 antenna (m), e.g. from an L1 static fix; REF: reference satellite
Prints the best offsets (grid search, cost = sum of 1 - cos(2 pi residual)) and, for the best
one, the remaining L2 offset of each satellite (should be ~0 if the hypothesis is right).
"""
import sys, math, collections, datetime
import numpy as np
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from l2_ddfrac import parse_obs, parse_nav, geom, elev, rx_clock, LAM, C


def enu_rot(rx):
    lat = math.atan2(rx[2], math.hypot(rx[0], rx[1]) * (1 - 0.00669438)); lon = math.atan2(rx[1], rx[0])
    return np.array([[-math.sin(lon), math.cos(lon), 0],
                     [-math.sin(lat) * math.cos(lon), -math.sin(lat) * math.sin(lon), math.cos(lat)],
                     [math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)]])


def main():
    rov_fn, base_fn, nav_fn, rpos, ref = sys.argv[1:6]
    bpos, B = parse_obs(base_fn); _, R = parse_obs(rov_fn); eph = parse_nav(nav_fn)
    rx = tuple(map(float, rpos.split())); Rm = enu_rot(rx)
    for l in open(rov_fn):
        if l.startswith(">"):
            p = l[1:].split(); day = datetime.date(int(p[0]), int(p[1]), int(p[2])); break
    sow0 = ((day.weekday() + 1) % 7) * 86400.0
    bt = {round(t): t for t in B}
    rows = []                                  # (sat, t, DD L2 residual cycles, ENU unit diff s-ref, DD L1)
    for tr, ro in sorted(R.items()):
        tb = bt.get(round(tr))
        if tb is None: continue
        ba = B[tb]; sats = [s for s in ro if s in ba and eph.get(s)]
        dtr = rx_clock(eph, sow0, {s: ro[s] for s in sats}, rx, tr)
        dtb = rx_clock(eph, sow0, {s: ba[s] for s in sats}, bpos, tb)
        if dtr is None or dtb is None: continue
        g = {}; u = {}
        for s in sats:
            e = min(eph[s], key=lambda e: abs(e["toc_sod"] - tr))
            rr, _, sp = geom(e, sow0, rx, tr - dtr); rb, _, _ = geom(e, sow0, bpos, tb - dtb)
            if elev(rx, sp) < 15: continue
            g[s] = rr - rb; u[s] = Rm @ ((np.array(sp) - np.array(rx)) / rr)
        if ref not in g or not all(k in ro[ref] for k in ("L1C", "L2S")) or \
                not all(k in ba[ref] for k in ("L1C", "L2X")): continue
        r2 = lambda s: ro[s]["L2S"] - ba[s]["L2X"] - g[s] / LAM[2]
        r1 = lambda s: ro[s]["L1C"] - ba[s]["L1C"] - g[s] / LAM[1]
        for s in g:
            if s == ref or not all(k in ro[s] for k in ("L1C", "L2S")) or \
                    not all(k in ba[s] for k in ("L1C", "L2X")): continue
            rows.append((s, tr, r2(s) - r2(ref), u[s] - u[ref], r1(s) - r1(ref)))
    sats = sorted({r[0] for r in rows})
    print("mesures L2:", len(rows), {s: sum(r[0] == s for r in rows) for s in sats})
    l1 = np.array([r[4] for r in rows]); l1 = (l1 + 0.5) % 1 - 0.5
    print("contrôle L1 (doit être ~0): rms %.3f cycle" % np.sqrt((l1 ** 2).mean()))
    Y = np.array([r[2] for r in rows]); U = np.array([r[3] for r in rows])
    # an antenna at rx + b sees the range shortened by u.b: residual += -(u_s - u_ref).b / lambda
    g1 = np.arange(-0.25, 0.2501, 0.005); gu = np.arange(-0.10, 0.1001, 0.005)
    E, N, H = np.meshgrid(g1, g1, gu, indexing="ij"); Bv = np.stack([E.ravel(), N.ravel(), H.ravel()], 1)
    cost = np.zeros(len(Bv))
    for k in range(0, len(Y), 100):
        cost += (1 - np.cos(2 * np.pi * (Y[k:k + 100] + (Bv @ U[k:k + 100].T) / LAM[2]))).sum(1)
    order = np.argsort(cost)
    print("sans déplacement (b = 0): coût %.1f" % cost[np.argmin(np.linalg.norm(Bv, axis=1))])
    shown = []
    for j in order:
        if any(np.linalg.norm(Bv[j] - x) < 0.03 for x in shown): continue
        shown.append(Bv[j])
        print("b = E %+.3f N %+.3f U %+.3f m (|b| %.3f)  coût %.1f" % (*Bv[j], np.linalg.norm(Bv[j]), cost[j]))
        if len(shown) == 3: break
    b = shown[0]
    for b_lab, bb in (("b = 0", np.zeros(3)), ("meilleur b", b)):
        res = (Y + U @ bb / LAM[2] + 0.5) % 1 - 0.5
        per = {s: np.angle(np.exp(2j * np.pi * res[[r[0] == s for r in rows]]).mean()) / (2 * np.pi) for s in sats}
        print(b_lab + ":", " ".join(f"{s} {v:+.2f}" for s, v in per.items()),
              " | rms %.3f cycle" % np.sqrt((res ** 2).mean()))


if __name__ == "__main__":
    main()
