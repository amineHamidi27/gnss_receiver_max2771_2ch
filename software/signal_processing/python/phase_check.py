#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Mesure de la stabilité de phase porteuse d'un satellite GPS L1 C/A dans une
capture pocket_dump (INT8X2), en boucle ouverte, sans PLL :
  - corrélation prompt toutes les 1 ms (code + Doppler issus de pocket_acq),
  - suivi du code par recherche locale toutes les 20 ms,
  - bits de navigation supprimés par élévation au carré (phase 2*phi),
  - phase résiduelle autour d'une trajectoire lisse (polynôme ordre 3).
Un récepteur lit les bits correctement si la phase résiduelle reste
de l'ordre de quelques degrés ; au-delà de ~20 deg rms la PLL décroche.

Usage :
  python3 phase_check.py data/raw/capture_ch1.bin --prn 5 --dop -2464 --coff 0.74129
"""
import argparse
import os

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

G2_TAPS = {1: (2, 6), 2: (3, 7), 3: (4, 8), 4: (5, 9), 5: (1, 9), 6: (2, 10), 7: (1, 8), 8: (2, 9),
           9: (3, 10), 10: (2, 3), 11: (3, 4), 12: (5, 6), 13: (6, 7), 14: (7, 8), 15: (8, 9), 16: (9, 10),
           17: (1, 4), 18: (2, 5), 19: (3, 6), 20: (4, 7), 21: (5, 8), 22: (6, 9), 23: (1, 3), 24: (4, 6),
           25: (5, 7), 26: (6, 8), 27: (7, 9), 28: (8, 10), 29: (1, 6), 30: (2, 7), 31: (3, 8), 32: (4, 9)}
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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--prn", type=int, required=True)
    ap.add_argument("--dop", type=float, required=True, help="Doppler pocket_acq (Hz)")
    ap.add_argument("--coff", type=float, default=0.0, help="ignoré (acquisition locale)")
    ap.add_argument("--fs", type=float, default=None, help="Hz (défaut : F_S du .tag)")
    ap.add_argument("--fi", type=float, default=None, help="FI en MHz pour une capture I seul (défaut : 2 si IQ=1)")
    ap.add_argument("--dur", type=float, default=4.0)
    ap.add_argument("--toff", type=float, default=1.0, help="début (s) — même valeur que -toff de pocket_acq")
    ap.add_argument("--png", default=None)
    a = ap.parse_args()

    tag = {}
    if os.path.exists(a.file + ".tag"):
        for line in open(a.file + ".tag"):
            if "=" in line:
                k, v = line.split("=", 1); tag[k.strip()] = v.strip()
    fs = a.fs or float(tag.get("F_S", 24)) * 1e6
    iq = int(tag.get("IQ", 2))
    n_ms, nblk = int(fs / 1000), int(a.dur * 1000)
    if iq == 2:
        raw = np.fromfile(a.file, np.int8, count=2 * (nblk + 1) * n_ms, offset=2 * int(a.toff * fs))
        x = (raw[0::2] - 1j * raw[1::2]).astype(np.complex64)   # I - jQ: the MAX2771 spectrum is mirrored: Pocket SDR reads INT8X2 files as I - jQ (sdr_rcv.c, 'Q-inverted')
    else:  # I seul à FI : ramené en bande de base par mélange numérique
        fi = (a.fi if a.fi is not None else 2.0) * 1e6
        raw = np.fromfile(a.file, np.int8, count=(nblk + 1) * n_ms, offset=int(a.toff * fs)).astype(np.float32)
        x = (raw * np.exp(-2j * np.pi * fi * np.arange(len(raw)) / fs)).astype(np.complex64)
    code = ca_code(a.prn)
    t = np.arange(n_ms) / fs

    def prompt(k, start, fd, sgn, csgn):
        """corrélation 1 ms du bloc k ; start = position (échantillons) du début de code."""
        seg = x[k * n_ms: (k + 1) * n_ms]
        rate = CHIP * (1 + sgn * fd / F_L1)
        chips = np.floor(((np.arange(n_ms) + k * n_ms - start) * rate / fs) % 1023).astype(int)
        carr = np.exp(-2j * np.pi * csgn * fd * (t + k * 1e-3))
        return np.sum(seg * code[chips] * carr)

    # acquisition FFT locale (10 ms non cohérents) : signe porteuse, Doppler fin, phase de code
    rep = code[np.floor(np.arange(n_ms) * CHIP / fs).astype(int) % 1023]
    Rf = np.conj(np.fft.fft(rep))
    best = None
    for csgn in (+1, -1):
        for fd in np.arange(a.dop - 250, a.dop + 251, 25):
            acc = np.zeros(n_ms)
            for k in range(10):
                seg = x[k * n_ms:(k + 1) * n_ms] * np.exp(-2j * np.pi * csgn * fd * (t + k * 1e-3))
                acc += np.abs(np.fft.ifft(np.fft.fft(seg) * Rf)) ** 2
            i = int(np.argmax(acc)); r = acc[i] / np.mean(acc)
            if best is None or r > best[0]:
                best = (r, csgn, fd, i)
    _, csgn, fd_acq, start0 = best
    print(f"  acquisition locale : pic/moyenne = {best[0]:.0f}, Doppler {fd_acq:.0f} Hz, code à l'échantillon {start0}")
    a.dop = fd_acq
    # signe du Doppler de code : garder celui qui tient la corrélation sur toute la durée
    best = None
    for sgn in (+1, -1):
        p = [max(abs(prompt(k, start0 + d, a.dop, sgn, csgn)) for d in range(-3, 4)) for k in range(0, nblk, 250)]
        if best is None or np.mean(p) > best[0]:
            best = (np.mean(p), sgn)
    sgn = best[1]

    P = np.zeros(nblk, np.complex64)
    start = start0
    for k in range(nblk):
        if k % 20 == 0:   # recherche locale du code (±1 échantillon)
            cand = [start - 1, start, start + 1]
            start = cand[int(np.argmax([abs(prompt(k, s, a.dop, sgn, csgn)) for s in cand]))]
        P[k] = prompt(k, start, a.dop, sgn, csgn)

    amp = np.abs(P)
    snr_db = 10 * np.log10(np.mean(amp) ** 2 / np.var(amp) + 1e-9)
    ph2 = np.unwrap(np.angle(P ** 2))           # 2*phi, insensible aux bits
    tt = np.arange(nblk) * 1e-3
    fit = np.polyval(np.polyfit(tt, ph2, 3), tt)
    res = (ph2 - fit) / 2                       # phase porteuse résiduelle (rad)
    rms = np.degrees(np.std(res))
    # PLI qu'aurait une PLL idéale de bande ~10 Hz (phase moyennée sur 50 ms)
    k = 50
    smooth = np.convolve(ph2, np.ones(k) / k, mode="same") / 2
    Pr = P * np.exp(-1j * smooth)
    pli = np.mean((Pr.real ** 2 - Pr.imag ** 2)[k:-k]) / np.mean(np.abs(Pr[k:-k]) ** 2)
    df = np.diff(ph2) / 2
    jumps = np.sum(np.abs(df - np.median(df)) > np.radians(60))

    print(f"PRN {a.prn}  Doppler {a.dop:.0f} Hz  signe porteuse {csgn:+d} code {sgn:+d}  durée {a.dur:.1f} s")
    print(f"  amplitude prompt : SNR(1 ms) = {snr_db:.1f} dB")
    print(f"  dérive de fréquence (fit) : {np.polyfit(tt, ph2, 3)[2]/(4*np.pi):+.2f} Hz/s")
    print(f"  phase résiduelle rms      : {rms:.1f} deg   (bon : < 10 deg ; PLL décroche vers 20-30 deg)")
    print(f"  sauts de phase > 60 deg en 1 ms : {jumps}")
    print(f"  PLI d'une PLL idéale 10 Hz : {pli:.2f}   (seuil Pocket SDR 0.25, verrouillé ≈ 0.8-1)")

    fig, ax = plt.subplots(3, 1, figsize=(10, 8))
    ax[0].plot(tt, amp, lw=0.5); ax[0].set_ylabel("|prompt|")
    ax[1].plot(tt, np.degrees(res), lw=0.5); ax[1].set_ylabel("phase résiduelle (deg)")
    f = np.fft.rfftfreq(nblk, 1e-3); S = np.abs(np.fft.rfft(res * np.hanning(nblk))) ** 2
    ax[2].semilogy(f[1:], S[1:], lw=0.6); ax[2].set_xlabel("fréquence (Hz)"); ax[2].set_ylabel("DSP phase")
    ax[1].set_xlabel("temps (s)")
    for a_ in ax: a_.grid(alpha=0.3)
    fig.suptitle(f"Stabilité de phase porteuse — GPS PRN {a.prn}")
    fig.tight_layout()
    out = a.png or os.path.splitext(a.file)[0] + f"_phase_prn{a.prn}.png"
    fig.savefig(out, dpi=110)
    print(f"  figure : {out}")


if __name__ == "__main__":
    main()
