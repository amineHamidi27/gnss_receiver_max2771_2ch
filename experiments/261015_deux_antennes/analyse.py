"""Analyse de l'expérience deux antennes (2026-10-15) : C/N0, sauts de cycle, phase entre antennes,
TCXO, RTK contre ENSMM et ligne de base courte A-B.
Usage : python3 experiments/261015_deux_antennes/analyse.py   (après traitement.sh)
"""
import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
E = os.path.join(ROOT, os.environ.get("E", "data/exp_261015_2ant"))
FIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.environ.get("FIG", "figures"))
os.makedirs(FIG, exist_ok=True)
LAM_L1 = 299792458.0 / 1575.42e6


def read_rnx3(path):
    """RINEX 3 obs -> {sat: {code: (t[], val[], lli[])}} pour C1x, L1x, S1x."""
    types, data, t = {}, {}, None
    with open(path) as f:
        for line in f:
            if "SYS / # / OBS TYPES" in line:
                if line[0] != " ":
                    sysc, cur = line[0], line[7:58].split()
                    types[sysc] = cur
                else:
                    types[sysc] += line[7:58].split()
            if "END OF HEADER" in line:
                break
        for line in f:
            if line.startswith(">"):
                p = line[1:].split()
                h, m, s = int(p[3]), int(p[4]), float(p[5])
                t = h * 3600 + m * 60 + s
                continue
            sat = line[:3]
            obs = types.get(sat[0], [])
            for k, code in enumerate(obs):
                field = line[3 + 16 * k: 3 + 16 * k + 16]
                v = field[:14].strip()
                if not v or code[1] != "1":
                    continue
                lli = field[14:15].strip()
                d = data.setdefault(sat, {}).setdefault(code[0], ([], [], []))
                d[0].append(t); d[1].append(float(v)); d[2].append(int(lli) if lli else 0)
    return {s: {c: tuple(np.array(x) for x in v) for c, v in d.items()} for s, d in data.items()}


def read_pos(path):
    """Fichier .pos ECEF -> t, xyz (n,3), Q, ns, ratio."""
    rows = []
    for line in open(path):
        if line.startswith("%") or not line.strip():
            continue
        p = line.split()
        h, m, s = p[1].split(":")
        rows.append([int(h) * 3600 + int(m) * 60 + float(s)] + [float(x) for x in p[2:7]] + [float(p[-1])])
    a = np.array(rows)
    return a[:, 0], a[:, 1:4], a[:, 4].astype(int), a[:, 5].astype(int), a[:, 6]


def enu_rot(xyz):
    x, y, z = xyz
    lon = np.arctan2(y, x)
    lat = np.arctan2(z, np.hypot(x, y))
    return np.array([[-np.sin(lon), np.cos(lon), 0],
                     [-np.sin(lat) * np.cos(lon), -np.sin(lat) * np.sin(lon), np.cos(lat)],
                     [np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)]])


out = []
def say(s=""):
    print(s); out.append(s)


A = read_rnx3(os.path.join(E, "rover_A.obs"))
B = read_rnx3(os.path.join(E, "rover_B.obs"))
BASE = read_rnx3(os.path.join(E, "base.obs"))

# 1. C/N0 et continuité ------------------------------------------------------------------------
say("== 1. C/N0 moyen (dB-Hz) et poursuite de la phase")
say(f"{'sat':4} {'A':>5} {'B':>5} {'base':>5} {'B-A':>5} | {'epA':>4} {'epB':>4} {'slipA':>5} {'slipB':>5}")
sats = sorted(set(A) | set(B))
cn = []
for s in sats:
    sa = A.get(s, {}).get("S", ([], np.array([]), []))[1]
    sb = B.get(s, {}).get("S", ([], np.array([]), []))[1]
    sbase = BASE.get(s, {}).get("S", ([], np.array([]), []))[1]
    la = A.get(s, {}).get("L"); lb = B.get(s, {}).get("L")
    slip = lambda L: 0 if L is None else int(np.sum((L[2] & 1) > 0) + np.sum(np.diff(L[0]) > 1.5))
    ma = sa.mean() if len(sa) else np.nan; mb = sb.mean() if len(sb) else np.nan
    mbase = sbase.mean() if len(sbase) else np.nan
    cn.append((s, ma, mb, mbase))
    say(f"{s:4} {ma:5.1f} {mb:5.1f} {mbase:5.1f} {mb - ma:5.1f} | {0 if la is None else len(la[0]):4} "
        f"{0 if lb is None else len(lb[0]):4} {slip(la):5} {slip(lb):5}")
d = np.array([c[2] - c[1] for c in cn if np.isfinite(c[1]) and np.isfinite(c[2])])
say(f"B - A : moyenne {d.mean():+.2f} dB, écart-type {d.std():.2f} dB ({len(d)} satellites)")
dbase = np.array([c[1] - c[3] for c in cn if np.isfinite(c[1]) and np.isfinite(c[3])])
say(f"A - base ENSMM : moyenne {dbase.mean():+.2f} dB ({len(dbase)} satellites)")

fig, ax = plt.subplots(figsize=(9, 4))
idx = np.arange(len(cn))
ax.bar(idx - 0.27, [c[1] for c in cn], 0.27, label="Antenne A (CH1)")
ax.bar(idx, [c[2] for c in cn], 0.27, label="Antenne B (CH2)")
ax.bar(idx + 0.27, [c[3] for c in cn], 0.27, label="Base ENSMM")
ax.set_xticks(idx); ax.set_xticklabels([c[0] for c in cn], rotation=90)
ax.set_ylim(25, 55); ax.set_ylabel("C/N0 moyen (dB-Hz)"); ax.legend(); ax.grid(axis="y", alpha=.3)
ax.set_title("C/N0 L1 par satellite : antennes A et B (même carte) et base ENSMM")
fig.tight_layout(); fig.savefig(os.path.join(FIG, "cn0_A_B_base.png"), dpi=150)

# 2. Phase entre antennes (même TCXO) ----------------------------------------------------------
# SD = L_A - L_B (cycles) : horloges satellite et récepteur s'annulent, reste ambiguïté + écart de
# phase entre les LO de CH1 et CH2 (commun à tous les satellites) + géométrie (6 cm, lente) + bruit.
say("\n== 2. Différences simples de phase A - B (même horloge)")
arcs = {}
for s in sats:
    if "L" not in A.get(s, {}) or "L" not in B.get(s, {}):
        continue
    ta, la, lla = A[s]["L"]; tb, lb, llb = B[s]["L"]
    t, ia, ib = np.intersect1d(ta, tb, return_indices=True)
    if len(t) < 60:
        continue
    sd = la[ia] - lb[ib]
    br = np.where((np.diff(t) > 1.5) | (np.abs(np.diff(sd)) > 0.4))[0]   # coupure ou saut de cycle
    seg = np.split(np.arange(len(t)), br + 1)
    k = max(seg, key=len)
    if len(k) >= 60:
        arcs[s] = (t[k], sd[k] - np.round(sd[k][0]))
times = np.unique(np.concatenate([a[0] for a in arcs.values()])) if arcs else np.array([])
fig, ax = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
common = []
for s, (t, sd) in arcs.items():
    ax[0].plot((t - times[0]) / 60, sd - sd[0], lw=.8, label=s)
# composante commune (écart de phase entre LO CH1 et CH2) : moyenne des SD centrés à chaque époque
M = np.full((len(arcs), len(times)), np.nan)
for i, (t, sd) in enumerate(arcs.values()):
    M[i, np.searchsorted(times, t)] = sd - sd[0]
com = np.nanmedian(M, axis=0)
ok = np.sum(np.isfinite(M), axis=0) >= 3
ax[0].plot((times[ok] - times[0]) / 60, com[ok], "k", lw=2, label="commun")
ax[0].set_ylabel("SD A-B (cycles L1)"); ax[0].legend(ncol=6, fontsize=7); ax[0].grid(alpha=.3)
ax[0].set_title("Différences simples de phase entre antennes (même TCXO)")
res_all = []
for s, (t, sd) in arcs.items():
    i = np.searchsorted(times, t)
    r = (sd - sd[0]) - com[i]
    r = r[ok[i]]
    if len(r) < 60:
        continue
    r = r - np.polyval(np.polyfit(np.arange(len(r)), r, 2), np.arange(len(r)))
    res_all.append(r)
    ax[1].plot((t[ok[i]] - times[0]) / 60, r * LAM_L1 * 1000, lw=.6)
    say(f"{s}: {len(t):4d} époques, résidu (DD, tendance retirée) écart-type {r.std() * LAM_L1 * 1000:5.1f} mm")
ax[1].set_ylabel("résidu (mm)"); ax[1].set_xlabel("temps (min)"); ax[1].grid(alpha=.3)
fig.tight_layout(); fig.savefig(os.path.join(FIG, "phase_A_moins_B.png"), dpi=150)
if res_all:
    r = np.concatenate(res_all)
    say(f"Bruit de phase double différence A-B (tous satellites) : {r.std() * LAM_L1 * 1000:.1f} mm")
    dc = np.diff(com[ok])
    say(f"Composante commune (dérive LO CH1-CH2) : excursion {np.ptp(com[ok]):.2f} cycles, "
        f"pas à pas écart-type {dc.std():.3f} cycles")

# 3. TCXO : dérive d'horloge via les Doppler (moyenne des résidus Doppler) ------------------------
say("\n== 3. TCXO")
st = os.path.join(E, "A_single.pos.stat")
clk = []
if os.path.exists(st):
    for line in open(st):
        if line.startswith("$CLK"):
            p = line.split(",")
            clk.append((float(p[2]), float(p[5])))   # tow, biais GPS (ns)
if len(clk) > 10:
    c = np.array(clk)
    dt = np.diff(c[:, 0]); db = np.diff(c[:, 1])
    f = db[dt < 1.5] / dt[dt < 1.5]               # ns/s = ppb
    say(f"Dérive de l'horloge : {np.median(f):+.1f} ppb en moyenne ({np.median(f) * 1.57542:+.0f} Hz à L1), "
        f"fluctuation seconde à seconde écart-type {f.std():.1f} ppb ({f.std() * 1.57542:.1f} Hz à L1)")
    fig, ax = plt.subplots(figsize=(9, 3))
    ax.plot((c[1:, 0][dt < 1.5] - c[0, 0]) / 60, f * 1.57542, lw=.7)
    ax.set_xlabel("temps (min)"); ax.set_ylabel("écart de fréquence à L1 (Hz)"); ax.grid(alpha=.3)
    ax.set_title("Fréquence du TCXO vue par la solution de navigation (A, positions simples)")
    fig.tight_layout(); fig.savefig(os.path.join(FIG, "tcxo.png"), dpi=150)
else:
    say("pas de lignes $CLK dans le fichier stat")

# 4. RTK -----------------------------------------------------------------------------------------
say("\n== 4. RTK (L1, GPS + Galileo, statique, fix-and-hold, ratio 3)")
fin = {}
for name in ["A_ensmm", "B_ensmm", "AB"]:
    for sol in ["fwd", "bwd", "cmb"]:
        p = os.path.join(E, f"{name}_{sol}.pos")
        if not os.path.exists(p):
            continue
        t, x, q, ns, ratio = read_pos(p)
        fx = q == 1
        ttf = (t[fx][0] - t[0]) if fx.any() and sol == "fwd" else np.nan
        pos = x[fx][-60:].mean(axis=0) if fx.sum() >= 60 else x[-60:].mean(axis=0)
        fin[(name, sol)] = (pos, fx.mean())
        say(f"{name:8} {sol}: {len(t)} époques, fix {100 * fx.mean():5.1f} %, "
            + (f"premier fix après {ttf:.0f} s" if np.isfinite(ttf) else ""))
    if (name, "fwd") in fin and (name, "bwd") in fin:
        R = enu_rot(fin[(name, "fwd")][0])
        for a, b in [("fwd", "bwd"), ("fwd", "cmb"), ("bwd", "cmb")]:
            if (name, b) in fin:
                d = R @ (fin[(name, a)][0] - fin[(name, b)][0])
                say(f"   écart {a}-{b} : E {d[0] * 100:+6.1f} N {d[1] * 100:+6.1f} U {d[2] * 100:+6.1f} cm")
if ("A_ensmm", "cmb") in fin and ("B_ensmm", "cmb") in fin:
    pa, pb = fin[("A_ensmm", "cmb")][0], fin[("B_ensmm", "cmb")][0]
    d = enu_rot(pa) @ (pb - pa)
    say(f"B - A par ENSMM (combiné) : E {d[0] * 100:+.1f} N {d[1] * 100:+.1f} U {d[2] * 100:+.1f} cm, "
        f"horizontal {np.hypot(d[0], d[1]) * 100:.1f} cm")
if ("AB", "cmb") in fin:
    pa = np.loadtxt(os.path.join(E, "A_ref_xyz.txt"))
    t, x, q, ns, ratio = read_pos(os.path.join(E, "AB_cmb.pos"))
    R = enu_rot(pa)
    enu = (x - pa) @ R.T
    fx = q == 1
    sel = enu[fx] if fx.sum() >= 60 else enu
    say(f"Ligne de base A -> B directe (combiné) : E {sel[:, 0].mean() * 100:+.1f} N {sel[:, 1].mean() * 100:+.1f} "
        f"U {sel[:, 2].mean() * 100:+.1f} cm, longueur {np.linalg.norm(sel.mean(axis=0)) * 100:.1f} cm, "
        f"dispersion {sel.std(axis=0).round(4) * 100} cm")
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.scatter(enu[~fx, 0] * 100, enu[~fx, 1] * 100, s=3, c="tab:orange", label="float")
    ax.scatter(enu[fx, 0] * 100, enu[fx, 1] * 100, s=3, c="tab:green", label="fix")
    ax.set_xlabel("Est (cm)"); ax.set_ylabel("Nord (cm)"); ax.axis("equal"); ax.grid(alpha=.3); ax.legend()
    ax.set_title("Ligne de base A -> B (même carte, combiné)")
    fig.tight_layout(); fig.savefig(os.path.join(FIG, "ligne_de_base_AB.png"), dpi=150)

open(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.environ.get("RES", "resultats.txt")), "w").write("\n".join(out) + "\n")
