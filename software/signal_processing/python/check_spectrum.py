#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Vérification rapide d'une capture pocket_dump (INT8 / INT8X2) : histogramme des
échantillons, équilibre I/Q, spectre (Welch). Lit F_S / F_LO / IQ dans le .tag.

Usage :
  python3 check_spectrum.py data/raw/261003_ch1.bin data/raw/261003_ch2.bin
  python3 check_spectrum.py ch1.bin --dur 0.5 --png spectre.png
"""
import argparse
import os

import numpy as np
from scipy import signal
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def read_tag(path):
    tag = {}
    try:
        with open(path + ".tag") as f:
            for line in f:
                if "=" in line:
                    k, v = line.split("=", 1)
                    tag[k.strip()] = v.strip()
    except OSError:
        pass
    return tag


def load(path, fs, iq, dur, skip):
    """Retourne un tableau complexe (IQ) ou réel (I seul)."""
    n = int(fs * dur) * (2 if iq == 2 else 1)
    off = int(fs * skip) * (2 if iq == 2 else 1)
    raw = np.fromfile(path, dtype=np.int8, count=n, offset=off).astype(np.float32)
    if iq == 2:
        return raw[0::2] - 1j * raw[1::2]   # I - jQ: the MAX2771 spectrum is mirrored: Pocket SDR reads INT8X2 files as I - jQ (sdr_rcv.c, 'Q-inverted')
    return raw


def stats(x):
    out = {}
    for name, v in (("I", x.real), ("Q", x.imag)) if np.iscomplexobj(x) else (("I", x),):
        vals, cnt = np.unique(v.astype(int), return_counts=True)
        out[name] = {
            "moyenne": float(v.mean()),
            "rms": float(np.sqrt((v ** 2).mean())),
            "histo": {int(a): round(100.0 * c / v.size, 1) for a, c in zip(vals, cnt)},
        }
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--fs", type=float, help="MHz (sinon lu dans le .tag)")
    ap.add_argument("--dur", type=float, default=0.2, help="durée analysée (s)")
    ap.add_argument("--skip", type=float, default=0.5, help="secondes ignorées au début")
    ap.add_argument("--png", default=None, help="image de sortie (défaut : <1er fichier>_spectrum.png)")
    a = ap.parse_args()

    fig, axes = plt.subplots(len(a.files), 1, figsize=(10, 3.6 * len(a.files)), squeeze=False)
    for ax, path in zip(axes[:, 0], a.files):
        tag = read_tag(path)
        fs = (a.fs or float(tag.get("F_S", 24))) * 1e6
        flo = float(tag.get("F_LO", 0))
        iq = int(tag.get("IQ", 2))
        x = load(path, fs, iq, a.dur, a.skip)

        st = stats(x)
        print(f"\n== {os.path.basename(path)}  F_LO={flo} MHz  F_S={fs/1e6:g} MHz  IQ={iq}  N={x.size}")
        for k, v in st.items():
            print(f"  {k}: moyenne={v['moyenne']:+.3f}  rms={v['rms']:.3f}  histogramme(%)={v['histo']}")
        if "Q" in st:
            ratio = 20 * np.log10(st["Q"]["rms"] / st["I"]["rms"])
            corr = np.mean(x.real * x.imag) / (st["I"]["rms"] * st["Q"]["rms"])
            print(f"  déséquilibre Q/I = {ratio:+.2f} dB   corrélation I·Q = {corr:+.3f}")

        f, p = signal.welch(x, fs=fs, nperseg=4096, return_onesided=not np.iscomplexobj(x), detrend=False)
        if np.iscomplexobj(x):
            f, p = np.fft.fftshift(f), np.fft.fftshift(p)
        pdb = 10 * np.log10(p + 1e-20)
        pdb -= np.median(pdb)
        ax.plot(f / 1e6, pdb, lw=0.7)
        ax.set_title(f"{os.path.basename(path)} — F_LO {flo} MHz, F_S {fs/1e6:g} MHz")
        ax.set_xlabel("Fréquence (MHz, relative au LO)")
        ax.set_ylabel("DSP (dB, médiane = 0)")
        ax.grid(alpha=0.3)

        # raies étroites (> 6 dB au-dessus du plancher local)
        floor = signal.medfilt(pdb, 101)
        peaks, _ = signal.find_peaks(pdb - floor, height=6, distance=20)
        for k in peaks[np.argsort(-(pdb - floor)[peaks])][:5]:
            print(f"  raie à {f[k]/1e6:+.3f} MHz : {pdb[k]-floor[k]:.1f} dB au-dessus du plancher")

    fig.tight_layout()
    out = a.png or os.path.splitext(a.files[0])[0] + "_spectrum.png"
    fig.savefig(out, dpi=110)
    print(f"\nfigure : {out}")


if __name__ == "__main__":
    main()
