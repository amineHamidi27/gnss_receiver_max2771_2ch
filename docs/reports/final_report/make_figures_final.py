#!/usr/bin/env python3
"""New figures of the final report (GNSS + RTK). Course 5 figures are copied from rapport3_cours5.
Inputs (not in Git, they hold absolute coordinates): data/acq_261014_ciel (rover/base RINEX of the
2026-10-14 RTK session) and ~/EliseSDR (EliseSDR logs and .pos). Only relative positions are plotted.
Needs rnx2rtkp (RTKLIB). Run from this folder: python3 make_figures_final.py -> figures/*.png"""
import os, re, math, subprocess, numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
here = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(here, "../../..")
OUT = os.path.join(here, "figures"); D = os.path.join(R, "data/acq_261014_ciel"); E = os.path.expanduser("~/EliseSDR")
a_, f_ = 6378137.0, 1 / 298.257223563; e2 = f_ * (2 - f_)
def ecef(la, lo, h):
    la, lo = math.radians(la), math.radians(lo); N = a_ / math.sqrt(1 - e2 * math.sin(la) ** 2)
    return np.array([(N + h) * math.cos(la) * math.cos(lo), (N + h) * math.cos(la) * math.sin(lo), (N * (1 - e2) + h) * math.sin(la)])
def enu_rot(p):
    lo = math.atan2(p[1], p[0]); la = math.atan2(p[2], math.hypot(p[0], p[1]) * (1 - e2))
    return np.array([[-math.sin(lo), math.cos(lo), 0], [-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)],
                     [math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)]])
def save(fig, name): fig.tight_layout(); fig.savefig(os.path.join(OUT, name), dpi=130); plt.close(fig)

# ---- 1. RTK fix verification (session 2026-10-14 16:40-17:04 UTC, base Centipede ENSMM) ----
BASE = """pos1-posmode=static\npos1-ionoopt=brdc\npos1-tropopt=saas\npos1-elmask=10\npos2-arthres=3\npos2-arelmask=15
pos2-arlockcnt=30\nstats-errphase=0.015\nstats-errphaseel=0.015\nant2-postype=rinexhead\nout-solformat=xyz\npos1-frequency=l1\n"""
def rtk(opts):
    open("/tmp/_fig.conf", "w").write(BASE + "\n".join(opts) + "\n")
    subprocess.run(f"rnx2rtkp -k /tmp/_fig.conf -o /tmp/_fig.pos {D}/rover3.obs {D}/base2.obs {D}/rover3.nav {D}/base2.nav", shell=True, capture_output=True)
    r = [q.split() for q in open("/tmp/_fig.pos") if not q.startswith("%")]
    return np.array([[float(x) for x in q[2:5]] for q in r]), np.array([int(q[5]) for q in r])
sols = {}
for name, opts in (("forward", ["pos1-soltype=forward"]), ("backward", ["pos1-soltype=backward"]), ("combined", ["pos1-soltype=combined"])):
    X, Q = rtk(["pos1-navsys=9", "pos2-armode=fix-and-hold"] + opts); sols[name] = X[Q == 1]
Xg, Qg = rtk(["pos1-navsys=8", "pos2-armode=fix-and-hold", "pos1-soltype=forward"]); sols["Galileo only (forward)"] = Xg[Qg == 1]
Xgb, Qgb = rtk(["pos1-navsys=8", "pos2-armode=fix-and-hold", "pos1-soltype=backward"]); sols["Galileo only (backward)"] = Xgb[Qgb == 1]
Xfl, Qfl = rtk(["pos1-navsys=9", "pos2-armode=off", "pos1-soltype=forward"])
live = [q.split() for q in open(os.path.join(E, "elisesdr_20261014_184015.pos")) if not q.startswith("%")]
sols["EliseSDR real time"] = np.array([ecef(float(q[2]), float(q[3]), float(q[4])) for q in live if q[5] == "1"])
A = sols["forward"].mean(0); Rm = enu_rot(A)
fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.8))
for (name, P), mk in zip(sols.items(), ("o", "s", "^", "x", "+", "D")):
    d = (Rm @ (P - A).T).T * 100
    for k, j in ((0, 1), (0, 2)):
        a = ax[0] if j == 1 else ax[1]
        a.plot(d[::10, k], d[::10, j], mk, ms=4, alpha=.6, label=f"{name} ({len(P)} ep.)" if j == 1 else None)
d = (Rm @ (Xfl - A).T).T * 100
ax[0].plot(d[:, 0], d[:, 1], "-", color="0.6", lw=.8, label="float (forward), convergence")
for a, yl in ((ax[0], "north (cm)"), (ax[1], "up (cm)")):
    a.axhline(0, c="k", lw=.5); a.axvline(0, c="k", lw=.5); a.grid(alpha=.3); a.set_xlabel("east (cm)"); a.set_ylabel(yl)
ax[0].set_xlim(-250, 250); ax[0].set_ylim(-150, 150); ax[1].set_xlim(-250, 250); ax[1].set_ylim(-150, 300)
ax[0].legend(fontsize=7, loc="lower left"); ax[0].set_title("L1 RTK fixes, relative to the GPS+Galileo forward fix")
ax[1].set_title("Same, east / up")
save(fig, "rtk_fix_verification.png")
for n, P in sols.items():
    dd = Rm @ (P.mean(0) - A); print(f"{n:24s} {len(P):5d} fixed epochs, mean - forward fix: E {dd[0]*100:+6.1f} N {dd[1]*100:+6.1f} U {dd[2]*100:+6.1f} cm")

# ---- 2. Lock losses versus PLL bandwidth (EliseSDR live, 2026-10-14, clear sky) ----
runs = (("10 Hz", "elisesdr_20261014_183929.log"), ("5 Hz", "elisesdr_20261014_192529.log"), ("2 Hz", "elisesdr_20261014_192115.log"))
strong, weak = [], []
for lab, f in runs:
    s = w = 0; T = 1.0
    for l in open(os.path.join(E, f)):
        if "SIGNAL LOST" in l:
            c = float(re.search(r"LOST \(([-\d.]+)", l)[1]); s += c >= 33; w += c < 33
        if l.startswith("$TIME"): T = float(l.split(",")[1])
    strong.append(s / T * 60); weak.append(w / T * 60); print(f"PLL {lab}: {T:.0f} s, strong {s}, weak {w}")
fig, ax = plt.subplots(figsize=(6.5, 3.8)); x = np.arange(len(runs))
ax.bar(x - .18, strong, .36, label="satellites >= 33 dB-Hz at loss"); ax.bar(x + .18, weak, .36, label="weaker satellites")
ax.set_xticks(x); ax.set_xticklabels([r[0] for r in runs]); ax.set_xlabel("PLL bandwidth"); ax.set_ylabel("losses of lock per minute")
ax.grid(alpha=.3, axis="y"); ax.legend(fontsize=8); ax.set_title("Real-time tracking, same antenna and sky")
save(fig, "pll_losses.png")

# ---- 3. Point-position stability of all methods (values measured in this work, see report tables) ----
M = [("own solver, raw code", 25.9), ("own solver, Hatch 100 s", 5.9), ("own solver, Hatch + L1/L2 iono", 13.0),
     ("RTKLIB SPP, raw (EliseSDR engine)", 11.2), ("RTKLIB SPP, Hatch 100 s (EliseSDR)", 7.3), ("RTKLIB SPP, L1 Hatch + L2 iono (GPS)", 2.1),
     ("Pocket SDR, mask 5 deg", 9.1), ("gnss-sdr, default", 11.3), ("gnss-sdr, carrier smoothing", 8.1),
     ("EliseSDR live, GPS+GAL+BeiDou B1I", 4.7), ("EliseSDR live, GPS+GAL+GLONASS G1", 16.6)]
fig, ax = plt.subplots(figsize=(8, 5)); y = np.arange(len(M))
ax.barh(y, [m[1] for m in M], color=["#9aa" if "own" in m[0] else "#579" for m in M]); ax.set_yticks(y); ax.set_yticklabels([m[0] for m in M], fontsize=8)
ax.invert_yaxis(); ax.set_xlabel("2D spread (m rms)"); ax.grid(alpha=.3, axis="x"); ax.set_title("Single-point position stability")
for i, m in enumerate(M): ax.text(m[1] + .2, i, f"{m[1]:.1f}", va="center", fontsize=7)
save(fig, "spp_spread.png")
print("figures:", sorted(os.listdir(OUT)))

# ---- 4. CH2 receives both halves of the L band: C/N0 per satellite, CH1 versus CH2 ----
groups = [("elisesdr_20261014_174744.log", "1", "L1CA", "CH1 L1 C/A\n(L1/L2 conf)"), ("elisesdr_20261014_174744.log", "2", "L2CM", "CH2 L2CM\n1227.6 MHz"),
          ("elisesdr_20261013_190242.log", "1", "L1CA", "CH1 L1 C/A\n(L1E1+B1I conf)"), ("elisesdr_20261013_190242.log", "2", "B1I", "CH2 BeiDou B1I\n1561.1 MHz"),
          ("elisesdr_20261013_191224.log", "1", "L1CA", "CH1 L1 C/A\n(L1E1+G1 conf)"), ("elisesdr_20261013_191224.log", "2", "G1CA", "CH2 GLONASS G1\n1598-1606 MHz")]
fig, ax = plt.subplots(figsize=(10, 4.2))
for i, (f, rf, sig, lab) in enumerate(groups):
    per = {}
    for l in open(os.path.join(E, f)):
        q = l.split(",")
        if q[0] == "$CH" and q[3] == rf and q[5] == sig and float(q[1]) > 60 and not re.match(r"R[+-]", q[4]):
            per.setdefault(q[4], []).append(float(q[8]))
    v = [np.mean(x) for x in per.values() if len(x) > 30]
    col = "#579" if rf == "1" else "#d62"
    ax.plot(np.full(len(v), i) + np.random.uniform(-.12, .12, len(v)), v, "o", color=col, ms=6, alpha=.8)
    ax.plot([i - .25, i + .25], [np.mean(v)] * 2, "-", color="k", lw=2)
    ax.text(i, 49.5, f"{len(v)} sats\nmean {np.mean(v):.1f}", ha="center", va="top", fontsize=7)
    print(f"{lab.replace(chr(10),' '):40s} {len(v)} sats, mean C/N0 {np.mean(v):.1f}")
ax.set_xticks(range(len(groups))); ax.set_xticklabels([g[3] for g in groups], fontsize=7.5); ax.set_ylim(26, 50)
ax.set_ylabel("mean C/N0 per satellite (dB-Hz)"); ax.grid(alpha=.3, axis="y")
ax.set_title("CH2 (low-band input only) tracks signals in the L2 band and in the L1 band")
save(fig, "ch2_two_bands.png")
