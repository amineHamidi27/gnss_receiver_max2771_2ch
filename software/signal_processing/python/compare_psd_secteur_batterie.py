#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Comparaison directe de la DSP de phase porteuse :
  - Sur secteur (chargeur branché)
  - Sur batterie (chargeur débranché)
Met en évidence la présence ou la disparition de la raie 50 Hz et de ses harmoniques (150, 250, 350 Hz).
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

G2_TAPS = {
    1: (2, 6), 2: (3, 7), 3: (4, 8), 4: (5, 9), 5: (1, 9), 6: (2, 10), 7: (1, 8), 8: (2, 9),
    9: (3, 10), 10: (2, 3), 11: (3, 4), 12: (5, 6), 13: (6, 7), 14: (7, 8), 15: (8, 9), 16: (9, 10),
    17: (1, 4), 18: (2, 5), 19: (3, 6), 20: (4, 7), 21: (5, 8), 22: (6, 9), 23: (1, 3), 24: (4, 6),
    25: (5, 7), 26: (6, 8), 27: (7, 9), 28: (8, 10), 29: (1, 6), 30: (2, 7), 31: (3, 8), 32: (4, 9)
}
F_L1, CHIP = 1575.42e6, 1.023e6

def ca_code(prn):
    g1, g2 = [1] * 10, [1] * 10
    out = []
    a, b = G2_TAPS[prn]
    for _ in range(1023):
        out.append(g1[9] ^ g2[a - 1] ^ g2[b - 1])
        g1 = [g1[2] ^ g1[9]] + g1[:9]
        g2 = [g2[1] ^ g2[2] ^ g2[5] ^ g2[7] ^ g2[8] ^ g2[9]] + g2[:9]
    return 1 - 2 * np.array(out, dtype=np.float32)

def extract_phase_residuals(file_path, prn, dop_init, fs=24e6, dur=2.5, toff=0.5):
    n_ms = int(fs / 1000)
    nblk = int(dur * 1000)
    code = ca_code(prn)
    rep = code[np.floor(np.arange(n_ms) * CHIP / fs).astype(int) % 1023]
    Rf = np.conj(np.fft.fft(rep))
    t = np.arange(n_ms) / fs

    raw = np.fromfile(file_path, np.int8, count=2 * (nblk + 1) * n_ms, offset=2 * int(toff * fs))
    x = (raw[0::2] - 1j * raw[1::2]).astype(np.complex64)

    best_p, best_dop, best_coff, best_sgn = -1, dop_init, 0, 1
    for sgn in (+1, -1):
        for fd in np.arange(dop_init - 150, dop_init + 151, 10):
            acc = np.zeros(n_ms)
            for k in range(5):
                seg = x[k * n_ms:(k + 1) * n_ms] * np.exp(-2j * np.pi * sgn * fd * (t + k * 1e-3))
                p = np.abs(np.fft.ifft(np.fft.fft(seg) * Rf)) ** 2
                acc += p
            pk = np.argmax(acc)
            if acc[pk] > best_p:
                best_p = acc[pk]
                best_dop = fd
                best_coff = pk
                best_sgn = sgn

    rate = CHIP * (1 + best_sgn * best_dop / F_L1)
    P = np.zeros(nblk, np.complex64)
    start = best_coff
    for k in range(nblk):
        if k % 20 == 0:
            cand = [start - 1, start, start + 1]
            p_cand = []
            for s in cand:
                chips = np.floor(((np.arange(n_ms) + k * n_ms - s) * rate / fs) % 1023).astype(int)
                carr = np.exp(-2j * np.pi * best_sgn * best_dop * (t + k * 1e-3))
                p_cand.append(abs(np.sum(x[k * n_ms:(k + 1) * n_ms] * code[chips] * carr)))
            start = cand[int(np.argmax(p_cand))]
        chips = np.floor(((np.arange(n_ms) + k * n_ms - start) * rate / fs) % 1023).astype(int)
        carr = np.exp(-2j * np.pi * best_sgn * best_dop * (t + k * 1e-3))
        P[k] = np.sum(x[k * n_ms:(k + 1) * n_ms] * code[chips] * carr)

    ph2 = np.unwrap(np.angle(P ** 2))
    tt = np.arange(nblk) * 1e-3
    fit = np.polyval(np.polyfit(tt, ph2, 3), tt)
    res = (ph2 - fit) / 2
    f = np.fft.rfftfreq(nblk, 1e-3)
    S = np.abs(np.fft.rfft(res * np.hanning(nblk))) ** 2
    return f[1:], S[1:], np.degrees(np.std(res))

def main():
    f_secteur = "experiments/261016_diagnostic_complet/03_L1L1_3s_ch1.bin"
    f_batterie = "experiments/261016_diagnostic_complet/10_batterie_4s_ch1.bin"
    out_png = "experiments/261016_diagnostic_complet/11_comparaison_secteur_vs_batterie_50Hz.png"

    fig, axes = plt.subplots(2, 1, figsize=(11, 8), sharex=True)
    fig.suptitle("Impact du Chargeur Secteur sur la Phase Porteuse (Bruit 50 Hz & Harmoniques)", fontsize=13, fontweight="bold")

    for idx, (prn, dop_sec, dop_bat) in enumerate([(20, 1701, 1353), (5, -777, -1475)]):
        print(f"Extraction DSP Phase pour PRN {prn}...")
        f_s, S_s, rms_s = extract_phase_residuals(f_secteur, prn, dop_sec, dur=2.0)
        f_b, S_b, rms_b = extract_phase_residuals(f_batterie, prn, dop_bat, dur=2.0)

        ax = axes[idx]
        ax.semilogy(f_s, S_s, color="tab:red", lw=1.2, alpha=0.85, label=f"Secteur branché (RMS = {rms_s:.1f}°)")
        ax.semilogy(f_b, S_b, color="tab:blue", lw=1.2, alpha=0.85, label=f"Batterie seule (RMS = {rms_b:.1f}°)")

        for h in [50, 150, 250, 350, 450]:
            ax.axvline(h, color="gray", ls=":", lw=0.8, alpha=0.7)
            if idx == 0:
                ax.text(h, ax.get_ylim()[1] if idx == 0 else 1e-1, f"{h} Hz", rotation=90, va="top", ha="right", fontsize=8, color="gray")

        ax.set_ylabel(r"DSP Phase $(\mathrm{rad}^2/\mathrm{Hz})$")
        ax.set_title(f"GPS PRN {prn} — Comparaison Spectrale Secteur vs Batterie")
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper right")

    axes[1].set_xlabel("Fréquence (Hz)")
    plt.tight_layout()
    plt.savefig(out_png, dpi=150)
    print(f"\nFigure enregistrée : {out_png}")

if __name__ == "__main__":
    main()
