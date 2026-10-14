#!/usr/bin/env python3
"""Etape 3 du cours 5 : figures de la poursuite Pocket SDR (pocket_trk C) pour PLL 5 / 10 / 20 Hz.
  - C/N0 de chaque satellite en fonction du temps (trous = decrochages)
  - positions (NMEA GGA) en metres autour de la moyenne (PLL 20 Hz), sans coordonnees absolues
Usage (depuis 3_poursuite_pocketsdr) : python3 codes/fig_poursuite.py"""
import math, collections
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

runs = [("5 Hz (defaut Pocket SDR)", "pocket_trk_c"), ("10 Hz", "pocket_trk_c_pll10"), ("20 Hz", "pocket_trk_c_pll20")]

def read_ch(log):
    d = collections.defaultdict(lambda: ([], []))
    for l in open(log, errors="ignore"):
        f = l.split(",")
        if f[0] == "$CH" and len(f) > 8:
            t, prn, cn0 = float(f[1]), int(f[6]), float(f[8])
            d[prn][0].append(t); d[prn][1].append(cn0)
    return d

fig, axs = plt.subplots(len(runs), 1, figsize=(10, 9), sharex=True, sharey=True)
for ax, (name, base) in zip(axs, runs):
    d = read_ch(base + ".log")
    lost = sum(1 for l in open(base + ".log", errors="ignore") if "SIGNAL LOST" in l)
    npos = sum(1 for l in open(base + ".nmea", errors="ignore") if "GGA" in l and l.split(",")[6] not in ("", "0"))
    for prn in sorted(d):
        t, c = d[prn]
        # coupure de la courbe quand le satellite n'est plus suivi (ecart > 1,5 s entre deux lignes)
        tt, cc = [], []
        for i in range(len(t)):
            if i and t[i] - t[i-1] > 1.5: tt.append(float("nan")); cc.append(float("nan"))
            tt.append(t[i]); cc.append(c[i])
        ax.plot(tt, cc, ".-", ms=3, label=f"G{prn:02d}")
    ax.set_title(f"PLL {name} : {lost} decrochages, {npos} positions")
    ax.set_ylabel("C/N0 (dB-Hz)"); ax.grid(alpha=0.3)
axs[0].legend(ncol=8, fontsize=8, loc="lower center")
axs[-1].set_xlabel("temps dans la capture (s)")
fig.tight_layout(); fig.savefig("cn0_selon_pll.png", dpi=110)

# positions PLL 20 Hz en metres autour de la moyenne (est / nord)
lat, lon, h = [], [], []
for l in open("pocket_trk_c_pll20.nmea", errors="ignore"):
    f = l.split(",")
    if "GGA" in f[0] and f[6] not in ("", "0"):
        la = int(f[2][:2]) + float(f[2][2:]) / 60 * (1 if f[3] == "N" else -1)
        lo = int(f[4][:3]) + float(f[4][3:]) / 60 * (1 if f[5] == "E" else -1)
        lat.append(la); lon.append(lo); h.append(float(f[9]))
if lat:
    la0, lo0, h0 = sum(lat)/len(lat), sum(lon)/len(lon), sum(h)/len(h)
    k = 6378137 * math.pi / 180
    e = [(x - lo0) * k * math.cos(math.radians(la0)) for x in lon]; n = [(y - la0) * k for y in lat]
    sd = math.sqrt(sum(a*a + b*b for a, b in zip(e, n)) / len(e))
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.plot(e, n, "o-", ms=4); ax.plot(0, 0, "r+", ms=14)
    ax.set_aspect("equal"); ax.grid(alpha=0.3)
    ax.set_xlabel("est (m)"); ax.set_ylabel("nord (m)")
    ax.set_title(f"{len(e)} positions (PLL 20 Hz), dispersion 2D {sd:.1f} m rms\n(hauteur : ecart-type "
                 f"{math.sqrt(sum((x-h0)**2 for x in h)/len(h)):.1f} m)")
    fig.tight_layout(); fig.savefig("positions_pll20.png", dpi=110)
    print(f"positions : {len(e)}, dispersion 2D {sd:.1f} m rms")
