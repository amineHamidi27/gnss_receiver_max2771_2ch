#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""Courbes du balayage (balayage_avec.csv, balayage_sans.csv) : réponse de chaque voie avec et sans
antenne, apport de l'antenne, verrouillage de la PLL du LO.

Raccord des gains : pour chaque gain, décalage = médiane de (dB au gain de référence - dB à ce gain)
sur les fréquences valides aux deux gains ; tout est ramené au gain de référence (commun aux deux
séries), ce qui évite de supposer 1 dB par pas de GAININ (pente mesurée 0,66 à 0,90 dB/pas le 261205).

    python3 trace_balayage.py [GAIN_REF=50]
"""
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from commun import HERE

DS = {1: (1160, 1290), 0: (1525, 1610)}          # plages LO de la fiche technique (MAX2771.pdf)
BANDES = {"L5/E5a": 1176.45, "E5b/B2I": 1207.14, "L2": 1227.60, "E6": 1278.75, "L1/E1": 1575.42, "B1I": 1561.098,
          "G1": 1602.0, "Iridium": 1621.25}


def lire(path):
    if not os.path.exists(path):
        return None
    d = np.genfromtxt(path, delimiter=",", names=True, dtype=None, encoding=None)
    return d


def raccord(d, ch, gref):
    """{f_lo: dB au gain gref} pour une voie ; renvoie aussi les décalages par gain."""
    s = d[d["ch"] == ch]
    gains = sorted(set(s["gain"]))
    tab = {g: {int(r["f_lo_MHz"]): r["power_dB"] for r in s[s["gain"] == g] if np.isfinite(r["power_dB"])}
           for g in gains}
    if gref not in tab:
        gref = max(gains)
    off = {gref: 0.0}
    todo = [g for g in gains if g != gref]
    while todo:
        progress = False
        for g in list(todo):
            for h in list(off):
                com = set(tab[g]) & set(tab[h])
                if len(com) >= 3:
                    off[g] = off[h] + float(np.median([tab[h][f] - tab[g][f] for f in com]))
                    todo.remove(g)
                    progress = True
                    break
        if not progress:
            break
    freqs = sorted(set(int(f) for f in s["f_lo_MHz"]))
    out = {}
    for f in freqs:
        v = [tab[g][f] + off[g] for g in off if f in tab[g]]
        if v:
            out[f] = float(np.mean(v))
    return out, off


def bord(fr, val, lvl, lo, hi):
    """Plage continue autour du maximum où val > max - lvl, dans [lo, hi]."""
    m = [(f, v) for f, v in zip(fr, val) if lo <= f <= hi and np.isfinite(v)]
    if not m:
        return None
    f, v = map(np.array, zip(*m))
    k = int(np.argmax(v))
    a = b = k
    while a > 0 and v[a - 1] > v[k] - lvl:
        a -= 1
    while b < len(v) - 1 and v[b + 1] > v[k] - lvl:
        b += 1
    return f[a], f[b], f[k], v[k]


def main(gref):
    avec, sans = lire(os.path.join(HERE, "balayage_avec.csv")), lire(os.path.join(HERE, "balayage_sans.csv"))
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    fig, axs = plt.subplots(3, 2, figsize=(15, 10), sharex="col", gridspec_kw={"height_ratios": [3, 2, 1]})
    for col, ch in enumerate((1, 2)):
        A, offa = raccord(avec, ch, gref) if avec is not None else ({}, {})
        S, offs = raccord(sans, ch, gref) if sans is not None else ({}, {})
        say(f"=== CH{ch} (LNA {'haut, J1' if ch == 1 else 'bas, J4'})")
        say(f"  décalages de gain (dB, ramenés au gain {gref}) : avec {', '.join(f'G{g}:{o:+.1f}' for g, o in sorted(offa.items()))}"
            f" ; sans {', '.join(f'G{g}:{o:+.1f}' for g, o in sorted(offs.items()))}")
        ax = axs[0, col]
        for D, lab, c in ((A, "avec antenne", "tab:blue"), (S, "sans antenne (entrée ouverte)", "tab:gray")):
            if D:
                f = np.array(sorted(D))
                ax.plot(f, [D[x] for x in f], "o-", ms=2.5, lw=1, color=c, label=lab)
        for lb, (a, b) in DS.items():
            ax.axvspan(a, b, color="tab:green", alpha=0.08, label="plage LO fiche technique" if lb == 1 else None)
        ax.axvline(1400, color="k", lw=0.6, ls=":")
        ax.set_ylabel(f"puissance (dB, réf. gain {gref})")
        ax.set_title(f"CH{ch} : réponse en fréquence (LOBAND 1 < 1400 MHz ≤ LOBAND 0)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7)
        ax = axs[1, col]
        com = sorted(set(A) & set(S))
        ap = [A[f] - S[f] for f in com]
        if com:
            ax.plot(com, ap, "o-", ms=2.5, color="tab:red")
            for name, fb in BANDES.items():
                ax.axvline(fb, color="tab:purple", lw=0.6, ls="--")
                ax.text(fb, max(ap), name, rotation=90, fontsize=6, va="top", ha="right", color="tab:purple")
            for lo, hi, nom in ((1100, 1400, "bande basse"), (1400, 1700, "bande haute")):
                for lvl in (3, 10):
                    r = bord(com, ap, lvl, lo, hi)
                    if r:
                        say(f"  apport de l'antenne, {nom} : max {r[3]:+.1f} dB à {r[2]} MHz ; à -{lvl} dB : {r[0]}–{r[1]} MHz")
        ax.set_ylabel("apport antenne (dB)")
        ax.grid(alpha=0.3)
        ax = axs[2, col]
        allp = np.concatenate([x[x["ch"] == ch] for x in (avec, sans) if x is not None])
        verrou = {}
        for r in allp:
            f = int(r["f_lo_MHz"])
            if not np.isfinite(r["tcxo_snr_dB"]):
                continue
            ok = r["tcxo_snr_dB"] > 15 and abs(r["tcxo_ecart_Hz"]) < 10
            seen = r["tcxo_snr_dB"] > 15
            prev = verrou.get(f, "absente")
            verrou[f] = "exacte" if ok or prev == "exacte" else ("décalée" if seen or prev == "décalée" else "absente")
        for etat, c, y in (("exacte", "tab:green", 2), ("décalée", "tab:red", 1), ("absente", "tab:gray", 0)):
            fx = [f for f, e in verrou.items() if e == etat]
            ax.plot(fx, [y] * len(fx), "|", ms=12, color=c, label=f"raie TCXO {etat}")
        ax.set_yticks([0, 1, 2], ["absente", "décalée", "exacte"])
        ax.set_xlabel("F_LO (MHz)")
        ax.set_ylim(-0.5, 2.5)
        ax.grid(alpha=0.3)
        for lb, (lo, hi) in ((1, (1100, 1400)), (0, (1400, 1700))):
            ex = sorted(f for f, e in verrou.items() if e == "exacte" and lo <= f < hi + (lb == 0))
            dc = sorted(f for f, e in verrou.items() if e == "décalée" and lo <= f < hi + (lb == 0))
            say(f"  PLL LOBAND {lb} : raie TCXO à la fréquence exacte de {ex[0] if ex else '-'} à {ex[-1] if ex else '-'} MHz "
                f"({len(ex)} points) ; raie décalée à : {dc if dc else 'aucun point'}")
    fig.tight_layout()
    out = os.path.join(HERE, "balayage_ch1_ch2.png")
    fig.savefig(out, dpi=120)
    open(os.path.join(HERE, "resultats_balayage.txt"), "w").write("\n".join(lines) + "\n")
    print(f"figure : {out}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 50)
