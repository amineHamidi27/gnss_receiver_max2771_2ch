#!/usr/bin/env python3
"""Carte frequence-code du satellite le plus fort (sortie de notre_acquisition.m), zoom et deux coupes."""
import os, numpy as np, scipy.io as sio, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
m = sio.loadmat(os.path.join(d, "../../../data/acq_261012/carte_prn.mat"), squeeze_me=True)
caf, dopp, fs, prn, metric = m["caf"], m["dopp"], float(m["fs"]), int(m["prn"]), float(m["metric"])
chips = np.arange(caf.shape[1]) * 1.023e6 / fs
di, ci = np.unravel_index(np.argmax(caf), caf.shape)
cz = slice(max(0, ci - 120), min(caf.shape[1], ci + 120)); dz = slice(max(0, di - 12), min(len(dopp), di + 12))
fig = plt.figure(figsize=(11, 8))
ax = fig.add_subplot(2, 1, 1)
im = ax.imshow(caf[dz, cz], aspect="auto", origin="lower",
               extent=[chips[cz][0], chips[cz][-1], dopp[dz][0], dopp[dz][-1]]); fig.colorbar(im, ax=ax)
ax.set_xlabel("retard de code (chips)"); ax.set_ylabel("Doppler (Hz)")
ax.set_title(f"Carte frequence-code PRN {prn} (zoom autour du pic, metrique {metric:.1f})")
ax = fig.add_subplot(2, 2, 3); ax.plot(chips, caf[di, :]); ax.grid(alpha=.3); ax.set_xlim(0, 1023)
ax.set_xlabel("retard de code (chips)"); ax.set_ylabel("|correlation|^2"); ax.set_title(f"coupe a {dopp[di]:+.0f} Hz")
ax = fig.add_subplot(2, 2, 4); ax.plot(dopp, caf[:, ci], "o-", ms=3); ax.grid(alpha=.3)
ax.set_xlabel("Doppler (Hz)"); ax.set_ylabel("|correlation|^2"); ax.set_title(f"coupe a {chips[ci]:.1f} chips")
fig.tight_layout(); fig.savefig(os.path.join(d, "notre_carte_prn.png"), dpi=110)
