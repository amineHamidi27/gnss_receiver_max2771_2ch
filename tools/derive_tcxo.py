#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Erreur de fréquence et dérive du TCXO à partir du biais d'horloge GNSS (cours 6).

Le récepteur estime à chaque position son biais d'horloge dtr par rapport au temps GPS, porté par les
horloges atomiques des satellites. La pente de dtr en fonction du temps du récepteur (compté en
échantillons, donc en périodes du TCXO) donne l'erreur relative de fréquence du TCXO :
    y = d(dtr)/dt   (y > 0 : l'horloge du récepteur avance, TCXO trop rapide)

Entrée : journal Pocket SDR (pocket_trk -log ...), lignes
    $POS,time,year,month,day,hour,min,sec,lat,lon,hgt,Q,ns,stdn,stde,stdu,dtr
Sorties : erreur moyenne (ppb), dérive (ppb/min), pente par fenêtre, ADEV/MDEV de y, figure.

Usage :
  python3 tools/derive_tcxo.py session.log
  python3 tools/derive_tcxo.py session.log --win 60 --png derive_tcxo.png
"""

import argparse
import math

import numpy as np


def read_pos(path):
    t, dtr = [], []
    for line in open(path, errors="ignore"):
        if not line.startswith("$POS,"):
            continue
        f = line.strip().split(",")
        if len(f) < 17:
            continue
        t.append(float(f[1])); dtr.append(float(f[16]))
    return np.array(t), np.array(dtr)


def unjump(t, x, jump=1e-4):
    """Retire les sauts de biais (recalage de l'horloge du récepteur) : morceaux recollés bout à bout."""
    y = x.copy()
    d = np.diff(y)
    med = np.median(d) if len(d) else 0.0
    for i in np.where(np.abs(d - med) > jump)[0]:
        y[i+1:] -= d[i] - med
    return y


def adev_mdev(y, tau0, taus):
    """ADEV et MDEV à partir des fréquences relatives y échantillonnées toutes les tau0 s."""
    x = np.concatenate([[0.0], np.cumsum(y) * tau0])     # phase (s)
    out = []
    for m in taus:
        n = len(x)
        if n < 3 * m + 1:
            break
        d2 = x[2*m:] - 2 * x[m:-m] + x[:-2*m]
        adev = math.sqrt(np.mean(d2**2) / (2 * (m * tau0)**2))
        s = np.cumsum(np.concatenate([[0.0], d2]))
        if len(d2) >= m:
            md = (s[m:] - s[:-m])
            mdev = math.sqrt(np.mean(md**2) / (2 * m**2 * (m * tau0)**2))
        else:
            mdev = float("nan")
        out.append((m * tau0, adev, mdev))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", help="journal pocket_trk (-log)")
    ap.add_argument("--win", type=float, default=60.0, help="fenêtre pour la pente locale (s)")
    ap.add_argument("--png", default=None, help="figure de sortie")
    a = ap.parse_args()

    try:
        t, dtr = read_pos(a.log)
    except FileNotFoundError:
        raise SystemExit(f"{a.log} introuvable : donner le journal d'une session pocket_trk lancée avec -log <fichier>")
    if len(t) < 10:
        raise SystemExit(f"{a.log} : seulement {len(t)} lignes $POS, il faut une session avec position")
    dtr = unjump(t, dtr)
    tt = t - t[0]

    p = np.polyfit(tt, dtr, 2)                            # dtr = c2 t² + c1 t + c0
    y_mean = np.polyval(np.polyder(p), tt.mean())        # erreur de fréquence moyenne
    drift = 2 * p[0]                                     # dérive de fréquence (1/s)
    res = dtr - np.polyval(p, tt)

    print(f"{len(t)} positions sur {tt[-1]:.0f} s")
    print(f"erreur de fréquence moyenne du TCXO : {y_mean*1e9:+.1f} ppb = {y_mean*1e6:+.4f} ppm"
          f"  ({'trop rapide' if y_mean > 0 else 'trop lent'})")
    print(f"   soit {y_mean*24e6:+.2f} Hz à 24 MHz, {y_mean*1575.42e6:+.0f} Hz de Doppler commun à L1")
    print(f"dérive : {drift*60*1e9:+.2f} ppb/min ; résidu du biais après ajustement : {res.std()*1e9:.1f} ns rms")

    # pentes par fenêtre (variations de fréquence, ex. température)
    wins = []
    for s in np.arange(0, tt[-1] - a.win + 1e-9, a.win):
        k = (tt >= s) & (tt < s + a.win)
        if k.sum() >= 5:
            wins.append((s + a.win / 2, np.polyfit(tt[k], dtr[k], 1)[0]))
    if wins:
        print(f"pente par fenêtre de {a.win:.0f} s (ppb) : " + ", ".join(f"{y*1e9:+.0f}" for _, y in wins))

    # ADEV / MDEV de la fréquence (dtr échantillonné à intervalle régulier)
    tau0 = np.median(np.diff(t))
    y = np.diff(dtr) / np.diff(t)
    taus = [1, 2, 5, 10, 20, 50, 100, 200, 500]
    st = adev_mdev(y[np.isfinite(y)], tau0, taus)
    if st:
        print("tau (s)   ADEV        MDEV")
        for tau, ad, md in st:
            print(f"{tau:7.0f}   {ad:.2e}    {md:.2e}")

    if a.png:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 3, figsize=(15, 4.5))
        ax[0].plot(tt, (dtr - dtr[0]) * 1e6, ".", ms=2)
        ax[0].set_xlabel("temps (s)"); ax[0].set_ylabel("biais d'horloge - initial (µs)")
        ax[0].set_title(f"pente moyenne {y_mean*1e9:+.0f} ppb")
        if wins:
            w = np.array(wins); ax[1].plot(w[:, 0], w[:, 1] * 1e9, "o-")
        ax[1].set_xlabel("temps (s)"); ax[1].set_ylabel(f"erreur de fréquence (ppb, fenêtres {a.win:.0f} s)")
        ax[1].set_title(f"dérive {drift*60*1e9:+.2f} ppb/min")
        if st:
            s_ = np.array(st); ax[2].loglog(s_[:, 0], s_[:, 1], "o-", label="ADEV"); ax[2].loglog(s_[:, 0], s_[:, 2], "s-", label="MDEV")
            ax[2].legend()
        ax[2].set_xlabel("tau (s)"); ax[2].set_ylabel("écart d'Allan"); ax[2].grid(alpha=.3, which="both")
        for x in ax[:2]:
            x.grid(alpha=.3)
        fig.tight_layout(); fig.savefig(a.png, dpi=110)
        print(f"figure : {a.png}")


if __name__ == "__main__":
    main()
