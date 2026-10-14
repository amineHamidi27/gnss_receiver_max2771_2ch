#!/usr/bin/env python3
"""Controle de la phase de porteuse du recepteur par double difference avec une base, la position du
recepteur etant connue au cm (fix RTK independant, ici Galileo seul).
Pour chaque satellite s et une reference r du meme systeme :
    DD = [(L_rov^s - L_base^s) - (L_rov^r - L_base^r)] - [(rho_rov^s - rho_base^s) - (rho_rov^r - rho_base^r)] / lambda
Horloges, orbite (ligne de base courte), ionosphere et troposphere s'annulent : DD = entier + bruit (~0.02 cyc)
si la phase est saine. Un saut d'un demi-cycle (boucle de Costas) apparait comme un pas de 0.5.

Usage : python3 dd_phase_check.py rover.obs base.obs nav.rnx "X Y Z rover (m)" [G|E|C]
"""
import sys, math, numpy as np, collections
C = 299792458.0; MU = {'G': 3.986005e14, 'E': 3.986004418e14, 'C': 3.986004418e14}; OE = 7.2921151467e-5
FREQ = {'G': 1575.42e6, 'E': 1575.42e6, 'C': 1561.098e6}
CODES = {'G': ('C1C', 'L1C'), 'E': ('C1C', 'L1C', 'C1X', 'L1X'), 'C': ('C2I', 'L2I')}

def read_obs(f):
    types, data, hdr, ep, apx = {}, {}, True, None, None
    for l in open(f):
        if hdr:
            if 'SYS / # / OBS TYPES' in l and l[0] != ' ': cur = l[0]; types[cur] = []
            if 'SYS / # / OBS TYPES' in l: types[cur] += l[7:60].split()
            if 'APPROX POSITION XYZ' in l: apx = np.array([float(v) for v in l[:42].split()])
            if 'END OF HEADER' in l: hdr = False
            continue
        if l.startswith('>'):
            p = l[2:].split(); ep = float(p[3]) * 3600 + float(p[4]) * 60 + float(p[5]); data[round(ep, 1)] = {}
        elif ep is not None and l[0] in types:
            T = types[l[0]]; d = {}
            for j, t in enumerate(T):
                v = l[3 + 16 * j:3 + 16 * j + 14].strip()
                if v: d[t] = float(v)
            data[round(ep, 1)][l[:3]] = d
    return data, apx

def read_nav(f):
    """Ephemerides kepleriennes GPS / Galileo / BeiDou (RINEX 3), la plus recente par satellite."""
    L = open(f).read().splitlines(); i = [k for k, l in enumerate(L) if 'END OF HEADER' in l][0] + 1; eph = {}
    num = lambda s: float(s.replace('D', 'E')) if s.strip() else 0.0
    while i < len(L):
        s = L[i][:1]
        if s in 'GEC':
            r = L[i:i + 8]; v = [num(r[0][23 + 19 * k:23 + 19 * (k + 1)]) for k in range(3)]
            for line in r[1:]: v += [num(line[4 + 19 * k:4 + 19 * (k + 1)]) for k in range(4)]
            hh, mm, ss = int(r[0][15:17]), int(r[0][18:20]), int(r[0][21:23])
            eph[r[0][:3]] = dict(af0=v[0], af1=v[1], crs=v[4], dn=v[5], m0=v[6], cuc=v[7], e=v[8], cus=v[9],
                                 sqa=v[10], toe=v[11], cic=v[12], om0=v[13], cis=v[14], i0=v[15], crc=v[16],
                                 w=v[17], omd=v[18], idot=v[19], toc_sod=hh * 3600 + mm * 60 + ss)
            i += 8
        elif s == 'R': i += 4
        else: i += 1
    return eph

def satpos(e, sys_, t_sod):
    """Position ECEF au temps d'emission t (secondes du jour, meme jour que toe). BeiDou : GEO non traites."""
    toe_sod = e['toe'] % 86400 - (14 if sys_ == 'C' else 0)   # BDT = GPST - 14 s
    tk = t_sod - toe_sod
    if tk > 43200: tk -= 86400
    if tk < -43200: tk += 86400
    A = e['sqa'] ** 2; n = math.sqrt(MU[sys_] / A ** 3) + e['dn']; M = e['m0'] + n * tk; E = M
    for _ in range(12): E = M + e['e'] * math.sin(E)
    nu = math.atan2(math.sqrt(1 - e['e'] ** 2) * math.sin(E), math.cos(E) - e['e']); ph = nu + e['w']
    u = ph + e['cus'] * math.sin(2 * ph) + e['cuc'] * math.cos(2 * ph)
    r = A * (1 - e['e'] * math.cos(E)) + e['crs'] * math.sin(2 * ph) + e['crc'] * math.cos(2 * ph)
    i = e['i0'] + e['idot'] * tk + e['cis'] * math.sin(2 * ph) + e['cic'] * math.cos(2 * ph)
    om = e['om0'] + (e['omd'] - OE) * tk - OE * (e['toe'] % 604800)
    x, y = r * math.cos(u), r * math.sin(u)
    return np.array([x * math.cos(om) - y * math.cos(i) * math.sin(om), x * math.sin(om) + y * math.cos(i) * math.cos(om), y * math.sin(i)])

def rho(rx, e, sys_, t):
    tau = 0.075
    for _ in range(3):
        p = satpos(e, sys_, t - tau); th = OE * tau
        p = np.array([p[0] * math.cos(th) + p[1] * math.sin(th), -p[0] * math.sin(th) + p[1] * math.cos(th), p[2]])
        tau = np.linalg.norm(p - rx) / C
    return np.linalg.norm(p - rx), p

rov, _ = read_obs(sys.argv[1]); base, bpos = read_obs(sys.argv[2]); eph = read_nav(sys.argv[3])
rpos = np.array([float(v) for v in sys.argv[4].split()]); SYS = sys.argv[5] if len(sys.argv) > 5 else 'G'
lam = C / FREQ[SYS]; pairs = CODES[SYS]
def phase(d):
    for k in range(0, len(pairs), 2):
        if pairs[k + 1] in d and d[pairs[k + 1]] != 0: return d[pairs[k + 1]]
    return None
up = rpos / np.linalg.norm(rpos)
series = collections.defaultdict(list); ref = None
for t in sorted(set(rov) & set(base)):
    sd = {}
    for s in rov[t]:
        if s[0] != SYS or s not in base[t] or s not in eph: continue
        Lr, Lb = phase(rov[t][s]), phase(base[t][s])
        if Lr is None or Lb is None: continue
        dr, p = rho(rpos, eph[s], SYS, t); db, _ = rho(bpos, eph[s], SYS, t)
        el = math.degrees(math.asin(np.dot(p - rpos, up) / np.linalg.norm(p - rpos)))
        sd[s] = (Lr - Lb) - (dr - db) / lam, el
    if not sd: continue
    if ref not in sd: ref = max(sd, key=lambda s: sd[s][1])
    for s, (v, el) in sd.items():
        if s != ref: series[s].append((t, v - sd[ref][0], el))
print(f"systeme {SYS}, reference {ref} (la plus haute), lambda {lam:.4f} m")
for s, v in sorted(series.items()):
    v = np.array(v); dd = v[:, 1] - np.round(np.median(v[:, 1]))
    fr = dd - np.round(dd); steps = np.abs(np.diff(dd)); jumps = int(((steps > 0.35) & (steps < 0.65)).sum()); big = int((steps >= 0.65).sum())
    print(f"{s}  el {np.median(v[:,2]):4.0f}  n {len(v):4d}  partie fractionnaire mediane {np.median(fr):+.2f} cyc  bruit {np.std(np.diff(dd)):.3f} cyc/s"
          f"  sauts ~0.5 cyc : {jumps:3d}   sauts >= 1 cyc : {big:3d}   derive {dd[-1]-dd[0]:+.2f} cyc")
