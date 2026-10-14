#!/usr/bin/env python3
"""Cours 5, etape 5 avec NOTRE chaine : position GPS L1 C/A a partir de notre poursuite et de notre
message de navigation (sorties de poursuite_un_prn.m, data/acq_261012/maison/G*.mat).

1. Bits de navigation (signe de I sur 20 ms) et mots corriges de la polarite (D30*), parite IS-GPS-200.
2. Ephemerides : sous-trames 1, 2, 3 (IS-GPS-200, 20.3.3) -> orbite kepleriennne + corrections.
3. Temps d'emission de chaque periode de code : TOW du HOW (debut de la sous-trame suivante) - 6 s,
   + 1 ms par periode de code ; instant de reception = sortie de notre DLL (t, en s dans le fichier).
4. Pseudo-distances a des instants de reception communs (toutes les 1 s), position du satellite a
   l'instant d'emission (rotation de la Terre pendant la propagation), horloge du satellite
   (af0, af1, af2, relativite, TGD), moindres carres : x, y, z, horloge du recepteur.
Troposphere : Saastamoinen ; ionosphere : Klobuchar (page 18 de la sous-trame 4, sinon coefficients par defaut de RTKLIB).
Par defaut : lissage de Hatch 100 s + Klobuchar (meilleur resultat, voir --compare et pvt_variantes.txt).
Options testees dans --compare : poids en elevation, hauteur imposee, combinaison L1/L2 (l2cm_aide_l1.py).
Les coordonnees absolues ne sont pas affichees : positions en metres autour de leur moyenne.
"""
import os, sys, glob, math, numpy as np, scipy.io as sio, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt

C = 299792458.0; MU = 3.986005e14; OMEGA_E = 7.2921151467e-5; F_REL = -4.442807633e-10
here = os.path.dirname(os.path.abspath(__file__)); out = os.path.join(here, "..")
PAR = [[1,2,3,5,6,10,11,12,13,14,17,18,20,23], [2,3,4,6,7,11,12,13,14,15,18,19,21,24],
       [1,3,4,5,7,8,12,13,14,15,16,19,20,22], [2,4,5,6,8,9,13,14,15,16,17,20,21,23],
       [1,3,5,6,7,9,10,14,15,16,17,18,21,22,24], [3,5,6,8,9,10,11,13,15,19,22,23,24]]

def words_ok(b300, d30):
    """300 bits 0/1 d'une sous-trame (+ D29*, D30* du mot precedent) -> bits avec donnees corrigees, parite ok."""
    out = np.array(b300); ok = True; D29, D30 = d30
    for w in range(10):
        wd = b300[30*w:30*w+30].copy(); d = wd[:24] ^ D30
        st = [D29, D30, D29, D30, D30, D29]
        p = [(st[j] + d[np.array(PAR[j]) - 1].sum()) % 2 for j in range(6)]
        ok &= list(p) == list(wd[24:])
        out[30*w:30*w+24] = d; D29, D30 = wd[28], wd[29]
    return out, ok

def u(b, s, n): return int("".join(str(x) for x in b[s-1:s-1+n]), 2)        # bits s..s+n-1 (1-based)
def sg(b, s, n): v = u(b, s, n); return v - (1 << n) if v >= 1 << (n-1) else v
def u2(b, s1, n1, s2, n2): return (u(b, s1, n1) << n2) | u(b, s2, n2)
def s2(b, s1, n1, s2_, n2): v = u2(b, s1, n1, s2_, n2); n = n1 + n2; return v - (1 << n) if v >= 1 << (n-1) else v

def ephemeris(sf):
    """sf : dict id -> 300 bits corriges. Renvoie les parametres (unites SI, angles en rad)."""
    b1, b2, b3 = sf[1], sf[2], sf[3]; pi = math.pi
    e = dict(week=u(b1, 61, 10), tgd=sg(b1, 197, 8) * 2**-31, toc=u(b1, 219, 16) * 16,
             af2=sg(b1, 241, 8) * 2**-55, af1=sg(b1, 249, 16) * 2**-43, af0=sg(b1, 271, 22) * 2**-31,
             iode2=u(b2, 61, 8), crs=sg(b2, 69, 16) * 2**-5, dn=sg(b2, 91, 16) * 2**-43 * pi,
             m0=s2(b2, 107, 8, 121, 24) * 2**-31 * pi, cuc=sg(b2, 151, 16) * 2**-29,
             e=u2(b2, 167, 8, 181, 24) * 2**-33, cus=sg(b2, 211, 16) * 2**-29,
             sqrta=u2(b2, 227, 8, 241, 24) * 2**-19, toe=u(b2, 271, 16) * 16,
             cic=sg(b3, 61, 16) * 2**-29, om0=s2(b3, 77, 8, 91, 24) * 2**-31 * pi, cis=sg(b3, 121, 16) * 2**-29,
             i0=s2(b3, 137, 8, 151, 24) * 2**-31 * pi, crc=sg(b3, 181, 16) * 2**-5,
             w=s2(b3, 197, 8, 211, 24) * 2**-31 * pi, omd=sg(b3, 241, 24) * 2**-43 * pi,
             iode3=u(b3, 271, 8), idot=sg(b3, 279, 14) * 2**-43 * pi)
    return e

def wrap(t): return t - 604800 if t > 302400 else (t + 604800 if t < -302400 else t)

def satpos(e, t):
    """Position ECEF (m) et correction d'horloge (s) du satellite a l'instant d'emission t (s de semaine GPS)."""
    A = e["sqrta"]**2; n = math.sqrt(MU / A**3) + e["dn"]; tk = wrap(t - e["toe"])
    M = e["m0"] + n * tk; E = M
    for _ in range(10): E = M + e["e"] * math.sin(E)
    nu = math.atan2(math.sqrt(1 - e["e"]**2) * math.sin(E), math.cos(E) - e["e"])
    ph = nu + e["w"]
    du = e["cus"] * math.sin(2*ph) + e["cuc"] * math.cos(2*ph)
    dr = e["crs"] * math.sin(2*ph) + e["crc"] * math.cos(2*ph)
    di = e["cis"] * math.sin(2*ph) + e["cic"] * math.cos(2*ph)
    uu = ph + du; r = A * (1 - e["e"] * math.cos(E)) + dr; i = e["i0"] + e["idot"] * tk + di
    om = e["om0"] + (e["omd"] - OMEGA_E) * tk - OMEGA_E * e["toe"]
    x, y = r * math.cos(uu), r * math.sin(uu)
    pos = np.array([x * math.cos(om) - y * math.cos(i) * math.sin(om), x * math.sin(om) + y * math.cos(i) * math.cos(om), y * math.sin(i)])
    tc = wrap(t - e["toc"])
    dt = e["af0"] + e["af1"] * tc + e["af2"] * tc**2 + F_REL * e["e"] * e["sqrta"] * math.sin(E) - e["tgd"]
    return pos, dt

def tropo(el, h):
    """Retard troposphérique (m), Saastamoinen en atmosphere standard, fonction d'obliquite 1/sin(el)."""
    if el <= 0: return 0.0
    P = 1013.25 * (1 - 2.2557e-5 * h) ** 5.2568; T = 15 - 6.5e-3 * h + 273.16; e = 6.108 * 0.7 * math.exp((17.15 * T - 4684) / (T - 38.45))
    z = math.pi / 2 - el
    return 0.002277 / math.cos(z) * (P + (1255 / T + 0.05) * e - math.tan(z) ** 2)

def klobuchar(io, lat, lon, az, el, t):
    """Retard ionospherique L1 (m), modele de Klobuchar (IS-GPS-200, 20.3.3.5.2.5)."""
    a, b = io[:4], io[4:]; E = el / math.pi; psi = 0.0137 / (E + 0.11) - 0.022
    phi = lat / math.pi + psi * math.cos(az); phi = max(-0.416, min(0.416, phi))
    lam = lon / math.pi + psi * math.sin(az) / math.cos(phi * math.pi); phm = phi + 0.064 * math.cos((lam - 1.617) * math.pi)
    tt = (4.32e4 * lam + t) % 86400; F = 1 + 16 * (0.53 - E) ** 3
    AMP = max(0, sum(a[i] * phm**i for i in range(4))); PER = max(72000, sum(b[i] * phm**i for i in range(4)))
    x = 2 * math.pi * (tt - 50400) / PER
    return C * F * (5e-9 + (AMP * (1 - x*x/2 + x**4/24) if abs(x) < 1.57 else 0))

def ecef2lla(p):
    a, f = 6378137.0, 1 / 298.257223563; e2 = f * (2 - f); lon = math.atan2(p[1], p[0]); r = math.hypot(p[0], p[1])
    lat = math.atan2(p[2], r * (1 - e2))
    for _ in range(6):
        N = a / math.sqrt(1 - e2 * math.sin(lat)**2); h = r / math.cos(lat) - N; lat = math.atan2(p[2], r * (1 - e2 * N / (N + h)))
    return lat, lon, h

def enu(lat, lon):
    sl, cl, so, co = math.sin(lat), math.cos(lat), math.sin(lon), math.cos(lon)
    return np.array([[-so, co, 0], [-sl*co, -sl*so, cl], [cl*co, cl*so, sl]])

# ---------------------------------------------------------------------------------------------
sats = {}
IONO = None
for f in sorted(glob.glob(os.path.join(here, "../../../../data/acq_261012/maison/G*.mat"))):
    s = sio.loadmat(f, squeeze_me=True)["S"]; s = {k: s[k].item() for k in s.dtype.names}
    I, t, off = s["I"], s["t"], int(s["bitoff"])
    k0 = 1000 + off; nb = (len(I) - k0) // 20
    bits = (np.sign(I[k0:k0 + 20*nb].reshape(nb, 20).sum(1)) > 0).astype(int)
    st = np.atleast_1d(s["sf_start"]).astype(int) - 1; tows = np.atleast_1d(s["sf_tow"]); ids = np.atleast_1d(s["sf_id"]).astype(int)
    if not len(st): continue
    inv = 0 if (bits[st[0]:st[0]+8] == [1,0,0,0,1,0,1,1]).all() else 1
    sf = {}
    for b0, tw, i in zip(st, tows, ids):
        if i in (1, 2, 3, 4) and b0 >= 2 and b0 + 300 <= len(bits):
            cb, ok = words_ok(bits[b0:b0+300] ^ inv, (bits[b0-2] ^ inv, bits[b0-1] ^ inv))
            if ok and i < 4: sf.setdefault(i, cb)
            if ok and i == 4 and u(cb, 63, 6) == 56:        # sous-trame 4 page 18 : ionosphere, UTC
                IONO = [sg(cb, 69, 8) * 2**-30, sg(cb, 77, 8) * 2**-27, sg(cb, 91, 8) * 2**-24, sg(cb, 99, 8) * 2**-24,
                        sg(cb, 107, 8) * 2**11, sg(cb, 121, 8) * 2**14, sg(cb, 129, 8) * 2**16, sg(cb, 137, 8) * 2**16]
    if not all(k in sf for k in (1, 2, 3)): print(f"G{int(s['prn']):02d} : ephemerides incompletes"); continue
    e = ephemeris(sf)
    if e["iode2"] != e["iode3"]: print(f"G{int(s['prn']):02d} : IODE 2/3 differents"); continue
    # temps d'emission du debut de chaque periode de code m (index dans I) : periode m commence a t[m-1]
    M0 = k0 + 20 * st[0]; tx0 = tows[0] - 6.0
    sats[int(s["prn"])] = dict(e=e, t=t, M0=M0, tx0=tx0, lock=s["lock"], I=I, Q=s["Q"], dop=s["dop"])
    print(f"G{int(s['prn']):02d} : ephemerides ok (semaine {e['week']} mod 1024, toe {e['toe']} s, IODE {e['iode2']})")

prns = sorted(sats)
if len(prns) < 4: sys.exit("moins de 4 satellites")
T = np.arange(5.0, min(s["t"][-2] for s in sats.values()) - 1, 1.0)   # instants de reception (s dans le fichier)
LAM = C / 1575.42e6
for s in sats.values():                                   # phase de porteuse cumulee (cycles) : integrale du Doppler du NCO
    dop = np.nan_to_num(s["dop"]); dt = np.diff(s["t"], append=s["t"][-1] + 1e-3)
    s["adr"] = np.concatenate(([0.0], np.cumsum(dop * dt)[:-1]))

ION_DEF = [0.1118e-07, -0.7451e-08, -0.5961e-07, 0.1192e-06, 0.1167e+06, -0.2294e+06, -0.1311e+06, 0.1049e+07]
# coefficients Klobuchar par defaut de RTKLIB (rtkcmn.c, ion_default, 2004/1/1), utilises par Pocket SDR sans page 18

GAM = (1575.42 / 1227.6) ** 2                             # (f1/f2)^2
L2B = {}
def load_l2(win=60):
    """Retard L2 - L1 b(t) (s) de l2cm_aide_l1.py, moyenne glissante centree sur win secondes (le bruit du code
    L1 et L2 y est divise par ~sqrt(win) ; l'ionosphere varie peu en 1 min). Epoques gardees : L2 > 30 dB-Hz, L1 verrouille."""
    for p in prns:
        f = os.path.join(here, f"../../../../data/acq_261012/maison/L2_G{p:02d}.npz")
        if not os.path.exists(f): continue
        d = np.load(f); good = (d["cn0"] > 30) & (d["lk"] > 0.6); Tq, bq = d["T"][good], d["b"][good]
        bs = np.array([np.mean(bq[np.abs(Tq - T0) <= win / 2]) for T0 in Tq])
        L2B[p] = (Tq, bs)

def solve(hatch=0, elev=False, h0=None, sig_h=2.0, sig0=5.0, iono_def=False, l2=False, l2win=60):
    """Moindres carres ponderes, une position par seconde.
    hatch : longueur max (s) du lissage de Hatch (code lisse par la porteuse), 0 = sans.
    elev  : poids en sin^2(el) en plus du C/N0.  h0 : hauteur ellipsoidale imposee (m), sig_h son ecart-type.
    iono_def : sans page 18, Klobuchar avec les coefficients par defaut de RTKLIB (comme Pocket SDR).
    l2       : combinaison L1/L2 sans ionosphere (P1 - c b / (gamma - 1)), horloge satellite sans TGD ; satellite sans L2 ecarte.
    Variance du code : sig0^2 x 10^((45 - C/N0)/10) [/ sin^2(el)]."""
    io = None if l2 else (IONO or (ION_DEF if iono_def else None))
    if l2 and L2B.get("win") != l2win: L2B.clear(); load_l2(l2win); L2B["win"] = l2win
    x = np.zeros(4); sols, resid, Tok, used = [], [], [], []
    K = None; sm = {}
    for Tr in T:
        txs, cn, adr = {}, {}, {}
        for p in prns:
            s = sats[p]; t = s["t"]
            m = int(np.searchsorted(t, Tr))                   # t[m-1] <= Tr < t[m]
            frac = (Tr - t[m-1]) / (t[m] - t[m-1])
            # qualite sur la seconde ecoulee : verrou de phase et C/N0 (moments, comme track_l1ca)
            lk = np.mean(s["lock"][max(0, m-1000):m]); Iw = s["I"][max(0, m-1000):m]; Qw = s["Q"][max(0, m-1000):m]
            cn0 = 10 * np.log10(np.mean(np.abs(Iw))**2 / (2 * np.var(Qw)) / 1e-3)
            if lk < 0.6 or cn0 < 33: sm.pop(p, None); continue   # poursuite pas verrouillee : mesure ecartee, lissage remis a zero
            txs[p] = s["tx0"] + (m - s["M0"]) * 1e-3 + frac * 1e-3
            cn[p] = cn0; adr[p] = s["adr"][m-1] + frac * (s["adr"][m] - s["adr"][m-1])
        if l2:                                            # ionosphere mesuree : seulement les satellites suivis aussi en L2
            for p in list(txs):
                Tq = L2B[p][0] if p in L2B else np.array([])  # (cle "win" : fenetre de lissage)
                if not len(Tq) or np.min(np.abs(Tq - Tr)) > 1.5: txs.pop(p); continue
                ibias = C * np.interp(Tr, *L2B[p]) / (GAM - 1)   # retard ionospherique L1 (+ ecart commun entre voies)
                txs[p] += ibias / C                             # P1 - I1 : comme si l'emission etait plus tard
        conv = np.linalg.norm(x[:3]) > 6e6
        if len(txs) < 4 and not (h0 is not None and conv and len(txs) >= 3): continue
        if K is None: K = max(txs.values()) + 0.068 - Tr   # instant de reception commun = Tr + K (meme decalage a chaque epoque)
        tref = Tr + K; rho = {}
        for p in txs:                                     # pseudo-distance brute (sans horloge satellite), lissage de Hatch
            r = C * (tref - txs[p]); n = 1
            if hatch and p in sm:
                rs, a0, n0 = sm[p]; n = min(n0 + 1, hatch)
                r = r / n + (n - 1) / n * (rs - LAM * (adr[p] - a0))   # derivee de la distance = -lambda x Doppler
            sm[p] = (r, adr[p], n); rho[p] = r
        ps_ = sorted(txs)
        for it in range(8):
            H, dy, W = [], [], []
            for p in ps_:
                e = sats[p]["e"]; tx = txs[p]
                pos, dts = satpos(e, tx)
                pos, dts = satpos(e, tx - dts)
                pr = rho[p] + C * (dts + (e["tgd"] if l2 else 0.0))
                tau = np.linalg.norm(pos - x[:3]) / C; th = OMEGA_E * tau
                R = np.array([[math.cos(th), math.sin(th), 0], [-math.sin(th), math.cos(th), 0], [0, 0, 1]])
                sp = R @ pos; rng = np.linalg.norm(sp - x[:3]); var = sig0**2 * 10 ** ((45 - cn[p]) / 10)
                if np.linalg.norm(x[:3]) > 6e6:                   # corrections atmospheriques une fois la position approchee
                    la_, lo_, h_ = ecef2lla(x[:3])
                    if -1000 < h_ < 10000:
                        v = enu(la_, lo_) @ (sp - x[:3]); el = math.asin(v[2] / rng); az = math.atan2(v[0], v[1])
                        rng += tropo(el, h_) + (klobuchar(io, la_, lo_, az, el, tref) if io else 0.0)
                        if elev: var /= max(math.sin(el), 0.1) ** 2
                H.append(np.r_[-(sp - x[:3]) / rng, 1.0]); dy.append(pr - (rng + x[3])); W.append(1 / var)
            if h0 is not None and np.linalg.norm(x[:3]) > 6e6:   # hauteur connue : une equation de plus
                la_, lo_, h_ = ecef2lla(x[:3])
                H.append(np.r_[enu(la_, lo_)[2], 0.0]); dy.append(h0 - h_); W.append(1 / sig_h**2)
            H = np.array(H); dy = np.array(dy); Wm = np.sqrt(np.array(W))
            dx = np.linalg.lstsq(H * Wm[:, None], dy * Wm, rcond=None)[0]; x = x + dx
            if np.linalg.norm(dx[:3]) < 1e-3: break
        if len(ps_) + (h0 is not None) < 4 or np.linalg.norm(x[:3]) < 6e6: continue
        sols.append(x.copy()); resid.append({p: dy[i] for i, p in enumerate(ps_)}); used.append(ps_); Tok.append(Tr)
    return np.array(sols), resid, Tok, used, H

if "--compare" in sys.argv:                               # comparaison des variantes avec Pocket SDR (PLL 20 Hz, masque 5 deg)
    a_, f_ = 6378137.0, 1 / 298.257223563; e2_ = f_ * (2 - f_)
    def lla2ecef(la, lo, hh):
        la, lo = math.radians(la), math.radians(lo); N = a_ / math.sqrt(1 - e2_ * math.sin(la)**2)
        return np.array([(N+hh)*math.cos(la)*math.cos(lo), (N+hh)*math.cos(la)*math.sin(lo), (N*(1-e2_)+hh)*math.sin(la)])
    PK = [l.split(",") for l in open(os.path.join(here, "../../3_poursuite_pocketsdr/pocket_trk_c_pll20_el5.log")) if l.startswith("$POS")]
    pk = np.array([lla2ecef(float(q[8]), float(q[9]), float(q[10])) for q in PK]).mean(0)
    la0, lo0, hpk = ecef2lla(pk); Rk = enu(la0, lo0)
    frtk = os.path.join(here, "../../../../data/acq_261012/rtk/rtk_p3.pos")   # RTK statique (base IGN BSCN), hors Git
    rtk = np.array([float(v) for v in [l for l in open(frtk) if not l.startswith("%")][-1].split()[2:5]]) if os.path.exists(frtk) else None
    base = solve()[0]; hself = ecef2lla(base[:, :3].mean(0))[2]
    V = [("actuel (C/N0, sans lissage)", {}), ("+ poids elevation", dict(elev=True)),
         ("+ Hatch 100 s", dict(hatch=100)), ("+ hauteur = notre moyenne", dict(h0=hself)),
         ("+ hauteur = Pocket SDR", dict(h0=hpk)), ("elevation + Hatch", dict(elev=True, hatch=100)),
         ("elevation + Hatch + hauteur Pocket", dict(elev=True, hatch=100, h0=hpk)),
         ("Hatch + hauteur RTK", dict(hatch=100, iono_def=True, h0=ecef2lla(rtk)[2] if rtk is not None else hpk)),
         ("+ iono Klobuchar defaut", dict(iono_def=True)), ("Hatch + iono", dict(hatch=100, iono_def=True)),
         ("Hatch + iono + elevation", dict(hatch=100, iono_def=True, elev=True)),
         ("L1/L2 sans ionosphere", dict(l2=True)), ("Hatch + L1/L2", dict(hatch=100, l2=True)),
         ("Hatch + L1/L2 (moyenne sur 4 min)", dict(hatch=100, l2=True, l2win=1000))]
    lines = ["variante                              N    disp E/N/U (m)        2D rms   moyenne - Pocket E/N/U (m)   2D" + ("    - RTK E/N/U (m)   2D" if rtk is not None else "")]
    for name, o in V:
        S = solve(**o)[0]; d = (Rk @ (S[:, :3] - S[:, :3].mean(0)).T).T; sd = d.std(0); off = Rk @ (S[:, :3].mean(0) - pk)
        lines.append(f"{name:36s} {len(S):3d}   {sd[0]:5.1f} {sd[1]:5.1f} {sd[2]:5.1f}   {math.hypot(sd[0], sd[1]):6.1f}    "
                     f"{off[0]:+6.1f} {off[1]:+6.1f} {off[2]:+6.1f}     {math.hypot(off[0], off[1]):5.1f}"
                     + (lambda q: f"   {q[0]:+6.1f} {q[1]:+6.1f} {q[2]:+6.1f}  {math.hypot(q[0], q[1]):5.1f}")(Rk @ (S[:, :3].mean(0) - rtk)) if rtk is not None else "")
    txt = "\n".join(lines) + "\n"; print(txt); open(os.path.join(out, "pvt_variantes.txt"), "w").write(txt); sys.exit()

sols, resid, Tok, used, H = solve(hatch=100, iono_def=True)
lat, lon, h = ecef2lla(sols[:, :3].mean(0)); Rm = enu(lat, lon)
d = (Rm @ (sols[:, :3] - sols[:, :3].mean(0)).T).T
Hd = np.array(H); G = np.linalg.inv(Hd.T @ Hd); Gl = Rm @ G[:3, :3] @ Rm.T
from collections import Counter
nused = Counter(len(u) for u in used); excl = Counter(p for u in used for p in prns if p not in u)
txt = (f"{len(sols)} positions (1/s) sur {len(T)} s, satellites {['G%02d' % p for p in prns]}\n"
       f"satellites par position : {dict(sorted(nused.items()))} ; secondes ou un satellite est ecarte (non verrouille) : "
       + ", ".join(f"G{p:02d} {n}" for p, n in sorted(excl.items())) + "\n"
       f"dispersion : est {d[:,0].std():.1f} m, nord {d[:,1].std():.1f} m, haut {d[:,2].std():.1f} m, 2D {math.hypot(d[:,0].std(), d[:,1].std()):.1f} m rms\n"
       f"residus de pseudo-distance (rms par satellite) : " + ", ".join(f"G{p:02d} {np.sqrt(np.mean([r[p]**2 for r in resid if p in r])):.1f} m" for p in prns if any(p in r for r in resid)) + "\n"
       f"HDOP {math.sqrt(Gl[0,0] + Gl[1,1]):.1f}  VDOP {math.sqrt(Gl[2,2]):.1f}  PDOP {math.sqrt(np.trace(G[:3,:3])):.1f}\n"
       f"hauteur ellipsoidale moyenne {h:.0f} m\n"
       f"corrections : troposphere Saastamoinen ; ionosphere Klobuchar {'avec les coefficients diffuses (sous-trame 4 page 18)' if IONO else 'avec les coefficients par defaut de RTKLIB (page 18 absente des 4 min)'} ; lissage de Hatch 100 s\n")
print(txt); open(os.path.join(out, "pvt_maison.txt"), "w").write(txt)
np.save(os.path.join(here, "../../../../data/acq_261012/maison/pvt_ecef.npy"), sols)   # coordonnees absolues : hors Git

fig, ax = plt.subplots(1, 2, figsize=(11, 5))
ax[0].plot(d[:, 0], d[:, 1], ".-", ms=3); ax[0].plot(0, 0, "r+", ms=14); ax[0].set_aspect("equal"); ax[0].grid(alpha=.3)
ax[0].set_xlabel("est (m)"); ax[0].set_ylabel("nord (m)")
ax[0].set_title(f"Notre chaine : {len(sols)} positions, 2D {math.hypot(d[:,0].std(), d[:,1].std()):.1f} m rms")
ax[1].plot(np.array(Tok), d[:, 2], ".-", ms=3); ax[1].grid(alpha=.3); ax[1].set_xlabel("temps (s)"); ax[1].set_ylabel("hauteur - moyenne (m)")
ax[1].set_title(f"hauteur : ecart-type {d[:,2].std():.1f} m")
fig.tight_layout(); fig.savefig(os.path.join(out, "positions_maison.png"), dpi=110)
