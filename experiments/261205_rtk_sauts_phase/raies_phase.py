#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
"""
Phase des raies internes sur toute la capture RAW8 (blocs de 10 ms) : d'où viennent les sauts de phase ?

  raie TCXO  (CH1 66x24 = 1584 MHz, CH2 51x24 = 1224 MHz) : phase = 66 phi_TCXO - phi_LO
             -> un saut ici = la PLL du LO (MAX2771) bouge seule (le TCXO s'annule presque).
  raie FX2   (CH1 65,5 x f_FX2, CH2 51 x f_FX2) : phase = 65,5 phi_FX2 - phi_LO
             -> un saut ici sans saut sur la raie TCXO = le TCXO bouge (le quartz FX2 est indépendant).

    python3 raies_phase.py data/exp_261205_rtk/if_ch1ch2_raw8.bin [t0 durée]
Sorties : raies_phase.npz, raies_phase.png, liste des sauts.
"""
import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "../261205_banc_interieur"))
import raw8                                    # noqa: E402
from tcxo_raies import locate                  # noqa: E402

# ---- paramètres -----------------------------------------------------------
FS = raw8.FS
T_BLK = float(os.environ.get("T_BLK", "0.01"))  # bloc de démodulation (s)
CHUNK = 1.0                  # tranche lue (s)
HP_WIN = 1.0                 # fenêtre du polynôme retiré pour le passe-haut (s)
SAUT_DEG = 25.0              # seuil de saut sur la phase moyennée 100 ms (degrés)
TONES = [  # (canal, nom, fréquence en échantillons (Hz), demi-plage de recherche, suit la dérive ?)
    (1, "CH1 TCXO 1584", (26257 / 400 - 66) * FS, 0, False),
    (1, "CH1 FX2 1572,5", 1575.42e6 - 65.5 * 24.00795e6, 80e3, True),
    (2, "CH2 TCXO 1224", (1023 / 20 - 51) * FS, 0, False),
    (2, "CH2 FX2 1224,4", 1227.60e6 - 51 * 24.00795e6, 80e3, True),
]


SNR = {}


def run(path, t0, dur):
    nb = int(T_BLK * FS)
    nblk = int(CHUNK / T_BLK)
    st = []
    for ch, name, f0, half, drift in TONES:
        z = raw8.read(path, ch, t0, 1.0)
        f, snr = locate(z, f0, half)
        f = f if half else f0
        print(f"  {name} : {f/1e6:+.6f} MHz, SNR {snr:.1f} dB dans 1 Hz")
        SNR[name] = snr
        st.append(dict(ch=ch, name=name, f=f, drift=drift, phc=0.0, ph=[], fr=[], last=None))
    t = t0
    while t < t0 + dur - 1e-9:
        zs = {ch: raw8.read(path, ch, t, CHUNK) for ch in (1, 2)}
        for s in st:
            z = zs[s["ch"]][: nblk * nb].reshape(nblk, nb)
            m = np.arange(nb)
            base = np.exp(-2j * np.pi * s["f"] * m / FS).astype(np.complex64)
            v = z @ base
            blk_ph = s["phc"] + 2 * np.pi * s["f"] * np.arange(nblk) * nb / FS
            v = v * np.exp(-1j * blk_ph)
            a = np.angle(v)
            if s["last"] is not None:                        # continuité entre tranches
                a = np.concatenate([[s["last"]], a])
                a = np.unwrap(a)[1:]
            else:
                a = np.unwrap(a)
            s["ph"].append(a)
            s["fr"].append(s["f"])
            s["last"] = a[-1]
            s["phc"] = (s["phc"] + 2 * np.pi * s["f"] * nblk * nb / FS) % (2 * np.pi)
            if s["drift"]:                                   # recentrage (raies FX2 qui dérivent)
                tt = np.arange(nblk) * T_BLK
                df = np.polyfit(tt, a, 1)[0] / (2 * np.pi)
                s["f"] += df                                 # la phase résiduelle reste continue
        t += CHUNK
        if int(t - t0) % 60 == 0:
            print(f"  {t - t0:.0f} s", flush=True)
    out = {}
    for s in st:
        ph = np.concatenate(s["ph"])
        out[s["name"]] = ph
    return out


def highpass(ph):
    """Phase moins un polynôme d'ordre 2 glissant (fenêtres de HP_WIN, recouvrement 50 %)."""
    n = int(HP_WIN / T_BLK)
    t = np.arange(ph.size) * T_BLK
    res = np.zeros_like(ph)
    w = np.zeros_like(ph)
    for i in range(0, ph.size - n + 1, n // 2):
        sl = slice(i, i + n)
        p = np.polyfit(t[sl] - t[i], ph[sl], 2)
        res[sl] += ph[sl] - np.polyval(p, t[sl] - t[i])
        w[sl] += 1
    return res / np.maximum(w, 1)


def sauts(ph, t0):
    """Sauts : différence de la phase moyennée sur 100 ms avant / après chaque instant."""
    k = 10
    sm = np.convolve(ph, np.ones(k) / k, mode="valid")
    d = np.degrees(sm[k:] - sm[:-k])
    idx = np.where(np.abs(d) > SAUT_DEG)[0]
    ev, last = [], -1e9
    for i in idx:
        tt = t0 + (i + k) * T_BLK
        if tt - last > 0.5:
            j = i + np.argmax(np.abs(d[i:i + 50]))
            ev.append((round(t0 + (j + k) * T_BLK, 2), round(float(d[j]), 0)))
            last = tt
    return ev


def main():
    path = sys.argv[1]
    t0 = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
    dur = float(sys.argv[3]) if len(sys.argv) > 3 else np.floor(raw8.duration(path) - t0 - 1)
    print(f"{path} : {dur:.0f} s à partir de t = {t0:.0f} s")
    res = run(path, t0, dur)
    np.savez_compressed(os.path.join(HERE, f"raies_phase_{int(T_BLK*1e3)}ms.npz"), t0=t0, T=T_BLK, **res)
    fig, axs = plt.subplots(len(res), 1, figsize=(14, 2.4 * len(res)), sharex=True)
    for ax, (name, ph) in zip(axs, res.items()):
        hp = highpass(ph)
        t = t0 + np.arange(ph.size) * T_BLK
        sm = np.convolve(hp, np.ones(10) / 10, mode="same")
        ev = sauts(hp, t0)
        sig_th = np.degrees(1 / np.sqrt(2 * 10 ** (SNR[name] / 10) * T_BLK))
        print(f"{name:16s} bruit thermique attendu {sig_th:.1f}° (10 ms) ; phase passe-haut : {np.degrees(np.std(hp)):.1f}° rms (10 ms), "
              f"{np.degrees(np.std(sm)):.1f}° rms (100 ms) ; {len(ev)} sauts > {SAUT_DEG:.0f}° : {ev[:20]}")
        ax.plot(t, np.degrees(hp), lw=0.2, alpha=0.4)
        ax.plot(t, np.degrees(sm), lw=0.8)
        for tt, _ in ev:
            ax.axvline(tt, color="r", lw=0.5, alpha=0.6)
        ax.set_ylabel("°")
        ax.set_title(f"{name} : phase passe-haut ({len(ev)} sauts > {SAUT_DEG:.0f}°)", fontsize=9)
        ax.grid(alpha=0.3)
    axs[-1].set_xlabel("temps dans la capture (s)")
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, f"raies_phase_{int(T_BLK*1e3)}ms.png"), dpi=110)
    print("figure : raies_phase.png")


if __name__ == "__main__":
    main()
