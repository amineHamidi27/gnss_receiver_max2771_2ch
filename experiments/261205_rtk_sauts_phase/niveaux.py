#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
"""
Niveaux ADC sur toute la capture RAW8 : P(|x| = 3) par bloc de 10 ms, CH1 et CH2.
Un saut de gain de l'AGC, un brouilleur impulsionnel ou une coupure se voient ici.
P(|x|=3) = erfc(T / (sigma sqrt 2)) : ~ 32 % au réglage nominal de l'AGC.

    python3 niveaux.py data/exp_261205_rtk/if_ch1ch2_raw8.bin
Sorties : niveaux.npz, niveaux.png, événements > SEUIL.
"""
import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
FS = 24e6
T_BLK = 0.01
CHUNK = 10.0
SEUIL = 3.0       # points de pourcentage d'écart à la médiane glissante (10 s)

# octet RAW8 -> |x| = 3 pour CH1 I, CH1 Q, CH2 I, CH2 Q (codes 1 et 3 = ±3 : bit bas du code 2 bits)
B = np.arange(256)
BIG = np.stack([((B >> s) & 1) > 0 for s in (0, 2, 4, 6)]).astype(np.float32)   # 4 x 256


def main(path):
    n = os.path.getsize(path)
    nb = int(T_BLK * FS)
    out = []
    t = 0.0
    while (t + CHUNK) * FS <= n:
        raw = np.fromfile(path, dtype=np.uint8, count=int(CHUNK * FS), offset=int(t * FS))
        h = np.stack([np.bincount(blk, minlength=256) for blk in raw.reshape(-1, nb)])  # (nblk, 256)
        out.append(h @ BIG.T / nb)
        t += CHUNK
    p = np.concatenate(out) * 100                    # % , colonnes CH1I CH1Q CH2I CH2Q
    tt = np.arange(p.shape[0]) * T_BLK
    np.savez_compressed(os.path.join(HERE, "niveaux.npz"), t=tt, p=p)
    names = ["CH1 I", "CH1 Q", "CH2 I", "CH2 Q"]
    fig, axs = plt.subplots(2, 1, figsize=(14, 6), sharex=True)
    for k, nm in enumerate(names):
        x = p[:, k]
        med = np.convolve(x, np.ones(1000) / 1000, mode="same")
        dev = x - med
        ev = tt[np.abs(dev) > SEUIL]
        evs = [round(float(e), 2) for i, e in enumerate(ev) if i == 0 or e - ev[i - 1] > 0.5]
        print(f"{nm} : moyenne {x.mean():.1f} %, écart-type 10 ms {x.std():.2f} %, min {x.min():.1f}, max {x.max():.1f} ; "
              f"{len(evs)} événements > {SEUIL} pts : {evs[:30]}")
        axs[k // 2].plot(tt, x, lw=0.3, label=nm)
    for ax, ch in zip(axs, ("CH1 (L1)", "CH2 (L2)")):
        ax.set_ylabel("P(|x|=3) %")
        ax.set_title(ch, fontsize=9)
        ax.legend(fontsize=7)
        ax.grid(alpha=0.3)
    axs[-1].set_xlabel("temps dans la capture (s)")
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "niveaux.png"), dpi=110)


if __name__ == "__main__":
    main(sys.argv[1])
