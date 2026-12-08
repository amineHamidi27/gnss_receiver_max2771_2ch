#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""Santé des deux voies avec la conf de l'appli (capture pocket_dump INT8X2, I/Q) :
niveaux 2 bits, DC, équilibre I/Q, forme du filtre IF (-3 / -10 dB), raies parasites identifiées
(famille TCXO n x 24 MHz ou quartz du FX2 k x 12,004 MHz), débit USB.

Convention Pocket SDR (spectre inversé, vérifiée le 261205) : F_RF = F_LO - f_échantillons.

    python3 sante.py CONF ch1.bin ch2.bin DUREE_DEMANDEE_S
"""
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from commun import FS, F_FX2, HERE, read_conf, f_lo, load_iq

T_OFF, T_LEN = 1.0, 2.0        # s : évite le transitoire AGC/PLL, 2 s analysées
NFFT = 16384                   # 1,46 kHz par case
SPUR_DB = 6.0                  # raie = case au-dessus du plancher local de plus de 6 dB
FBW_MHZ = {0: 2.5, 1: 8.7, 2: 4.2, 3: 23.4, 4: 36.0, 7: 16.4}


def welch(z):
    w = np.hanning(NFFT).astype(np.float32)
    acc = np.zeros(NFFT)
    k = 0
    for s in range(0, z.size - NFFT, NFFT // 2):
        acc += np.abs(np.fft.fft(z[s:s + NFFT] * w)) ** 2
        k += 1
    return np.fft.fftshift(np.fft.fftfreq(NFFT, 1 / FS)), np.fft.fftshift(acc / k)


def famille(f_rf):
    """Origine probable d'une raie à f_rf (Hz)."""
    n = f_rf / FS
    if abs(n - round(n)) * FS < 3e3:
        return f"TCXO {round(n)}x24"
    m = 2 * f_rf / F_FX2
    if abs(m - round(m)) * F_FX2 / 2 < 20e3:
        return f"FX2 {round(m) / 2:g}x24,008"
    return "?"


def analyse(path, lo, fbw):
    z = load_iq(path, T_OFF, T_LEN)
    i, q = z.real, z.imag
    r = {"lo": lo, "fbw": fbw}
    r["lev"] = {ax: {int(v): float(np.mean(x == v)) for v in (-3, -1, 1, 3)} for ax, x in (("I", i), ("Q", q))}
    r["dc"] = (float(i.mean()), float(q.mean()))
    pi, pq = float(np.var(i)), float(np.var(q))
    r["amp_db"] = 10 * np.log10(pi / pq)
    r["phase_deg"] = float(np.degrees(np.arcsin(np.mean((i - i.mean()) * (q - q.mean())) / np.sqrt(pi * pq))))
    g, ph = 10 ** (r["amp_db"] / 20), np.radians(r["phase_deg"])
    r["irr_db"] = 10 * np.log10((1 + 2 * g * np.cos(ph) + g * g) / (1 - 2 * g * np.cos(ph) + g * g))
    f, p = welch(z - z.mean())
    r["f"], r["psd"] = f, 10 * np.log10(p / p.max())
    # filtre : DSP lissée (efface les raies), plancher de quantification (|f| > 11 MHz) retiré
    sm = np.convolve(p, np.ones(61) / 61, mode="same")
    floor = np.median(sm[np.abs(f) > 11e6])
    s = np.maximum(sm - floor, 1e-30)
    db = 10 * np.log10(s / s[np.abs(f) < 11e6].max())
    r["bande"] = {}
    for lvl in (3, 10):
        m = f[(db > -lvl) & (np.abs(f) < 11.5e6)]
        r["bande"][lvl] = (m.min(), m.max())
    inb = np.abs(f) < 0.25 * fbw * 1e6
    r["in_out_db"] = 10 * np.log10(np.median(sm[inb]) / floor)
    # raies : médiane glissante sur ±50 cases
    k = 101
    pad = np.pad(r["psd"], k // 2, mode="edge")
    loc = np.array([np.median(pad[j:j + k]) for j in range(f.size)])
    ex = r["psd"] - loc
    idx = [j for j in range(1, f.size - 1) if ex[j] > SPUR_DB and ex[j] >= ex[j - 1] and ex[j] >= ex[j + 1]]
    r["raies"] = sorted(((f[j], ex[j], lo - f[j], famille(lo - f[j])) for j in idx), key=lambda t: -t[1])
    return r


def main(conf, files, t_req):
    c = read_conf(conf)
    res = []
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    for ch, path in enumerate(files, start=1):
        sec = c[f"CH{ch}"]
        r = analyse(path, f_lo(sec), FBW_MHZ[sec["FBW"]])
        r["ch"] = ch
        r["debit"] = os.path.getsize(path) / 2 / t_req
        res.append(r)
        say(f"=== CH{ch}  F_LO {r['lo'] / 1e6:.3f} MHz, filtre {r['fbw']} MHz, GAININ {sec['GAININ']} (AGC {'coupé' if sec['AGCMODE'] == 2 else 'actif'})")
        say(f"  débit USB : {r['debit'] / 1e6:.4f} Méch/s ({os.path.getsize(path) / 1e6:.0f} Mo pour {t_req:g} s demandées)")
        for ax in ("I", "Q"):
            say(f"  niveaux {ax} : " + "  ".join(f"{v:+d}:{100 * pv:5.1f}%" for v, pv in r["lev"][ax].items()))
        say(f"  DC I {r['dc'][0]:+.3f}  Q {r['dc'][1]:+.3f} LSB ; I/Q {r['amp_db']:+.2f} dB, {r['phase_deg']:+.2f}° "
            f"(réjection d'image {r['irr_db']:.0f} dB)")
        for lvl, (a, b) in r["bande"].items():
            say(f"  bande -{lvl} dB : {a / 1e6:+.2f} … {b / 1e6:+.2f} MHz (largeur {(b - a) / 1e6:.1f} MHz, "
                f"RF {(r['lo'] - b) / 1e6:.2f} … {(r['lo'] - a) / 1e6:.2f} MHz)")
        say(f"  bruit dans la bande / plancher de quantification : {r['in_out_db']:.1f} dB")
        say(f"  raies > {SPUR_DB:.0f} dB : {len(r['raies'])} ; les 10 plus fortes :")
        for fb, e, frf, fam in r["raies"][:10]:
            say(f"     f_éch {fb / 1e6:+8.4f} MHz  RF {frf / 1e6:10.4f} MHz  +{e:4.1f} dB  {fam}")
    open(os.path.join(HERE, "resultats_sante.txt"), "w").write("\n".join(lines) + "\n")
    plot(res)


def plot(res):
    fig, axs = plt.subplots(len(res), 2, figsize=(14, 4.2 * len(res)), squeeze=False,
                            gridspec_kw={"width_ratios": [3, 1]})
    for row, r in enumerate(res):
        ax = axs[row][0]
        ax.plot(r["f"] / 1e6, r["psd"], lw=0.5)
        for lvl, col in ((3, "tab:green"), (10, "tab:orange")):
            a, b = r["bande"][lvl]
            ax.axvspan(a / 1e6, b / 1e6, color=col, alpha=0.08, label=f"bande -{lvl} dB")
        for fb, e, frf, fam in r["raies"][:8]:
            ax.annotate(f"{frf / 1e6:.3f}\n{fam}", (fb / 1e6, r["psd"][np.argmin(abs(r['f'] - fb))]),
                        fontsize=6, color="r", ha="center")
        ax.set_title(f"CH{r['ch']} (LO {r['lo'] / 1e6:.1f} MHz, filtre {r['fbw']} MHz) : DSP, raies annotées en RF (MHz)")
        ax.set_xlabel("fréquence dans les échantillons (MHz)  —  RF = F_LO − f")
        ax.set_ylabel("dB (réf. max)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, loc="lower center")
        ax = axs[row][1]
        x = np.arange(4)
        for d, axn in ((-0.2, "I"), (0.2, "Q")):
            ax.bar(x + d, [100 * r["lev"][axn][v] for v in (-3, -1, 1, 3)], 0.4, label=axn)
        ax.set_xticks(x, ["-3", "-1", "+1", "+3"])
        ax.axhline(16.7, color="gray", ls=":", lw=0.8)
        ax.set_title("niveaux ADC (%)")
        ax.legend()
    fig.tight_layout()
    out = os.path.join(HERE, "sante_dsp_niveaux.png")
    fig.savefig(out, dpi=120)
    print(f"figure : {out}")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:4], float(sys.argv[4]))
