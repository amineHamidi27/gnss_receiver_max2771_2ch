#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Recherche des impulsions du radar NISAR (bande L, 1257,5 MHz) dans une capture Pocket SDR (INT8X2).

Méthode : puissance moyenne par blocs courts (10 us) -> enveloppe ; seuil = médiane + K x écart robuste ;
les impulsions donnent des blocs isolés au-dessus du seuil, régulièrement espacés (période de répétition PRI).
On sort : énergie en fonction du temps (par 100 ms), détections, histogramme des intervalles, spectre
moyen des blocs détectés (bande balayée par le chirp) comparé au reste.
Lit le fichier par morceaux (les captures font plusieurs Go).

Usage : python3 nisar_bursts.py data/lab_nisar/nisar_ch2.bin [--fs 24] [--k 8] [--png sortie.png]
"""
import argparse
import os

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--fs", type=float, default=24.0, help="fréquence d'échantillonnage (MHz)")
    ap.add_argument("--blk_us", type=float, default=10.0, help="durée d'un bloc de puissance (us)")
    ap.add_argument("--k", type=float, default=8.0, help="seuil en écarts robustes au-dessus de la médiane")
    ap.add_argument("--png", default=None)
    a = ap.parse_args()

    fs = a.fs * 1e6
    blk = int(fs * a.blk_us * 1e-6)
    chunk = blk * 100000                       # ~1 s par morceau
    size = os.path.getsize(a.file) // 2
    pw = []
    spec_acc = None
    with open(a.file, "rb") as fp:
        for start in range(0, size - blk, chunk):
            raw = np.frombuffer(fp.read(2 * chunk), dtype=np.int8)
            n = len(raw) // 2 // blk * blk
            if n == 0:
                break
            x = raw[:2 * n].astype(np.float32)
            p = (x[0::2] ** 2 + x[1::2] ** 2).reshape(-1, blk).mean(axis=1)
            pw.append(p)
    pw = np.concatenate(pw)
    t = np.arange(len(pw)) * a.blk_us * 1e-6
    med = np.median(pw)
    mad = np.median(np.abs(pw - med)) * 1.4826 + 1e-9
    thr = med + a.k * mad
    hit = np.where(pw > thr)[0]
    # regrouper les blocs consécutifs en impulsions
    groups = np.split(hit, np.where(np.diff(hit) > 1)[0] + 1) if len(hit) else []
    starts = np.array([g[0] for g in groups]) * a.blk_us * 1e-6
    widths = np.array([len(g) for g in groups]) * a.blk_us
    print(f"durée {t[-1]:.1f} s, blocs de {a.blk_us:g} us, puissance médiane {med:.2f}, seuil {thr:.2f}")
    print(f"{len(groups)} impulsions détectées" + (f", largeur médiane {np.median(widths):.0f} us" if len(groups) else ""))
    if len(groups) > 2:
        d = np.diff(starts) * 1e6
        d = d[(d > 50) & (d < 5000)]
        if len(d):
            h, e = np.histogram(d, bins=np.arange(50, 5000, 10))
            k = np.argmax(h)
            print(f"intervalle le plus fréquent ~{e[k] + 5:.0f} us (PRF ~{1e6 / (e[k] + 5):.0f} Hz), {h[k]} fois")
        # activité par seconde
        sec = np.bincount(starts.astype(int), minlength=int(t[-1]) + 1)
        print("impulsions par seconde :", " ".join(str(v) for v in sec))

    fig, ax = plt.subplots(2, 1, figsize=(11, 6))
    dec = max(1, int(0.1 / (a.blk_us * 1e-6)))           # max par 100 ms
    m = len(pw) // dec * dec
    ax[0].plot(t[:m:dec], 10 * np.log10(pw[:m].reshape(-1, dec).max(axis=1) / med), lw=.8)
    ax[0].axhline(10 * np.log10(thr / med), color="r", ls="--", lw=.8, label="seuil")
    ax[0].set_xlabel("temps (s)"); ax[0].set_ylabel("puissance max / 100 ms (dB / médiane)")
    ax[0].set_title(os.path.basename(a.file) + " : recherche des impulsions NISAR"); ax[0].legend(); ax[0].grid(alpha=.3)
    if len(groups) > 2:
        ax[1].hist(np.diff(starts) * 1e6, bins=np.arange(0, 3000, 10))
        ax[1].set_xlabel("intervalle entre impulsions (us)"); ax[1].set_ylabel("nombre")
    ax[1].grid(alpha=.3)
    fig.tight_layout()
    out = a.png or os.path.splitext(a.file)[0] + "_impulsions.png"
    fig.savefig(out, dpi=120)
    print("figure :", out)


if __name__ == "__main__":
    main()
