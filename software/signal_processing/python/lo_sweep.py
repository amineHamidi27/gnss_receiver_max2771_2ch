#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Balayage du LO d'un canal MAX2771 à gain PGA fixe (AGC coupé) : mesure la puissance
reçue en fonction de la fréquence -> réponse antenne active + LNA + filtres.

La puissance est estimée à partir des échantillons 2 bits : avec un seuil fixe T,
P(|x| = 3) = erfc(T / (sigma*sqrt(2)))  =>  sigma/T = 1 / (sqrt(2) * erfcinv(p)).
Valable pour 2 % < p < 45 % ; hors de cette plage, ajuster --gain.
Les largeurs de filtre disponibles sont 2.5, 8.7, 4.2, 23.4, 36 et 16.4 MHz.

Usage :
  python3 lo_sweep.py --ch 2 --start 1150 --stop 1620 --step 10 --gain 40 --bw 8.7
"""
import argparse
import os
import re
import subprocess
import tempfile

import numpy as np
from scipy.special import erfcinv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
DEFAULT_CONF = os.path.join(ROOT, "software/configs/pocketsdr/pocket_board_L1L5_24MHz.conf")
PSDR = os.environ.get("PSDR", os.path.expanduser("~/Desktop/PocketSDR-master/PocketSDR"))
DUMP = os.path.join(PSDR, "app/pocket_dump/pocket_dump")

GPS_BANDS = {"L5/E5a": 1176.45, "E5b": 1207.14, "L2": 1227.60, "E6": 1278.75, "L1/E1": 1575.42, "G1": 1602.0}
FILTER_BW = {2.5: 0, 8.7: 1, 4.2: 2, 23.4: 3, 36.0: 4, 16.4: 7}


def make_conf(base, ch, overrides):
    """Copie la conf de base en remplaçant des champs dans la section [CHn]."""
    out, sec = [], None
    for line in open(base):
        m = re.match(r"\[(CH\d)\]", line)
        if m:
            sec = m.group(1)
        k = line.split("=")[0].strip()
        if sec == f"CH{ch}" and k in overrides:
            line = f"{k:<16}= {overrides[k]:>7}\n"
        out.append(line)
    return "".join(out)


def lo_regs(f_mhz, fref=24.0, rdiv=240):
    ndiv = int(round(f_mhz * rdiv / fref))
    return ndiv, rdiv, fref * ndiv / rdiv


def power_db(path):
    x = np.fromfile(path, dtype=np.int8).astype(np.int16)
    x = x[len(x) // 4:]  # ignorer le début (PLL / AGC)
    p = np.mean(np.abs(x) == 3)
    if not 0.005 < p < 0.495:
        return p, float("nan")
    return p, 20 * np.log10(1.0 / (np.sqrt(2) * erfcinv(p)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ch", type=int, default=2)
    ap.add_argument("--start", type=float, default=1150)
    ap.add_argument("--stop", type=float, default=1620)
    ap.add_argument("--step", type=float, default=10)
    ap.add_argument("--gain", type=int, default=40, help="GAININ fixe (0-63, ~1 dB/pas)")
    ap.add_argument("--lna", type=int, default=None, help="LNAMODE forcé (0 haut, 1 bas)")
    ap.add_argument("--conf", default=DEFAULT_CONF, help="configuration MAX2771 de base")
    ap.add_argument("--bw", type=float, choices=FILTER_BW, default=4.2,
                    help="largeur du filtre IF en MHz (valeurs MAX2771, défaut 4.2)")
    ap.add_argument("--tsec", type=float, default=0.4)
    ap.add_argument("--png", default=os.path.join(ROOT, "lo_sweep.png"))
    a = ap.parse_args()

    tmp = tempfile.mkdtemp()
    freqs, pw, pp = [], [], []
    for f in np.arange(a.start, a.stop + 1e-9, a.step):
        ndiv, rdiv, flo = lo_regs(f)
        low = flo < 1400
        lna = a.lna if a.lna is not None else (1 if low else 0)
        ov = {"NDIV": ndiv, "RDIV": rdiv, "FDIV": 0, "INT_PLL": 1, "LOBAND": 1 if low else 0,
              "LNAMODE": lna, "MIXERMODE": lna, "AGCMODE": 2, "GAININ": a.gain,
              "FBW": FILTER_BW[a.bw], "FCENX": 0, "FCEN": 0}
        conf = os.path.join(tmp, "sweep.conf")
        open(conf, "w").write(make_conf(a.conf, a.ch, ov))
        files = [os.path.join(tmp, f"ch{i}.bin") for i in (1, 2)]
        subprocess.run([DUMP, "-t", str(a.tsec), "-q", "-c", conf] + files,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        p, db = power_db(files[a.ch - 1])
        freqs.append(flo); pw.append(db); pp.append(p)
        print(f"F_LO={flo:8.2f} MHz  LNA={'bas ' if lna else 'haut'}  P(|x|=3)={100*p:5.1f} %  puissance={db:+6.2f} dB")

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(freqs, pw, "o-", ms=3)
    for name, f in GPS_BANDS.items():
        if a.start <= f <= a.stop:
            ax.axvline(f, color="gray", ls="--", lw=0.8)
            ax.text(f, ax.get_ylim()[1], name, rotation=90, va="top", ha="right", fontsize=8)
    ax.set_xlabel("F_LO (MHz)")
    ax.set_ylabel("puissance relative (dB)")
    ax.set_title(f"Balayage CH{a.ch}, gain PGA fixe = {a.gain}, filtre {a.bw:g} MHz")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(a.png, dpi=110)
    print(f"figure : {a.png}")


if __name__ == "__main__":
    main()
