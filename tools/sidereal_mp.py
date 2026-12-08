"""Répétabilité sidérale du multipath code (GPS) et correction SPP.

Un récepteur statique voit la même géométrie satellite-antenne-réflecteurs à chaque répétition
de l'orbite (GPS : ~86164-246 s, soit ~4 min plus tôt par jour). Le multipath code se répète
alors d'un jour à l'autre. Cet outil :
  scan   : liste les sessions .obs et les paires (jour A, jour B) qui se recouvrent après décalage sidéral
  mp     : observable MP1 par satellite (P1 - 4.0925 L1 + 3.0925 L2, sinon code-moins-porteuse filtré),
           corrélation jour A / jour B au décalage sidéral nominal et au décalage propre à l'orbite
  spp    : SPP moindres carrés brut/corrigé (correction = carte sidérale du jour A, ou carte
           azimut/élévation type MHGM, Remote Sensing 2020, 12:3045), RMS ENU vs référence
  grid   : carte az/el du jour A -> MP du jour B (sans recouvrement horaire)
  plot   : figure PNG (MP des deux jours superposés + corrélation par satellite)

Aucune coordonnée absolue n'est affichée ni écrite : seulement des décalages / erreurs ENU.
Position de référence : pos_xyz.txt du dossier de la session si présent, sinon APPROX POSITION
de l'en-tête (rover : approximation SPP à ~15 m, station ENSMM : position RTCM exacte).

usage:
  python3 -I tools/sidereal_mp.py scan  DATA_DIR
  python3 -I tools/sidereal_mp.py mp   A.obs A.nav B.obs B.nav [--elmin 15] [--cmc]
  python3 -I tools/sidereal_mp.py spp  A.obs A.nav B.obs B.nav [--elmin 10] [--iono none|if] [--rmin 0.5]
  python3 -I tools/sidereal_mp.py plot A.obs A.nav B.obs B.nav out.png
"""
import sys, os, math, glob, datetime, collections
import numpy as np
sys.path.insert(0, __file__.rsplit("/", 1)[0] if "/" in __file__ else ".")
from l2_ddfrac import parse_obs, parse_nav, geom, satpos, elev, C, LAM, MU, OMGE

F1, F2 = 1575.42e6, 1227.60e6
ALPHA = (F1 / F2) ** 2
K2 = 2.0 / (ALPHA - 1.0)              # 3.0925
SID = 86164.0905                        # jour sidéral (s)
NOM_SHIFT = 86400.0 - SID               # ~235.9 s par jour (décalage sidéral nominal)
L2KEYS = (("C2S", "L2S"), ("C2X", "L2X"), ("C2C", "L2C"), ("C2W", "L2W"))


# ---------------------------------------------------------------- lecture
def load(fn):
    """-> dict(day=datetime.date, sow0, hdr=position d'en-tête, R={t_abs_s: {sat: {code: val}}}, dir)"""
    hdr, R = parse_obs(fn)
    day = None
    for l in open(fn):
        if l.startswith(">"):
            p = l[1:].split(); day = datetime.date(int(p[0]), int(p[1]), int(p[2])); break
    if day is None: raise ValueError(f"{fn}: aucune époque")
    d0 = day.toordinal() * 86400.0
    R = {d0 + t: v for t, v in R.items()}
    sow0 = ((day.weekday() + 1) % 7) * 86400.0
    return dict(day=day, sow0=sow0, hdr=np.array(hdr) if hdr else None, R=R, dir=os.path.dirname(os.path.abspath(fn)),
                d0=d0, fn=fn)


def ref_pos(S):
    """position de référence (ECEF, jamais affichée) : pos_xyz.txt du dossier, sinon en-tête"""
    f = os.path.join(S["dir"], "pos_xyz.txt")
    if os.path.exists(f):
        for l in open(f):
            p = l.split()
            if len(p) >= 3:
                try: return np.array(list(map(float, p[:3]))), "pos_xyz"
                except ValueError: pass
    if S["hdr"] is not None and np.linalg.norm(S["hdr"]) > 1e6: return S["hdr"], "en-tête"
    raise ValueError(f"{S['fn']}: pas de position de référence")


def enu_mat(p):
    lat = math.atan2(p[2], math.hypot(p[0], p[1])); lon = math.atan2(p[1], p[0])
    return np.array([[-math.sin(lon), math.cos(lon), 0],
                     [-math.sin(lat) * math.cos(lon), -math.sin(lat) * math.sin(lon), math.cos(lat)],
                     [math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)]])


def pick(eph, sow0, t_sod):
    """éphéméride dont le toe est le plus proche (modulo semaine)"""
    return min(eph, key=lambda e: abs((sow0 + t_sod - e["toe"] + 302400) % 604800 - 302400)) if eph else None


def azel(rx, sp):
    E = enu_mat(rx) @ (np.array(sp) - rx)
    return math.degrees(math.atan2(E[0], E[1])) % 360, math.degrees(math.asin(E[2] / np.linalg.norm(E)))


# ---------------------------------------------------------------- observable MP
def mp_series(S, eph, rx, elmin=15.0, use_cmc=False, gap=10, minlen=120, glim=0.2):
    """-> {sat: dict(t, mp, az, el, arc)} : MP1 (ou CMC) sans moyenne d'arc, mètres.
    Les arcs sont coupés par trou > gap s ou saut de la combinaison géométrie-libre > glim m."""
    out = {}
    per = collections.defaultdict(list)
    for t in sorted(S["R"]):
        sod = t - S["d0"]
        for s, v in S["R"][t].items():
            if "C1C" not in v or "L1C" not in v: continue
            l2 = next((v[l] for c, l in L2KEYS if l in v), None)
            per[s].append((t, v["C1C"], v["L1C"] * LAM[1], None if l2 is None else l2 * LAM[2]))
    for s, rows in per.items():
        e = None
        T = np.array([r[0] for r in rows]); P = np.array([r[1] for r in rows]); L1 = np.array([r[2] for r in rows])
        have2 = all(r[3] is not None for r in rows)
        L2 = np.array([r[3] for r in rows]) if have2 else None
        eph_s = eph.get(s)
        if not eph_s: continue
        az = np.zeros(len(T)); el = np.zeros(len(T))
        for i, t in enumerate(T):
            sod = t - S["d0"]
            e = pick(eph_s, S["sow0"], sod)
            rho, dts, sp = geom(e, S["sow0"], tuple(rx), sod)
            az[i], el[i] = azel(rx, sp)
        if have2 and not use_cmc: raw = P - (1 + K2) * L1 + K2 * L2
        else: raw = P - L1   # CMC (inclut 2 x iono + biais, filtré ci-dessous)
        brk = np.r_[True, np.diff(T) > gap]
        if have2:
            gf = L1 - L2
            brk |= np.r_[False, np.abs(np.diff(gf)) > glim] & np.r_[False, np.diff(T) <= gap]
        arc = np.cumsum(brk) - 1
        mp = np.full(len(T), np.nan)
        for a in np.unique(arc):
            m = np.where(arc == a)[0]
            if T[m[-1]] - T[m[0]] < minlen: continue
            x = raw[m]
            if have2 and not use_cmc: mp[m] = x - x.mean()
            else:   # CMC : retire la tendance lente (moyenne glissante 300 s)
                k = 301
                if len(x) < k: mp[m] = x - x.mean(); continue
                ker = np.ones(k); num = np.convolve(x, ker, "same"); den = np.convolve(np.ones(len(x)), ker, "same")
                mp[m] = x - num / den
        ok = np.isfinite(mp) & (el >= elmin)
        if ok.sum() > 60: out[s] = dict(t=T[ok], mp=mp[ok], az=az[ok], el=el[ok], arc=arc[ok], raw=raw[ok])
    return out


def repeat_shift(ephA, S_A, ephB, S_B, tB, days):
    """décalage δ (s) tel que le satellite à tB-days*86400+δ (jour A) est à la même position ECEF
    qu'à tB (jour B). Recherche autour du décalage sidéral nominal, pas 0,5 s."""
    eB = pick(ephB, S_B["sow0"], tB - S_B["d0"])
    pB, _ = satpos(eB, tB - S_B["d0"], S_B["sow0"])
    best = (1e18, 0.0)
    for d in np.arange(days * (NOM_SHIFT - 90), days * (NOM_SHIFT + 90), 0.5):
        tA = tB - days * 86400.0 + d - S_A["d0"]
        eA = pick(ephA, S_A["sow0"], tA)
        pA, _ = satpos(eA, tA, S_A["sow0"])
        dist = math.dist(pA, pB)
        if dist < best[0]: best = (dist, d)
    return best[1], best[0]


def smooth(x, n):
    if n <= 1: return x
    k = np.ones(n); return np.convolve(x, k, "same") / np.convolve(np.ones(len(x)), k, "same")


def pearson(a, b):
    if len(a) < 30 or a.std() < 1e-9 or b.std() < 1e-9: return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def lookup(A, tq, tol=1.5):
    """valeurs MP de la série A aux instants tq (plus proche voisin, |dt|<tol), NaN sinon"""
    i = np.clip(np.searchsorted(A["t"], tq), 1, len(A["t"]) - 1)
    j = np.where(np.abs(A["t"][i - 1] - tq) < np.abs(A["t"][i] - tq), i - 1, i)
    v = A["mp"][j].copy(); v[np.abs(A["t"][j] - tq) > tol] = np.nan
    return v


def correlate(MA, MB, ephA, ephB, SA, SB, smooth_n=15):
    """-> liste de dict par satellite avec r au décalage nominal, orbite, et contrôle (+300 s)"""
    days = round((SB["d0"] - SA["d0"]) / 86400.0)
    rows = []
    for s in sorted(set(MA) & set(MB)):
        B = MB[s]; A = MA[s]
        tmid = B["t"][len(B["t"]) // 2]
        try: dsat, dist = repeat_shift(ephA[s], SA, ephB[s], SB, tmid, days)
        except Exception: continue
        res = dict(sat=s, days=days, d_nom=days * NOM_SHIFT, d_orb=dsat, dist=dist)
        for name, d in (("nom", days * NOM_SHIFT), ("orb", dsat), ("ctl", dsat + 300.0)):
            va = lookup(A, B["t"] - days * 86400.0 + d)
            m = np.isfinite(va)
            res["n_" + name] = int(m.sum())
            if m.sum() < 60: res["r_" + name] = res["rs_" + name] = float("nan"); continue
            a, b = va[m], B["mp"][m]
            res["r_" + name] = pearson(a, b)
            res["rs_" + name] = pearson(smooth(a, smooth_n), smooth(b, smooth_n))
        res["sd_B"] = float(np.nanstd(B["mp"]))
        rows.append(res)
    return rows


# ---------------------------------------------------------------- corrections
def grid_map(M, daz=5.0, delt=3.0):
    """carte azimut/élévation (MHGM simplifié) : moyenne du MP par cellule, tous satellites confondus"""
    acc = collections.defaultdict(list)
    for s, d in M.items():
        for az, el, v in zip(d["az"], d["el"], d["mp"]):
            acc[(int(az // daz), int(el // delt))].append(v)
    return {k: (np.mean(v), len(v)) for k, v in acc.items() if len(v) >= 5}


def grid_pred(G, az, el, daz=5.0, delt=3.0):
    return np.array([G.get((int(a // daz), int(e // delt)), (np.nan, 0))[0] for a, e in zip(az, el)])


# ---------------------------------------------------------------- SPP
def spp(S, eph, rx0, corr=None, elmin=10.0, iono="none", tmin=None, tmax=None):
    """SPP moindres carrés par époque sur C1C (ou C1C/C2 sans iono). corr(sat,t,az,el)->m à retrancher.
    -> (t[], ENU erreurs [n,3] vs rx0)"""
    E = enu_mat(rx0); T = []; ERR = []
    x = np.r_[rx0, 0.0]
    for t in sorted(S["R"]):
        if (tmin and t < tmin) or (tmax and t > tmax): continue
        sod = t - S["d0"]; rows = []
        for s, v in S["R"][t].items():
            if "C1C" not in v or not eph.get(s): continue
            P = v["C1C"]
            if iono == "if":
                c2 = next((v[c] for c, l in L2KEYS if c in v), None)
                if c2 is None: continue
                g = ALPHA; P = (g * P - c2) / (g - 1)
            e = pick(eph[s], S["sow0"], sod)
            rho, dts, sp = geom(e, S["sow0"], tuple(rx0), sod - 0.0)
            az, el = azel(rx0, sp)
            if el < elmin: continue
            if corr is not None:
                c = corr(s, t, az, el)
                if c is None or not np.isfinite(c): c = 0.0
                P = P - c
            P = P + C * dts - 2.3 / math.sin(math.radians(max(el, 5)))   # horloge sat + troposphère
            rows.append((np.array(sp), P, el))
        if len(rows) < 6: continue
        xx = np.r_[rx0, 0.0]
        for _ in range(6):
            A = []; y = []; w = []
            for sp, P, el in rows:
                r = np.linalg.norm(sp - xx[:3])
                A.append(np.r_[-(sp - xx[:3]) / r, 1.0]); y.append(P - r - xx[3]); w.append(math.sin(math.radians(el)) ** 2)
            A = np.array(A); W = np.sqrt(w)
            dx, *_ = np.linalg.lstsq(A * W[:, None], np.array(y) * W, rcond=None)
            xx = xx + dx
            if np.linalg.norm(dx[:3]) < 1e-3: break
        T.append(t); ERR.append(E @ (xx[:3] - rx0))
    return np.array(T), np.array(ERR)


def rms_report(label, ERR):
    if len(ERR) == 0: return f"{label}: aucune solution"
    h = np.hypot(ERR[:, 0], ERR[:, 1]); u = ERR[:, 2]
    sd = ERR.std(axis=0)
    return (f"{label:<34} n={len(ERR):4d}  RMS H {np.sqrt((h**2).mean()):6.2f} m  RMS V {np.sqrt((u**2).mean()):6.2f} m   "
            f"| écart-type E {sd[0]:5.2f} N {sd[1]:5.2f} U {sd[2]:5.2f} m")


# ---------------------------------------------------------------- commandes
def cmd_scan(d):
    fs = sorted(glob.glob(os.path.join(d, "**", "*.obs"), recursive=True))
    S = []
    for f in fs:
        if os.path.getsize(f) < 100000: continue
        try: s = load(f)
        except Exception: continue
        ts = sorted(s["R"]);
        if not any("C1C" in v and "L1C" in v for v in s["R"][ts[len(ts) // 2]].values()): continue
        try: p, src = ref_pos(s)
        except ValueError: p, src = None, "?"
        l2 = any(l in v for v in s["R"][ts[len(ts) // 2]].values() for c, l in L2KEYS)
        S.append(dict(f=os.path.relpath(f, d), s=s, t0=ts[0], t1=ts[-1], p=p, src=src, l2=l2))
    print(f"{len(S)} fichiers .obs GPS (C1C+L1C)")
    for x in S:
        t0 = datetime.datetime.utcfromtimestamp(x['t0'] - 719163 * 86400).strftime("%m-%d %H:%M:%S") if False else None
        a = x["s"]["day"].isoformat() + " " + _hms(x["t0"] - x["s"]["d0"]) + "-" + _hms(x["t1"] - x["s"]["d0"])
        print(f"  {x['f']:<48} {a}  L2={'oui' if x['l2'] else 'non'}  pos={x['src']}")
    print("\nPaires (A jour N, B jour N+k) avec recouvrement sidéral >= 60 s, même emplacement < 40 m :")
    n = 0
    for a in S:
        for b in S:
            k = round((b["s"]["d0"] - a["s"]["d0"]) / 86400.0)
            if k < 1 or k > 30 or a["p"] is None or b["p"] is None: continue
            dist = float(np.linalg.norm(a["p"] - b["p"]))
            lo = max(b["t0"], a["t0"] + k * 86400 - k * NOM_SHIFT); hi = min(b["t1"], a["t1"] + k * 86400 - k * NOM_SHIFT)
            gap = lo - hi
            if hi - lo >= 60 and dist < 40:
                n += 1
                print(f"  {a['f']} -> {b['f']}  k={k} j  recouvrement {hi-lo:5.0f} s  écart horizontal/3D {dist:5.1f} m"
                      f"  L2 {'oui' if a['l2'] and b['l2'] else 'non'}")
    if n == 0: print("  AUCUNE")
    print("\nSessions rover au même emplacement (pos_xyz.txt, écart <2 m) mais SANS recouvrement sidéral : écart minimal d'heure")
    for a in S:
        for b in S:
            k = round((b["s"]["d0"] - a["s"]["d0"]) / 86400.0)
            if k < 1 or k > 30 or a["src"] != "pos_xyz" or b["src"] != "pos_xyz": continue
            if np.linalg.norm(a["p"] - b["p"]) > 2: continue
            lo = max(b["t0"], a["t0"] + k * 86400 - k * NOM_SHIFT); hi = min(b["t1"], a["t1"] + k * 86400 - k * NOM_SHIFT)
            if hi - lo < 60:
                print(f"  {a['f']} -> {b['f']}  k={k}  trou entre les fenêtres : {max(lo-hi,0)/60:.0f} min")


def _hms(s): return f"{int(s//3600):02d}:{int(s%3600//60):02d}:{int(s%60):02d}"


def setup(argv):
    fa, na, fb, nb = argv[:4]
    SA, SB = load(fa), load(fb)
    eA, eB = parse_nav(na), parse_nav(nb)
    rxA, _ = ref_pos(SA); rxB, _ = ref_pos(SB)
    return SA, SB, eA, eB, rxA, rxB


def opt(argv, name, default, cast=float):
    return cast(argv[argv.index(name) + 1]) if name in argv else default


def cmd_mp(argv):
    SA, SB, eA, eB, rxA, rxB = setup(argv)
    elmin = opt(argv, "--elmin", 15.0); cmc = "--cmc" in argv
    MA = mp_series(SA, eA, rxA, elmin, cmc); MB = mp_series(SB, eB, rxB, elmin, cmc)
    print(f"A {SA['day']} : {len(MA)} sat MP ; B {SB['day']} : {len(MB)} sat MP ; écart de position A-B {np.linalg.norm(rxA-rxB):.1f} m")
    rows = correlate(MA, MB, eA, eB, SA, SB)
    print_corr(rows)
    return rows


def print_corr(rows):
    print(f"{'sat':<4}{'k':>2} {'δ nom':>7} {'δ orbite':>9} {'dist':>7} {'n':>5} {'r brut':>7} {'r lissé15s':>10} {'r liss.nom':>10} {'ctl(+300s)':>11} {'σ MP B':>7}")
    for r in rows:
        print(f"{r['sat']:<4}{r['days']:>2} {r['d_nom']:7.1f} {r['d_orb']:9.1f} {r['dist']:6.0f}m {r['n_orb']:5d} {r['r_orb']:7.2f} {r['rs_orb']:10.2f} {r['rs_nom']:10.2f} {r['rs_ctl']:11.2f} {r['sd_B']:7.2f}")
    v = [r["rs_orb"] for r in rows if np.isfinite(r["rs_orb"])]
    if v: print(f"médiane r lissé (décalage orbite) : {np.median(v):.2f}  sur {len(v)} satellites ; >0.5 : {sum(x>0.5 for x in v)}")


def cmd_spp(argv):
    SA, SB, eA, eB, rxA, rxB = setup(argv)
    elmin = opt(argv, "--elmin", 10.0); iono = opt(argv, "--iono", "none", str); rmin = opt(argv, "--rmin", 0.5)
    MA = mp_series(SA, eA, rxA, elmin); MB = mp_series(SB, eB, rxB, elmin)
    rows = correlate(MA, MB, eA, eB, SA, SB)
    print_corr(rows)
    days = rows[0]["days"] if rows else round((SB["d0"] - SA["d0"]) / 86400.0)
    dmap = {r["sat"]: r["d_orb"] for r in rows}; good = {r["sat"] for r in rows if r["rs_orb"] > rmin}
    print(f"\nsatellites corrigés (r lissé > {rmin}) : {sorted(good) or 'aucun'}")
    cache = {s: MA[s] for s in MA}
    # fenêtre de recouvrement (B) pour comparer à armes égales
    shift = days * 86400 - days * NOM_SHIFT
    tmin = max(min(SB["R"]), min(SA["R"]) + shift - 5)
    tmax = min(max(SB["R"]), max(SA["R"]) + shift + 5)
    print(f"fenêtre de recouvrement B : {_hms(tmin-SB['d0'])}-{_hms(tmax-SB['d0'])}  ({tmax-tmin:.0f} s)")
    def c_sid(s, t, az, el):
        if s not in good: return 0.0
        v = lookup(cache[s], np.array([t - days * 86400.0 + dmap[s]]))[0]
        return v
    G = grid_map(MA)
    def c_grid(s, t, az, el):
        v = grid_pred(G, [az], [el])[0]; return v
    out = {}
    for name, corr in (("brut (sans correction)", None), ("carte sidérale jour A", c_sid), ("carte az/el MHGM jour A", c_grid)):
        T, ERR = spp(SB, eB, rxB, corr, elmin, iono, tmin, tmax)
        out[name] = ERR; print(rms_report(name, ERR))
    return out


def cmd_grid(argv):
    """carte az/el du jour A prédit le MP du jour B (tout emplacement identique, sans recouvrement horaire requis)"""
    SA, SB, eA, eB, rxA, rxB = setup(argv)
    elmin = opt(argv, "--elmin", 15.0)
    MA = mp_series(SA, eA, rxA, elmin); MB = mp_series(SB, eB, rxB, elmin)
    G = grid_map(MA)
    b = np.concatenate([MB[s]["mp"] for s in MB]); az = np.concatenate([MB[s]["az"] for s in MB]); el = np.concatenate([MB[s]["el"] for s in MB])
    pr = grid_pred(G, az, el); m = np.isfinite(pr)
    sb = b[m].std() if m.sum() else float("nan")
    gain = 1 - np.var(b[m] - pr[m]) / np.var(b[m]) if m.sum() > 30 else float("nan")
    r = pearson(pr[m], b[m]) if m.sum() > 30 else float("nan")
    print(f"A {SA['day']} -> B {SB['day']} : couverture {100*m.mean():.0f} % ({m.sum()} / {len(b)} échantillons), "
          f"σ MP B {sb:.2f} m, r={r:.2f}, variance expliquée {100*gain:.0f} %")
    return m.mean(), r, gain


def cmd_plot(argv):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    SA, SB, eA, eB, rxA, rxB = setup(argv[:4])
    png = argv[4]
    MA = mp_series(SA, eA, rxA, 15.0); MB = mp_series(SB, eB, rxB, 15.0)
    rows = correlate(MA, MB, eA, eB, SA, SB)
    days = rows[0]["days"]
    best = sorted([r for r in rows if np.isfinite(r["rs_orb"])], key=lambda r: -r["n_orb"])[:4]
    fig, ax = plt.subplots(2, 3, figsize=(15, 8)); ax = ax.ravel()
    for i, r in enumerate(best):
        s = r["sat"]; B = MB[s]; a = ax[i]
        a.plot((B["t"] - SB["d0"]) / 3600, B["mp"], lw=.6, color="C0", label=f"jour B {SB['day']}")
        A = MA[s]; a.plot((A["t"] + days * 86400.0 - r["d_orb"] - SB["d0"]) / 3600, A["mp"], lw=.6, color="C1", alpha=.8, label=f"jour A {SA['day']} (décalé {r['d_orb']:.0f} s)")
        a.set_xlim((B["t"][0] - SB["d0"]) / 3600, (B["t"][-1] - SB["d0"]) / 3600)
        a.set_title(f"{s}  r={r['r_orb']:.2f}  r lissé={r['rs_orb']:.2f}"); a.set_xlabel("heure du jour B (h)"); a.set_ylabel("MP (m)"); a.legend(fontsize=7)
    a = ax[4]; v = [(r["sat"], r["rs_orb"], r["rs_ctl"]) for r in rows if np.isfinite(r["rs_orb"])]
    if v:
        x = np.arange(len(v)); a.bar(x - .2, [q[1] for q in v], .4, label="décalage orbite"); a.bar(x + .2, [np.nan_to_num(q[2]) for q in v], .4, label="contrôle +300 s")
        a.set_xticks(x); a.set_xticklabels([q[0] for q in v], rotation=90, fontsize=7); a.axhline(.5, color="k", ls=":"); a.set_ylabel("corrélation lissée 15 s"); a.legend(fontsize=7)
    a = ax[5]
    for s in MB: a.scatter(MB[s]["az"], MB[s]["el"], c=MB[s]["mp"], s=2, cmap="coolwarm", vmin=-2, vmax=2)
    a.set_xlabel("azimut (deg)"); a.set_ylabel("élévation (deg)"); a.set_title("MP jour B dans le ciel (m)")
    fig.tight_layout(); fig.savefig(png, dpi=110); print("écrit", png)


def main():
    if len(sys.argv) < 3: print(__doc__); sys.exit(1)
    c, a = sys.argv[1], sys.argv[2:]
    {"scan": lambda: cmd_scan(a[0]), "mp": lambda: cmd_mp(a), "spp": lambda: cmd_spp(a), "plot": lambda: cmd_plot(a), "grid": lambda: cmd_grid(a)}[c]()


if __name__ == "__main__":
    main()
