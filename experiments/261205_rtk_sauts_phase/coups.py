#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
"""
Coups communs sur un canal RF : instants où au moins 2 satellites perdent leur signal ensemble
(|P| moyenné sur 5 ms < 40 % de la médiane), à partir d'un fichier pll_commun_*.npz.

    python3 coups.py pll_commun_XXs.npz t0
"""
import sys
import numpy as np


def events(a, t0, thr=0.4, w=5):
    sm = np.convolve(a, np.ones(w) / w, mode="same")
    low = sm < thr * np.median(a)
    low[:1000] = False                       # convergence
    ev, i = [], 0
    while i < len(a):
        if low[i]:
            j = i
            while j < len(a) and low[j]:
                j += 1
            ev.append((t0 + i * 1e-3, j - i))
            i = j + 50
        else:
            i += 1
    return ev


def main():
    z = np.load(sys.argv[1])
    t0 = float(sys.argv[2])
    per = {s: events(z[s][:, 1], t0) for s in z.files}
    dur = (min(z[s].shape[0] for s in z.files) - 1000) / 1000
    for s, ev in per.items():
        d = np.array([x[1] for x in ev]) if ev else np.array([0])
        print(f"{s}: {len(ev)} coups ({len(ev) / dur * 60:.1f}/min), durée médiane {np.median(d):.0f} ms")
    allt = sorted((t, s) for s, ev in per.items() for t, _ in ev)
    com, k = [], 0
    while k < len(allt):
        grp = [allt[k]]
        while k + 1 < len(allt) and allt[k + 1][0] - grp[0][0] < 0.004:
            k += 1
            grp.append(allt[k])
        if len({s for _, s in grp}) >= 2:
            com.append((round(grp[0][0], 3), len({s for _, s in grp})))
        k += 1
    print(f"coups communs (>= 2 satellites à 4 ms près) : {len(com)} en {dur:.0f} s = {len(com) / dur * 60:.1f}/min")
    print("  premiers :", com[:15])


if __name__ == "__main__":
    main()
