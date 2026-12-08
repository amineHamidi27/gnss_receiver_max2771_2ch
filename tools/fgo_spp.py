"""Minimal factor-graph (GTSAM python) single-frequency GNSS positioning, compared with RTKLIB single.

Python equivalent of the idea of taroz/gtsam_gnss (arXiv:2502.08158), not a port of it. Rover only, L1/E1,
GPS + Galileo (a constant inter-system bias per extra system; BeiDou is supported by the code, absent from
our data). Two graphs are solved on the same data:
  PR   : robust (Huber) pseudorange factors + weak priors (equivalent to one weighted LS per epoch)
  FULL : PR + TDCP factors between epochs (phase difference) + Doppler factors + motion/clock models
The RINEX files have no Doppler observable, so the "Doppler" is the centred carrier-phase rate
(L(t+1)-L(t-1))/2 : it is NOT independent of the TDCP factors (documented in RESULTATS_fgo.md).

usage: python3 -I tools/fgo_spp.py DATADIR OUTDIR RTKLIB_SINGLE.pos [--tag NAME]
  DATADIR : folder with rover.obs, rover.nav, pos_xyz.txt (reference, only used to print OFFSETS)
  RTKLIB_SINGLE.pos : output of `rnx2rtkp -k single.conf` (x/y/z format). Only offsets are printed/written.
needs gtsam (pip, in a venv) and numpy; matplotlib for the PNG.
"""
import sys, os, math, datetime, collections, json
import numpy as np
import gtsam
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from l2_ddfrac import satpos, geom, elev, C, OMGE   # same ephemeris code as tdcp_slip / l2_ddfrac

ELMASK = 15.0                                   # deg, same as the RTKLIB conf
CODES = {"G": ("C1C", "L1C"), "E": ("C1B", "L1B"), "C": ("C2I", "L2I")}
LAM = {"G": C / 1575.42e6, "E": C / 1575.42e6, "C": C / 1561.098e6}
ION_DEFAULT = (0.1118E-07, -0.7451E-08, -0.5961E-07, 0.1192E-06, 0.1167E+06, -0.2294E+06, -0.1311E+06, 0.1049E+07)
SLIP_THR = 0.10                                 # m, TDCP pair screening (tdcp_slip.py uses 5 cm; looser here)


# ---------------------------------------------------------------- parsing
def parse_obs(fn):
    ty, pos, data, hdr, cur, t = {}, None, {}, True, None, None
    for l in open(fn):
        if hdr:
            if "SYS / # / OBS TYPES" in l:
                if l[0] != " ": cur = l[0]; ty[cur] = l[7:60].split()
                else: ty[cur] += l[7:60].split()
            elif "APPROX POSITION XYZ" in l: pos = np.array(l[:42].split(), float)
            elif "END OF HEADER" in l: hdr = False
            continue
        if l[0] == ">":
            p = l[1:].split(); t = int(p[3]) * 3600 + int(p[4]) * 60 + float(p[5]); data[t] = {}; continue
        if t is None or l[0] not in CODES: continue
        v = {}
        for i, name in enumerate(ty.get(l[0], [])):
            f = l[3 + 16 * i: 3 + 16 * i + 14]
            if f.strip():
                try: v[name] = float(f)
                except ValueError: pass
        pc, lc = CODES[l[0]]
        if pc in v and lc in v and v[pc] > 1e6 and v[lc] != 0: data[t][l[:3]] = (v[pc], v[lc])
    day = None
    for l in open(fn):
        if l.startswith(">"): p = l[1:].split(); day = datetime.date(int(p[0]), int(p[1]), int(p[2])); break
    return pos, data, day


def parse_nav(fn):
    """GPS and Galileo Kepler ephemerides (same 8-line layout) with the group delay (tgd/BGD E5b-E1)."""
    eph = collections.defaultdict(list); hdr = True; lines = []
    num = lambda s: float(s.replace("D", "E"))
    for l in open(fn):
        if hdr:
            if "END OF HEADER" in l: hdr = False
            continue
        if l[0] in "GRECJIS": lines = [l]
        else: lines.append(l)
        if lines and lines[0][0] in "GE" and len(lines) == 8:
            h = lines[0]; vals = [num(h[23 + 19 * k: 42 + 19 * k]) for k in range(3)]
            for x in lines[1:]:
                vals += [num(x[4 + 19 * k: 23 + 19 * k]) if x[4 + 19 * k: 23 + 19 * k].strip() else 0.0 for k in range(4)]
            hh, mm, ss = int(h[15:17]), int(h[18:20]), int(h[21:23])
            tgd = vals[25] if h[0] == "G" else vals[26]
            eph[h[:3]].append(dict(af0=vals[0], af1=vals[1], af2=vals[2], crs=vals[4], dn=vals[5], m0=vals[6],
                                   cuc=vals[7], e=vals[8], cus=vals[9], sqa=vals[10], toe=vals[11], cic=vals[12],
                                   om0=vals[13], cis=vals[14], i0=vals[15], crc=vals[16], w=vals[17], omd=vals[18],
                                   idot=vals[19], toc_sod=hh * 3600 + mm * 60 + ss, tgd=tgd))
            lines = []
    return eph


# ---------------------------------------------------------------- atmosphere (RTKLIB-like models)
def ecef2llh(x):
    a, f = 6378137.0, 1 / 298.257223563; e2 = f * (2 - f)
    lon = math.atan2(x[1], x[0]); p = math.hypot(x[0], x[1]); lat = math.atan2(x[2], p * (1 - e2))
    for _ in range(6):
        N = a / math.sqrt(1 - e2 * math.sin(lat) ** 2); h = p / math.cos(lat) - N
        lat = math.atan2(x[2], p * (1 - e2 * N / (N + h)))
    return lat, lon, h


def enu_rot(lat, lon):
    sl, cl, so, co = math.sin(lat), math.cos(lat), math.sin(lon), math.cos(lon)
    return np.array([[-so, co, 0], [-sl * co, -sl * so, cl], [cl * co, cl * so, sl]])


def azel(rx, sp, R):
    e = R @ (np.asarray(sp) - rx); return math.atan2(e[0], e[1]), math.asin(e[2] / np.linalg.norm(e))


def trop_saas(lat, h, el):
    if h < -100 or h > 1e4 or el <= 0.0: return 0.0
    h = max(h, 0.0); pres = 1013.25 * (1 - 2.2557e-5 * h) ** 5.2568; temp = 15 - 6.5e-3 * h + 273.16
    e = 6.108 * 0.7 * math.exp((17.15 * temp - 4684.0) / (temp - 38.45)); z = math.pi / 2 - el
    return (0.0022768 * pres / (1 - 0.00266 * math.cos(2 * lat) - 0.00028 * h / 1e3) + 0.002277 * (1255 / temp + 0.05) * e) / math.cos(z)


def iono_klob(sow, lat, lon, az, el, ion=ION_DEFAULT):
    if el <= 0: return 0.0
    psi = 0.0137 / (el / math.pi + 0.11) - 0.022
    phi = max(-0.416, min(0.416, lat / math.pi + psi * math.cos(az)))
    lam = lon / math.pi + psi * math.sin(az) / math.cos(phi * math.pi)
    phi += 0.064 * math.cos((lam - 1.617) * math.pi)
    tt = (43200.0 * lam + sow) % 86400.0
    amp = max(0.0, ion[0] + phi * (ion[1] + phi * (ion[2] + phi * ion[3])))
    per = max(72000.0, ion[4] + phi * (ion[5] + phi * (ion[6] + phi * ion[7])))
    x = 2 * math.pi * (tt - 50400.0) / per; f = 1 + 16 * (0.53 - el / math.pi) ** 3
    return C * f * (5e-9 + amp * (1 + x * x * (-0.5 + x * x / 24)) if abs(x) < 1.57 else 5e-9)


# ---------------------------------------------------------------- per-epoch geometry
def sat_geom(eph, sow0, s, x, t, dtr):
    if not eph.get(s): return None
    e = min(eph[s], key=lambda e: abs(e["toc_sod"] - t))
    rho, dts, sp = geom(e, sow0, tuple(x), t - dtr)
    return np.array(sp), dts - e["tgd"], rho


def spp_pass(obs, eph, sow0, x0):
    """per-epoch Gauss-Newton LS (common clock, no weights): linearisation point and initial states"""
    out = {}; x = np.array(x0, float); b = 0.0
    for t in sorted(obs):
        ro = obs[t]
        for it in range(6):
            rows, res = [], []
            for s, (P, L) in ro.items():
                g = sat_geom(eph, sow0, s, x, t, b / C)
                if g is None: continue
                sp, dts, rho = g
                if it > 2 and elev(tuple(x), tuple(sp)) < ELMASK: continue
                u = (sp - x) / rho; rows.append(np.r_[-u, 1.0]); res.append(P - (rho - C * dts + b))
            if len(rows) < 4: break
            d, *_ = np.linalg.lstsq(np.array(rows), np.array(res), rcond=None)
            x = x + d[:3]; b += d[3]
            if np.linalg.norm(d[:3]) < 1e-3: break
        out[t] = (x.copy(), b)
    return out


def rolling_median(xs, w=15):
    a = np.array(xs); n = len(a)
    return np.array([np.median(a[max(0, i - w): i + w + 1], axis=0) for i in range(n)])


def build_epochs(obs, eph, sow0, x0):
    ts = sorted(obs); sp1 = spp_pass(obs, eph, sow0, x0)
    xl = rolling_median([sp1[t][0] for t in ts])
    eps = []
    for i, t in enumerate(ts):
        x, b = xl[i], sp1[t][1]; lat, lon, h = ecef2llh(x); R = enu_rot(lat, lon); sats = {}
        for s, (P, L) in obs[t].items():
            g = sat_geom(eph, sow0, s, x, t, b / C)
            if g is None: continue
            sp, dts, rho = g
            az, el = azel(x, sp, R)
            if math.degrees(el) < ELMASK: continue
            corr = trop_saas(lat, h, el) + iono_klob(sow0 + t, lat, lon, az, el)
            sats[s] = dict(sp=sp, dts=dts, el=el, u=(sp - x) / rho, yP=P + C * dts - corr,
                           yL=L * LAM[s[0]] + C * dts, x=x)
        eps.append(dict(t=t, x=x, b=b, sats=sats))
    return eps


def pair_check(e0, e1, sow0, eph):
    """TDCP slip screening between two epochs, like tdcp_slip.py: fit (dx, db) on the common satellites with a
    geometry evaluated at ONE receiver point, reject the worst until all fit. Returns the usable satellites."""
    com = [s for s in e1["sats"] if s in e0["sats"]]
    if len(com) < 5: return []
    x = e0["x"]; y, A = [], []
    for s in com:
        a, b = e0["sats"][s], e1["sats"][s]
        r0 = np.linalg.norm(a["sp"] - x); r1 = np.linalg.norm(b["sp"] - x)
        y.append((b["yL"] - r1) - (a["yL"] - r0)); A.append(np.r_[-b["u"], 1.0])
    y, A = np.array(y), np.array(A); use = np.ones(len(com), bool)
    while True:
        sol, *_ = np.linalg.lstsq(A[use], y[use], rcond=None)
        rr = np.where(use, np.abs(y - A @ sol), 0); j = int(np.argmax(rr))
        if rr[j] > SLIP_THR and use.sum() > 5: use[j] = False
        else: break
    rr = np.abs(y - A @ sol)
    return [s for i, s in enumerate(com) if use[i] and rr[i] <= SLIP_THR]


# ---------------------------------------------------------------- GTSAM factors
Xk = lambda i: gtsam.symbol("x", i); Bk = lambda i: gtsam.symbol("b", i)
Vk = lambda i: gtsam.symbol("v", i); Dk = lambda i: gtsam.symbol("d", i); Ik = lambda c: gtsam.symbol("i", ord(c))


def huber(sig, k=1.345):
    return gtsam.noiseModel.Robust.Create(gtsam.noiseModel.mEstimator.Huber.Create(k), gtsam.noiseModel.Isotropic.Sigma(1, sig))


def iso(n, sig): return gtsam.noiseModel.Isotropic.Sigma(n, sig)


def f_pr(keys, sp, y, noise, O, isb):
    def f(this, v, H):
        x = O + v.atVector(keys[0]); d = sp - x; rho = float(np.linalg.norm(d))
        err = rho + v.atVector(keys[1])[0] + (v.atVector(keys[2])[0] if isb else 0.0) - y
        if H is not None:
            H[0] = (-d / rho).reshape(1, 3); H[1] = np.ones((1, 1))
            if isb: H[2] = np.ones((1, 1))
        return np.array([err])
    return gtsam.CustomFactor(noise, keys, f)


def f_tdcp(keys, sp0, sp1, dy, noise, O):
    def f(this, v, H):
        x0 = O + v.atVector(keys[0]); x1 = O + v.atVector(keys[2]); d0 = sp0 - x0; d1 = sp1 - x1
        r0 = float(np.linalg.norm(d0)); r1 = float(np.linalg.norm(d1))
        err = r1 - r0 + v.atVector(keys[3])[0] - v.atVector(keys[1])[0] - dy
        if H is not None:
            H[0] = (d0 / r0).reshape(1, 3); H[1] = -np.ones((1, 1)); H[2] = (-d1 / r1).reshape(1, 3); H[3] = np.ones((1, 1))
        return np.array([err])
    return gtsam.CustomFactor(noise, keys, f)


def f_dopp(keys, u, c, noise):
    def f(this, v, H):
        err = -float(u @ v.atVector(keys[0])) + v.atVector(keys[1])[0] + c
        if H is not None: H[0] = (-u).reshape(1, 3); H[1] = np.ones((1, 1))
        return np.array([err])
    return gtsam.CustomFactor(noise, keys, f)


def f_motion(keys, dt, noise):                 # x1 - x0 - v0 dt
    def f(this, v, H):
        if H is not None: H[0] = -np.eye(3); H[1] = -dt * np.eye(3); H[2] = np.eye(3)
        return v.atVector(keys[2]) - v.atVector(keys[0]) - dt * v.atVector(keys[1])
    return gtsam.CustomFactor(noise, keys, f)


def f_clock(keys, dt, noise):                  # b1 - b0 - d0 dt
    def f(this, v, H):
        if H is not None: H[0] = -np.ones((1, 1)); H[1] = -dt * np.ones((1, 1)); H[2] = np.ones((1, 1))
        return v.atVector(keys[2]) - v.atVector(keys[0]) - dt * v.atVector(keys[1])
    return gtsam.CustomFactor(noise, keys, f)


def solve(eps, sow0, eph, full, O, log=print):
    g = gtsam.NonlinearFactorGraph(); init = gtsam.Values(); n = len(eps)
    syss = sorted({s[0] for e in eps for s in e["sats"] if s[0] != "G"})
    for c in syss:
        init.insert(Ik(c), np.zeros(1)); g.add(gtsam.PriorFactorVector(Ik(c), np.zeros(1), iso(1, 100.0)))
    nf = collections.Counter()
    for i, e in enumerate(eps):
        init.insert(Xk(i), e["x"] - O); init.insert(Bk(i), np.array([e["b"]]))
        g.add(gtsam.PriorFactorVector(Xk(i), e["x"] - O, iso(3, 1e3)))      # weak: keeps short-sat epochs well posed
        g.add(gtsam.PriorFactorVector(Bk(i), np.array([e["b"]]), iso(1, 1e5)))
        for s, d in e["sats"].items():
            isb = s[0] != "G"; keys = [Xk(i), Bk(i)] + ([Ik(s[0])] if isb else [])
            g.add(f_pr(keys, d["sp"], d["yP"], huber(1.0 / math.sin(d["el"])), O, isb)); nf["PR"] += 1
        if full:
            init.insert(Vk(i), np.zeros(3)); init.insert(Dk(i), np.zeros(1))
            g.add(gtsam.PriorFactorVector(Vk(i), np.zeros(3), iso(3, 100.0)))
            g.add(gtsam.PriorFactorVector(Dk(i), np.zeros(1), iso(1, 100.0)))
    if full:
        ok = []                                                             # pair i-1 -> i usable satellites
        for i in range(1, n):
            e0, e1 = eps[i - 1], eps[i]; dt = e1["t"] - e0["t"]
            if dt > 1.5: ok.append([]); continue
            sats = pair_check(e0, e1, sow0, eph); ok.append(sats)
            g.add(f_motion([Xk(i - 1), Vk(i - 1), Xk(i)], dt, iso(3, 1.0)))
            g.add(f_clock([Bk(i - 1), Dk(i - 1), Bk(i)], dt, iso(1, 1.0)))
            g.add(gtsam.BetweenFactorVector(Vk(i - 1), Vk(i), np.zeros(3), iso(3, 1.0)))
            g.add(gtsam.BetweenFactorVector(Dk(i - 1), Dk(i), np.zeros(1), iso(1, 1.0)))
            for s in sats:
                a, b = e0["sats"][s], e1["sats"][s]
                g.add(f_tdcp([Xk(i - 1), Bk(i - 1), Xk(i), Bk(i)], a["sp"], b["sp"], b["yL"] - a["yL"], huber(0.02), O)); nf["TDCP"] += 1
        for i in range(1, n - 1):                                           # Doppler = centred phase rate
            ea, e0, eb = eps[i - 1], eps[i], eps[i + 1]; T = eb["t"] - ea["t"]
            if T > 3.0 or not ok[i - 1] or not ok[i]: continue
            for s in set(ok[i - 1]) & set(ok[i]):
                if s not in e0["sats"]: continue
                x = e0["x"]; rate_geo = (np.linalg.norm(eb["sats"][s]["sp"] - x) - np.linalg.norm(ea["sats"][s]["sp"] - x)) / T
                rate_obs = (eb["sats"][s]["yL"] - ea["sats"][s]["yL"]) / T
                g.add(f_dopp([Vk(i), Dk(i)], e0["sats"][s]["u"], rate_geo - rate_obs, huber(0.05))); nf["Doppler"] += 1
    p = gtsam.LevenbergMarquardtParams(); p.setMaxIterations(30); p.setRelativeErrorTol(1e-5)
    if syss:                                                                # shared ISB keys eliminated last
        p.setOrdering(gtsam.Ordering.ColamdConstrainedLastNonlinearFactorGraph(g, [Ik(c) for c in syss]))
    log(f"  graph {'FULL' if full else 'PR'} : {dict(nf)}, {g.size()} factors, error0 {g.error(init):.3g}")
    opt = gtsam.LevenbergMarquardtOptimizer(g, init, p); res = opt.optimize(); log(f"  {opt.iterations()} iterations")
    log(f"  error final {g.error(res):.3g}")
    return {eps[i]["t"]: O + res.atVector(Xk(i)) for i in range(n)}


# ---------------------------------------------------------------- statistics
def stats(err):
    """err: Nx3 ENU offsets (m)"""
    e = np.array(err); h = np.hypot(e[:, 0], e[:, 1]); v = np.abs(e[:, 2])
    return dict(n=len(e), rms_h=float(np.sqrt(np.mean(h ** 2))), rms_v=float(np.sqrt(np.mean(v ** 2))),
                p95_h=float(np.percentile(h, 95)), p95_v=float(np.percentile(v, 95)),
                bias_e=float(e[:, 0].mean()), bias_n=float(e[:, 1].mean()), bias_u=float(e[:, 2].mean()),
                std_e=float(e[:, 0].std()), std_n=float(e[:, 1].std()), std_u=float(e[:, 2].std()))


def read_rtklib(fn):
    out = {}
    for l in open(fn):
        if l.startswith("%") or not l.strip(): continue
        p = l.split(); hms = p[1].split(":")
        out[round(int(hms[0]) * 3600 + int(hms[1]) * 60 + float(hms[2]))] = np.array(p[2:5], float)
    return out


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(a) != 3: sys.exit(__doc__)
    ddir, odir, rtk_fn = a
    tag = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else os.path.basename(os.path.normpath(ddir))
    for f in ("rover.obs", "rover.nav", "pos_xyz.txt"):
        if not os.path.exists(os.path.join(ddir, f)): sys.exit(f"missing {f} in {ddir}")
    hpos, obs, day = parse_obs(os.path.join(ddir, "rover.obs")); eph = parse_nav(os.path.join(ddir, "rover.nav"))
    mx = int(os.environ.get("FGO_MAXEP", "0"))                  # debug: use only the first MAXEP epochs
    if mx: obs = {t: obs[t] for t in sorted(obs)[:mx]}
    ref = np.array(open(os.path.join(ddir, "pos_xyz.txt")).read().split()[:3], float)
    sow0 = ((day.weekday() + 1) % 7) * 86400.0
    R = enu_rot(*ecef2llh(ref)[:2])
    enu = lambda x: R @ (np.asarray(x) - ref)
    print(f"[{tag}] {len(obs)} epochs, eph {sorted(eph)}; header-pos offset from ref : {np.linalg.norm(hpos - ref):.1f} m")
    # privacy: the header position (used as start) is only an internal starting point
    eps = build_epochs(obs, eph, sow0, hpos)
    print(f"  {sum(len(e['sats']) for e in eps) / len(eps):.1f} satellites/epoch above {ELMASK:.0f} deg "
          f"(G {sum(s[0]=='G' for e in eps for s in e['sats'])/len(eps):.1f}, E {sum(s[0]=='E' for e in eps for s in e['sats'])/len(eps):.1f})")
    O = eps[0]["x"].copy()
    sols = {"PR": solve(eps, sow0, eph, False, O), "FULL": solve(eps, sow0, eph, True, O)}
    rtk = read_rtklib(rtk_fn)
    series = {"RTKLIB single": {t: enu(x) for t, x in rtk.items()}}
    for k, v in sols.items(): series[f"FGO {k}"] = {round(t): enu(x) for t, x in v.items()}
    common = sorted(set.intersection(*[set(s) for s in series.values()]))      # same epochs for every method
    skip = int(os.environ.get("FGO_SKIP", "0"))
    res = {}
    for k, s in series.items():
        res[k] = stats([s[t] for t in common[skip:]])
    os.makedirs(odir, exist_ok=True)
    with open(os.path.join(odir, f"errors_{tag}.csv"), "w") as f:         # ENU offsets only
        f.write("t_s," + ",".join(f"{k.replace(' ', '_')}_{c}" for k in series for c in "ENU") + "\n")
        for t in common: f.write(f"{t}," + ",".join(f"{x:.3f}" for k in series for x in series[k][t]) + "\n")
    json.dump(dict(tag=tag, n_common=len(common), stats=res), open(os.path.join(odir, f"stats_{tag}.json"), "w"), indent=1)
    print(f"  {len(common)} common epochs (RTKLIB has {len(rtk)}, FGO {len(eps)})")
    print("  | méthode | RMS H (m) | RMS V (m) | 95% H (m) | 95% V (m) | biais E/N/U (m) |")
    for k, r in res.items():
        print(f"  | {k} | {r['rms_h']:.2f} | {r['rms_v']:.2f} | {r['p95_h']:.2f} | {r['p95_v']:.2f} | "
              f"{r['bias_e']:+.2f}/{r['bias_n']:+.2f}/{r['bias_u']:+.2f} |")
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
        t0 = common[0]
        for k, s in series.items():
            e = np.array([s[t] for t in common]); tt = (np.array(common) - t0) / 60
            ax[0].plot(tt, np.hypot(e[:, 0], e[:, 1]), lw=0.9, label=k); ax[1].plot(tt, e[:, 2], lw=0.9, label=k)
        ax[0].set_ylabel("erreur horizontale (m)"); ax[1].set_ylabel("erreur verticale (m)"); ax[1].set_xlabel("temps depuis le début (min)")
        ax[0].legend(); ax[0].grid(alpha=.3); ax[1].grid(alpha=.3); ax[0].set_title(f"Erreur vs référence pos_xyz.txt ({tag})")
        fig.tight_layout(); fig.savefig(os.path.join(odir, f"erreur_{tag}.png"), dpi=130)
    except ImportError:
        print("  matplotlib absent : pas de PNG")


if __name__ == "__main__":
    main()
