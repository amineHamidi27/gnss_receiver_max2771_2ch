#!/usr/bin/env python3
"""English figures of report 3 (course 5), all from the 245 s capture of 2026-10-12 (CH1 L1, CH2 L2, 12 MS/s).
Inputs: course outputs in projet_m2/05_acquisition_poursuite_pvt and data/acq_261012 (not in Git).
Run from this folder: python3 make_figures_en.py  -> figures/*.png"""
import os, re, glob, math, collections, numpy as np, scipy.io as sio, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
C5 = os.path.join(R, "projet_m2/05_acquisition_poursuite_pvt"); D = os.path.join(R, "data/acq_261012")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figures"); os.makedirs(OUT, exist_ok=True)
def save(fig, name): fig.tight_layout(); fig.savefig(os.path.join(OUT, name), dpi=120); plt.close(fig)
def acqlog(path):
    r = {}
    for l in open(path, errors="ignore"):
        m = re.search(r"PRN=\s*(\d+), COFF=\s*([\d.]+) ms, DOP=\s*(-?\d+) Hz, C/N0=\s*([\d.]+)", re.sub(r"\x1b\[[0-9;]*m", "", l))
        if m: r[int(m[1])] = (float(m[2]), int(m[3]), float(m[4]))
    return r

# 1. acquisition L1 (pocket_acq.py) and L2CM
a1 = acqlog(os.path.join(C5, "2_acquisition_pocketsdr/pocket_acq.log"))
a2 = acqlog(os.path.join(R, "experiments/261012_L1L2_12MHz/pocket_acq_CH2_L2CM.log"))
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={"width_ratios": [3, 1]})
p = sorted(a1); c = [a1[k][2] for k in p]
ax[0].bar(p, c, color=["#1f4e9c" if v >= 38 else "#9a9a9a" for v in c]); ax[0].set_ylim(30, 50)
ax[0].set_xticks(p); ax[0].tick_params(axis="x", labelsize=7); ax[0].axhline(38, ls="--", c="k", lw=.8)
ax[0].set_xlabel("PRN"); ax[0].set_ylabel("C/N0 (dB-Hz)"); ax[0].set_title("CH1, GPS L1 C/A, 32 PRN (pocket_acq.py, Doppler +-15 kHz)")
p2 = sorted(a2); c2 = [a2[k][2] for k in p2]
ax[1].bar([str(k) for k in p2], c2, color=["#1f4e9c" if v >= 38 else "#9a9a9a" for v in c2]); ax[1].set_ylim(30, 50)
ax[1].axhline(38, ls="--", c="k", lw=.8); ax[1].set_xlabel("PRN"); ax[1].set_title("CH2, GPS L2CM (20 ms code)")
for a in ax: a.grid(alpha=.3, axis="y")
save(fig, "acq_L1_L2.png")

# 2. our acquisition: code-Doppler map of the strongest satellite
m = sio.loadmat(os.path.join(D, "carte_prn.mat"), squeeze_me=True)
caf, dopp, fs, prn = m["caf"], m["dopp"], float(m["fs"]), int(m["prn"])
chips = np.arange(caf.shape[1]) * 1.023e6 / fs; di, ci = np.unravel_index(np.argmax(caf), caf.shape)
cz = slice(max(0, ci - 120), ci + 120); dz = slice(max(0, di - 12), di + 12)
fig = plt.figure(figsize=(11, 7.5)); ax = fig.add_subplot(2, 1, 1)
im = ax.imshow(caf[dz, cz] / caf.max(), aspect="auto", origin="lower", extent=[chips[cz][0], chips[cz][-1], dopp[dz][0], dopp[dz][-1]])
fig.colorbar(im, ax=ax, label="normalised power"); ax.set_xlabel("code delay (chips)"); ax.set_ylabel("Doppler (Hz)")
ax.set_title(f"Our acquisition (acquire_l1ca.m), G{prn:02d}: zoom on the code-Doppler map")
ax = fig.add_subplot(2, 2, 3); ax.plot(chips, caf[di] / caf.max()); ax.set_xlim(0, 1023); ax.grid(alpha=.3)
ax.set_xlabel("code delay (chips)"); ax.set_ylabel("normalised power"); ax.set_title(f"cut at {dopp[di]:+.0f} Hz")
ax = fig.add_subplot(2, 2, 4); ax.plot(dopp, caf[:, ci] / caf.max(), "o-", ms=3); ax.grid(alpha=.3)
ax.set_xlabel("Doppler (Hz)"); ax.set_title(f"cut at {chips[ci]:.1f} chips (1 ms coherent: nulls at +-1 kHz)")
save(fig, "acq_map.png")

# 3. Pocket SDR tracking for three PLL bandwidths
def chlog(path):
    d = collections.defaultdict(lambda: ([], []))
    for l in open(path, errors="ignore"):
        f = l.split(",")
        if f[0] == "$CH" and len(f) > 8: d[int(f[6])][0].append(float(f[1])); d[int(f[6])][1].append(float(f[8]))
    return d
runs = [("5 Hz (Pocket SDR default)", "pocket_trk_c"), ("10 Hz", "pocket_trk_c_pll10"), ("20 Hz", "pocket_trk_c_pll20")]
fig, axs = plt.subplots(3, 1, figsize=(11, 9), sharex=True, sharey=True)
for ax, (name, base) in zip(axs, runs):
    p = os.path.join(C5, "3_poursuite_pocketsdr", base); d = chlog(p + ".log")
    lost = sum(1 for l in open(p + ".log", errors="ignore") if "SIGNAL LOST" in l)
    for k in sorted(d):
        t, c = d[k]; tt, cc = [], []
        for i in range(len(t)):
            if i and t[i] - t[i-1] > 1.5: tt.append(np.nan); cc.append(np.nan)
            tt.append(t[i]); cc.append(c[i])
        ax.plot(tt, cc, "-", lw=1.2, label=f"G{k:02d}")
    ax.set_title(f"PLL {name}: {lost} losses of lock in 245 s"); ax.set_ylabel("C/N0 (dB-Hz)"); ax.grid(alpha=.3)
axs[0].legend(ncol=8, fontsize=8, loc="lower center"); axs[-1].set_xlabel("time in capture (s)")
save(fig, "pocket_pll.png")

# 4. our tracking vs Pocket SDR
S = [sio.loadmat(f, squeeze_me=True)["S"] for f in sorted(glob.glob(os.path.join(D, "maison/G*.mat")))]
S = [{k: s[k].item() for k in s.dtype.names} for s in S]; S.sort(key=lambda s: -np.nanmean(s["cn0"]))
ref = {}
for l in open(os.path.join(C5, "3b_poursuite_maison/pocket_trk_ref.log")):
    f = l.split(",")
    if f[0] == "$CH": ref.setdefault(f[4], []).append((float(f[1]), float(f[8]), float(f[10])))
fig, ax = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True)
for i, s in enumerate(S):
    n = "G%02d" % int(s["prn"]); r = np.array(ref.get(n, [])); col = plt.cm.tab10(i)
    ax[0].plot(s["t"], s["dop"], "-", color=col, lw=1.2, label=n)
    k = ~np.isnan(s["cn0"]); ax[1].plot(s["t"][k], s["cn0"][k], "-", color=col, lw=1.2)
    if len(r): ax[0].plot(r[::5, 0], r[::5, 2], "o", color=col, ms=3); ax[1].plot(r[::5, 0], r[::5, 1], "o", color=col, ms=3)
ax[0].set_ylabel("Doppler (Hz)"); ax[0].legend(loc="center left", bbox_to_anchor=(1, .5)); ax[0].grid(alpha=.3)
ax[0].set_title("Our track_l1ca.m (lines) and Pocket SDR (dots, 1 in 5), PLL 20 Hz, same capture")
ax[1].set_ylabel("C/N0 (dB-Hz)"); ax[1].set_xlabel("time (s)"); ax[1].set_ylim(22, 52); ax[1].grid(alpha=.3)
save(fig, "tracking.png")

s = S[0]; n = "G%02d" % int(s["prn"]); k = np.arange(3000, len(s["I"])); t0 = 10000
fig, ax = plt.subplots(2, 2, figsize=(11, 8))
ax[0, 0].plot(s["I"][k], s["Q"][k], ".", ms=1); ax[0, 0].set_aspect("equal"); ax[0, 0].grid(alpha=.3)
ax[0, 0].set_xlabel("I (prompt)"); ax[0, 0].set_ylabel("Q (prompt)"); ax[0, 0].set_title(f"{n}: prompt constellation, PLL locked")
kk = np.arange(t0, t0 + 400); ax[0, 1].plot((s["t"][kk] - s["t"][kk[0]]) * 1e3, s["I"][kk], ".-", ms=3); ax[0, 1].grid(alpha=.3)
ax[0, 1].set_xlabel("time (ms)"); ax[0, 1].set_title("Navigation bits (20 ms) in I")
kk = np.arange(t0, t0 + 100); tt = (s["t"][kk] - s["t"][kk[0]]) * 1e3
for v, lab in ((s["E"][kk], "|E| (-0.5 chip)"), (np.abs(s["I"][kk] + 1j * s["Q"][kk]), "|P|"), (s["L"][kk], "|L| (+0.5 chip)")): ax[1, 0].plot(tt, v, label=lab)
ax[1, 0].legend(); ax[1, 0].grid(alpha=.3); ax[1, 0].set_xlabel("time (ms)"); ax[1, 0].set_title("Early / prompt / late correlators")
ax[1, 1].plot(s["t"][k], s["perr"][k] * 360, ".", ms=1, label="PLL discriminator (deg)")
ax[1, 1].plot(s["t"][k], s["fine"][k] * 100, ".", ms=1, label="parabolic peak (1/100 chip)")
ax[1, 1].legend(markerscale=8); ax[1, 1].grid(alpha=.3); ax[1, 1].set_xlabel("time (s)")
ax[1, 1].set_title("PLL sigma %.1f deg, peak sigma %.3f chip" % (np.std(s["perr"][k]) * 360, np.std(s["fine"][k])))
save(fig, "correlators.png")

# 5. SNR vs coherent integration
Ns = [1, 2, 4, 5, 10, 20]; fig, ax = plt.subplots(figsize=(9, 5.2))
for i, s in enumerate(S):
    cn0 = np.mean(s["cn0"][~np.isnan(s["cn0"])][2:]); off = int(s["bitoff"]); I, Q = s["I"], s["Q"]
    k0 = 3000 + ((off - 3000) % 20); nb = (len(I) - k0) // 20
    Ib = I[k0:k0 + 20*nb].reshape(nb, 20); Qb = Q[k0:k0 + 20*nb].reshape(nb, 20); sg = np.sign(Ib.sum(1, keepdims=True))
    meas = [10 * np.log10(np.mean((Ib*sg).reshape(nb, 20//N, N).sum(2)) ** 2 / (2 * np.var((Qb*sg).reshape(nb, 20//N, N).sum(2)))) for N in Ns]
    ax.plot(Ns, meas, "o", color=plt.cm.tab10(i), label="G%02d measured (C/N0 %.1f dB-Hz)" % (int(s["prn"]), cn0))
    ax.plot(Ns, [cn0 + 10 * np.log10(N * 1e-3) for N in Ns], "-", color=plt.cm.tab10(i), lw=1)
ax.set_xscale("log"); ax.set_xticks(Ns); ax.set_xticklabels(Ns); ax.grid(alpha=.3); ax.legend(fontsize=8)
ax.set_xlabel("coherent integration N (ms), within one navigation bit"); ax.set_ylabel("post-correlation SNR (dB)")
ax.set_title("Integration gain: measured (dots) vs C/N0 x N T (lines)")
save(fig, "snr_integration.png")

# 6. our positions
sol = np.load(os.path.join(D, "maison/pvt_ecef.npy"))[:, :3]; m0 = sol.mean(0)
la, lo = math.atan2(m0[2], math.hypot(m0[0], m0[1])), math.atan2(m0[1], m0[0])
Rm = np.array([[-math.sin(lo), math.cos(lo), 0], [-math.sin(la)*math.cos(lo), -math.sin(la)*math.sin(lo), math.cos(la)], [math.cos(la)*math.cos(lo), math.cos(la)*math.sin(lo), math.sin(la)]])
d = (Rm @ (sol - m0).T).T
fig, ax = plt.subplots(1, 2, figsize=(11, 4.6))
ax[0].plot(d[:, 0], d[:, 1], ".", ms=3); ax[0].plot(0, 0, "r+", ms=14); ax[0].set_aspect("equal"); ax[0].grid(alpha=.3)
ax[0].set_xlabel("east (m)"); ax[0].set_ylabel("north (m)")
ax[0].set_title("Our chain: %d fixes, 2D spread %.1f m rms" % (len(d), math.hypot(d[:, 0].std(), d[:, 1].std())))
ax[1].plot(d[:, 2], ".-", ms=2, lw=.5); ax[1].grid(alpha=.3); ax[1].set_xlabel("fix (1 per s)"); ax[1].set_ylabel("height - mean (m)")
ax[1].set_title("height: std %.1f m (absolute coordinates hidden)" % d[:, 2].std())
save(fig, "positions_ours.png")
print("figures:", sorted(os.listdir(OUT)))
