#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Caractérisation d'une capture pocket_dump (INT8X2, I/Q entrelacés) sans signal GNSS utile
(carte à l'intérieur) : répartition des niveaux 2 bits, offset DC, équilibre I/Q,
DSP (forme du filtre IF, raies parasites), comparaison CH1 / CH2.

    python3 analyse_banc.py ch1.bin [ch2.bin ...]
"""
import sys
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ---- paramètres -----------------------------------------------------------
FS = 24e6           # fréquence d'échantillonnage (Hz)
T_OFF = 1.0         # début de lecture (s), évite le transitoire de l'AGC
T_LEN = 0.5         # durée lue (s) -> 12 Méch., 24 Mo par canal
NFFT = 8192         # résolution DSP : 24e6/8192 = 2.9 kHz
SPUR_DB = 6.0       # seuil de détection d'une raie au-dessus du plancher local (dB)
OUT_DIR = os.path.dirname(os.path.abspath(__file__))


def load_iq(path):
    """Lit T_LEN s à partir de T_OFF ; renvoie I, Q (int8) et le signal complexe."""
    n = int(T_LEN * FS)
    raw = np.fromfile(path, dtype=np.int8, count=2 * n, offset=2 * int(T_OFF * FS))
    i, q = raw[0::2], raw[1::2]
    return i, q, i.astype(np.float32) + 1j * q.astype(np.float32)


def level_stats(x):
    vals, cnt = np.unique(x, return_counts=True)
    return {int(v): c / x.size for v, c in zip(vals, cnt)}


def welch_psd(x):
    """DSP de Welch (fenêtre de Hann, recouvrement 50 %), centrée, en dB."""
    win = np.hanning(NFFT).astype(np.float32)
    step = NFFT // 2
    nseg = (x.size - NFFT) // step
    acc = np.zeros(NFFT)
    for k in range(nseg):
        seg = x[k * step:k * step + NFFT] * win
        acc += np.abs(np.fft.fft(seg)) ** 2
    psd = np.fft.fftshift(acc / nseg)
    f = np.fft.fftshift(np.fft.fftfreq(NFFT, 1 / FS))
    return f, 10 * np.log10(psd / psd.max() + 1e-20)


def find_spurs(f, p):
    """Raies : bins au-dessus de la médiane glissante (±50 bins) de plus de SPUR_DB."""
    k = 101
    pad = np.pad(p, k // 2, mode="edge")
    floor = np.array([np.median(pad[j:j + k]) for j in range(p.size)])
    ex = p - floor
    idx = [j for j in range(1, p.size - 1)
           if ex[j] > SPUR_DB and ex[j] >= ex[j - 1] and ex[j] >= ex[j + 1]]
    return sorted(((f[j], ex[j]) for j in idx), key=lambda t: -t[1])


def analyse(path):
    name = os.path.basename(path).replace(".bin", "")
    i, q, z = load_iq(path)
    res = {"name": name}
    res["lev_i"], res["lev_q"] = level_stats(i), level_stats(q)
    res["dc_i"], res["dc_q"] = float(i.mean()), float(q.mean())
    pi, pq = float(np.var(i)), float(np.var(q))
    res["amp_db"] = 10 * np.log10(pi / pq)
    # déphasage I/Q : sin(phi) = <I.Q> / sqrt(<I²><Q²>) (0 pour un démodulateur parfait)
    res["phase_deg"] = float(np.degrees(np.arcsin(
        np.mean((i - i.mean()) * (q - q.mean())) / np.sqrt(pi * pq))))
    # réjection d'image correspondant au déséquilibre mesuré
    g = 10 ** (res["amp_db"] / 20)
    ph = np.radians(res["phase_deg"])
    res["irr_db"] = 10 * np.log10((1 + 2 * g * np.cos(ph) + g * g) /
                                  (1 - 2 * g * np.cos(ph) + g * g))
    res["f"], res["psd"] = welch_psd(z - z.mean())
    res["spurs"] = find_spurs(res["f"], res["psd"])
    # largeur de bande à -3 dB autour du maximum lissé
    sm = np.convolve(res["psd"], np.ones(65) / 65, mode="same")
    above = res["f"][sm > sm.max() - 3]
    res["bw3"] = (above.min(), above.max())
    return res


def report(r):
    print(f"\n=== {r['name']}")
    for ax in ("i", "q"):
        lv = r[f"lev_{ax}"]
        txt = "  ".join(f"{v:+d}:{p*100:5.1f}%" for v, p in lv.items())
        print(f"  niveaux {ax.upper()} : {txt}")
    print(f"  DC  I={r['dc_i']:+.3f}  Q={r['dc_q']:+.3f}  (LSB, idéal 0)")
    print(f"  I/Q amplitude {r['amp_db']:+.2f} dB, phase {r['phase_deg']:+.2f}°, "
          f"réjection d'image équivalente {r['irr_db']:.1f} dB")
    print(f"  bande -3 dB (lissée) : {r['bw3'][0]/1e6:+.2f} … {r['bw3'][1]/1e6:+.2f} MHz")
    print(f"  raies > {SPUR_DB:.0f} dB au-dessus du plancher : {len(r['spurs'])}")
    for fr, ex in r["spurs"][:12]:
        print(f"     {fr/1e6:+9.4f} MHz  +{ex:5.1f} dB")


def plot(results):
    n = len(results)
    fig, axs = plt.subplots(n, 2, figsize=(14, 4 * n), squeeze=False,
                            gridspec_kw={"width_ratios": [3, 1]})
    for row, r in enumerate(results):
        ax = axs[row][0]
        ax.plot(r["f"] / 1e6, r["psd"], lw=0.6)
        for fr, ex in r["spurs"][:12]:
            ax.annotate(f"{fr/1e6:+.3f}", (fr / 1e6, r["psd"][np.argmin(abs(r['f'] - fr))]),
                        fontsize=7, color="r")
        ax.set_title(f"{r['name']} : DSP (réf. max, Welch NFFT={NFFT})")
        ax.set_xlabel("fréquence bande de base (MHz)")
        ax.set_ylabel("dB")
        ax.grid(alpha=0.3)
        ax = axs[row][1]
        lv_i, lv_q = r["lev_i"], r["lev_q"]
        keys = sorted(set(lv_i) | set(lv_q))
        x = np.arange(len(keys))
        ax.bar(x - 0.2, [lv_i.get(k, 0) * 100 for k in keys], 0.4, label="I")
        ax.bar(x + 0.2, [lv_q.get(k, 0) * 100 for k in keys], 0.4, label="Q")
        ax.set_xticks(x, [str(k) for k in keys])
        ax.set_title("niveaux ADC (%)")
        ax.legend()
    fig.tight_layout()
    out = os.path.join(OUT_DIR, "banc_dsp_niveaux.png")
    fig.savefig(out, dpi=120)
    print(f"\nfigure : {out}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    results = [analyse(p) for p in sys.argv[1:]]
    for r in results:
        report(r)
    plot(results)
