#!/usr/bin/env python3
"""Cours 5, etapes 3b/4 : figures et tableau de notre chaine (poursuite_un_prn.m, un .mat par satellite
dans data/acq_261012/maison/) comparee a Pocket SDR (../pocket_trk_ref.log, PLL 20 Hz, meme capture)."""
import os, glob, numpy as np, scipy.io as sio, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
here = os.path.dirname(os.path.abspath(__file__)); out = os.path.join(here, "..")
S = [sio.loadmat(f, squeeze_me=True)["S"] for f in sorted(glob.glob(os.path.join(here, "../../../../data/acq_261012/maison/G*.mat")))]
S = [{k: s[k].item() if s[k].dtype == object else s[k] for k in s.dtype.names} for s in S]
S.sort(key=lambda s: -np.nanmean(s["cn0"]))
ref = {}
for l in open(os.path.join(out, "pocket_trk_ref.log")):
    f = l.split(",")
    if f[0] == "$CH": ref.setdefault(f[4], []).append((float(f[1]), float(f[8]), float(f[10])))

# ---- tableau navigation ----
with open(os.path.join(out, "nav_maison.txt"), "w") as fo:
    fo.write("PRN  synchro bit (ms)  sous-trames  mots a parite juste  numeros   TOW premiere -> derniere (s)\n")
    for s in S:
        n = np.atleast_1d(s["sf_id"]).size if np.size(s["sf_id"]) else 0
        ids = "".join(str(int(i)) for i in np.atleast_1d(s["sf_id"])) if n else "-"
        tw = np.atleast_1d(s["sf_tow"])
        fo.write("G%02d  %2d                %2d           %3d / %3d            %-9s %s\n" % (
            s["prn"], s["bitoff"], n, int(np.sum(s["sf_par"])) if n else 0, 10 * n, ids,
            f"{int(tw[0])} -> {int(tw[-1])} (pas {int(np.median(np.diff(tw))) if n > 1 else 0})" if n else "-"))
print(open(os.path.join(out, "nav_maison.txt")).read())

# ---- figure 1 : Doppler et C/N0 ----
cols = plt.cm.tab10.colors
fig, ax = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True)
for i, s in enumerate(S):
    name = "G%02d" % s["prn"]; r = np.array(ref.get(name, []))
    ax[0].plot(s["t"], s["dop"], "-", color=cols[i], lw=1.2, label=name)
    k = ~np.isnan(s["cn0"]); ax[1].plot(s["t"][k], s["cn0"][k], "-", color=cols[i], lw=1.2)
    if len(r):
        ax[0].plot(r[::5, 0], r[::5, 2], "o", color=cols[i], ms=3)
        ax[1].plot(r[::5, 0], r[::5, 1], "o", color=cols[i], ms=3)
ax[0].set_ylabel("Doppler (Hz)"); ax[0].legend(loc="center left", bbox_to_anchor=(1, 0.5)); ax[0].grid(alpha=.3)
ax[0].set_title("Poursuite : notre track_l1ca.m (traits) et Pocket SDR (points, 1 sur 5), PLL 20 Hz, meme capture")
ax[1].set_ylabel("C/N0 (dB-Hz)"); ax[1].set_xlabel("temps (s)"); ax[1].set_ylim(30, 52); ax[1].grid(alpha=.3)
fig.tight_layout(); fig.savefig(os.path.join(out, "fig_poursuite_maison.png"), dpi=110)

# ---- figure 2 : correlateurs et boucles du satellite le plus fort ----
s = S[0]; name = "G%02d" % s["prn"]; k = np.arange(3000, len(s["I"])); t0 = 10000
fig, ax = plt.subplots(2, 2, figsize=(11, 8))
ax[0, 0].plot(s["I"][k], s["Q"][k], ".", ms=1); ax[0, 0].set_aspect("equal"); ax[0, 0].grid(alpha=.3)
ax[0, 0].set_xlabel("I prompt"); ax[0, 0].set_ylabel("Q prompt"); ax[0, 0].set_title(f"{name} : constellation (PLL verrouillee)")
kk = np.arange(t0, t0 + 400); tt = (s["t"][kk] - s["t"][kk[0]]) * 1e3
ax[0, 1].plot(tt, s["I"][kk], ".-", ms=3); ax[0, 1].grid(alpha=.3); ax[0, 1].set_xlabel("temps (ms)")
ax[0, 1].set_title("Bits de navigation (20 ms) dans I prompt")
kk = np.arange(t0, t0 + 100); tt = (s["t"][kk] - s["t"][kk[0]]) * 1e3
for v, lab in ((s["E"][kk], "|E| (-0,5 chip)"), (np.abs(s["I"][kk] + 1j * s["Q"][kk]), "|P|"), (s["L"][kk], "|L| (+0,5 chip)")):
    ax[1, 0].plot(tt, v, label=lab)
ax[1, 0].legend(); ax[1, 0].grid(alpha=.3); ax[1, 0].set_xlabel("temps (ms)"); ax[1, 0].set_title("Correlateurs avance / ponctuel / retard")
ax[1, 1].plot(s["t"][k], s["perr"][k] * 360, ".", ms=1, label="erreur de phase PLL (deg)")
ax[1, 1].plot(s["t"][k], s["fine"][k] * 100, ".", ms=1, label="pic parabolique (1/100 chip)")
ax[1, 1].legend(markerscale=8); ax[1, 1].grid(alpha=.3); ax[1, 1].set_xlabel("temps (s)")
ax[1, 1].set_title("PLL : sigma %.1f deg ; pic : sigma %.3f chip" % (np.std(s["perr"][k]) * 360, np.std(s["fine"][k])))
fig.tight_layout(); fig.savefig(os.path.join(out, f"fig_correlateurs_{name}.png"), dpi=110)

# ---- statistiques ----
print("PRN  C/N0 nous  C/N0 Pocket  verrou  sigma phase  theorie 1/sqrt(2 CN0 T)  |E|/|P|  |L|/|P|")
for s in S:
    k = np.arange(3000, len(s["I"])); c = s["cn0"][~np.isnan(s["cn0"])][2:]
    r = np.array(ref.get("G%02d" % s["prn"], [])); rc = r[r[:, 0] > 3, 1] if len(r) else []
    P = np.abs(s["I"][k] + 1j * s["Q"][k]); cn0 = np.mean(c)
    print("G%02d  %5.1f      %5.1f        %.2f    %5.1f deg    %5.1f deg                %.2f     %.2f" % (
        s["prn"], cn0, np.mean(rc) if len(rc) else np.nan, np.mean(s["lock"][k]), np.std(s["perr"][k]) * 360,
        np.degrees(1 / np.sqrt(2 * 10 ** (cn0 / 10) * 1e-3)), np.mean(s["E"][k]) / np.mean(P), np.mean(s["L"][k]) / np.mean(P)))
