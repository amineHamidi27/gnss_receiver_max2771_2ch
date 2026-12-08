#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Radar Passif Bi-statique GNSS — Détection de cible mobile (Survol d'avion) :
Génère le Spectrogramme Temps x Doppler bistatique sur l'ensemble de la capture (45 secondes).

Signature recherchée :
  Un avion en vol de croisière (~800-900 km/h) passant à proximité produit une courbe
  en « S » caractéristique dans le domaine Temps-Doppler :
    - Doppler positif à l'approche (+50 à +300 Hz)
    - Passage à 0 Hz au point le plus proche (CPA)
    - Doppler négatif à l'éloignement (-50 à -300 Hz)

Usage :
  python3 software/signal_processing/python/radar_flyby.py \\
      data/radar_261016_200653/radar_ref_ch1.bin \\
      data/radar_261016_200653/radar_surv_ch2.bin \\
      --prn 29 --dop 2100 --dur 40 --png spectrogram_prn29.png
"""

import argparse
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

C_LIGHT = 299792458.0
F_L1 = 1575.42e6
LAMBDA_L1 = C_LIGHT / F_L1
CHIP_RATE = 1.023e6

G2_TAPS = {
    1: (2, 6), 2: (3, 7), 3: (4, 8), 4: (5, 9), 5: (1, 9), 6: (2, 10), 7: (1, 8), 8: (2, 9),
    9: (3, 10), 10: (2, 3), 11: (3, 4), 12: (5, 6), 13: (6, 7), 14: (7, 8), 15: (8, 9), 16: (9, 10),
    17: (1, 4), 18: (2, 5), 19: (3, 6), 20: (4, 7), 21: (5, 8), 22: (6, 9), 23: (1, 3), 24: (4, 6),
    25: (5, 7), 26: (6, 8), 27: (7, 9), 28: (8, 10), 29: (1, 6), 30: (2, 7), 31: (3, 8), 32: (4, 9)
}

def ca_code(prn):
    g1, g2 = [1] * 10, [1] * 10
    out = []
    a, b = G2_TAPS[prn]
    for _ in range(1023):
        out.append(g1[9] ^ g2[a - 1] ^ g2[b - 1])
        g1 = [g1[2] ^ g1[9]] + g1[:9]
        g2 = [g2[1] ^ g2[2] ^ g2[5] ^ g2[7] ^ g2[8] ^ g2[9]] + g2[:9]
    return 1 - 2 * np.array(out, dtype=np.float32)

def find_acquisition(x1, prn, dop_hint, fs):
    n_ms = int(fs / 1000)
    code = ca_code(prn)
    rep = code[np.floor(np.arange(n_ms) * CHIP_RATE / fs).astype(int) % 1023]
    Rf = np.conj(np.fft.fft(rep))
    t = np.arange(n_ms) / fs
    
    best_p, best_dop, best_coff, best_sgn = -1, dop_hint, 0, 1
    for sgn in (+1, -1):
        for fd in np.arange(dop_hint - 120, dop_hint + 121, 5):
            acc = np.zeros(n_ms)
            for k in range(5):
                seg = x1[k * n_ms:(k + 1) * n_ms] * np.exp(-2j * np.pi * sgn * fd * (t + k * 1e-3))
                p = np.abs(np.fft.ifft(np.fft.fft(seg) * Rf)) ** 2
                acc += p
            pk = np.argmax(acc)
            if acc[pk] > best_p:
                best_p = acc[pk]
                best_dop = fd
                best_coff = pk
                best_sgn = sgn
    return best_dop, best_coff, best_sgn

def compute_flyby_spectrogram(ref_path, surv_path, prn, dop_hint, fs=12e6, total_dur=40.0, step_s=0.5, block_dur=0.5, doppler_span=250.0):
    n_ms = int(fs / 1000)
    code = ca_code(prn)
    t_1ms = np.arange(n_ms) / fs
    
    # Lecture initiale pour calage fin de référence
    print(f"[*] Calibration initiale sur les premières secondes de CH1 (PRN {prn})...")
    raw_cal = np.fromfile(ref_path, dtype=np.int8, count=2 * int(1.0 * fs))
    x1_cal = (raw_cal[0::2] - 1j * raw_cal[1::2]).astype(np.complex64)
    dop, coff, sgn = find_acquisition(x1_cal, prn, dop_hint, fs)
    print(f"    -> Doppler fin initial = {dop:+.1f} Hz, Code offset = {coff} ech")

    rate = CHIP_RATE * (1 + sgn * dop / F_L1)
    chips_ref = np.floor(((np.arange(n_ms)) * rate / fs) % 1023).astype(int)
    code_ref = code[chips_ref]

    # Paramètres de découpage temporel
    time_points = np.arange(0.5, total_dur - block_dur, step_s)
    n_steps = len(time_points)
    n_blk = int(block_dur * 1000) # nb de ms par bloc d'analyse
    n_fft = 2048

    spectrogram_ch1 = []
    spectrogram_ch2 = []
    spectrogram_ch2_clutter_free = []

    print(f"[*] Analyse de {n_steps} tranches de {block_dur}s réparties sur {total_dur}s...")
    
    # Préparation pour la lecture continue
    bytes_per_sample = 2  # INT8X2 (I + Q)
    
    for idx, t_start in enumerate(time_points):
        offset_samples = int(t_start * fs)
        offset_bytes = offset_samples * bytes_per_sample
        n_samples = int(block_dur * fs)

        raw1 = np.fromfile(ref_path, dtype=np.int8, count=2 * n_samples, offset=offset_bytes)
        raw2 = np.fromfile(surv_path, dtype=np.int8, count=2 * n_samples, offset=offset_bytes)

        if len(raw1) < 2 * n_samples or len(raw2) < 2 * n_samples:
            break

        x1 = (raw1[0::2] - 1j * raw1[1::2]).astype(np.complex64)
        x2 = (raw2[0::2] - 1j * raw2[1::2]).astype(np.complex64)

        # Corrélation rapide 1 ms sur CH1 et CH2
        p1_list, p2_list = [], []
        for k in range(n_blk):
            idx_k = coff + int(np.round(k * n_ms))
            if idx_k + n_ms > len(x1):
                break
            carr = np.exp(-2j * np.pi * sgn * dop * (t_1ms + (t_start + k * 1e-3)))
            s1 = x1[idx_k:idx_k + n_ms] * carr
            s2 = x2[idx_k:idx_k + n_ms] * carr

            # Corrélation prompt
            val1 = np.sum(s1 * code_ref)
            val2 = np.sum(s2 * code_ref)
            p1_list.append(val1)
            p2_list.append(val2)

        p1_arr = np.array(p1_list, dtype=np.complex64)
        p2_arr = np.array(p2_list, dtype=np.complex64)
        
        # Clutter cancellation sur CH2 (soustraction moyenne pour éliminer le signal direct)
        p2_clean = p2_arr - np.mean(p2_arr)

        # FFT Doppler sur ce bloc de slow-time
        win = np.hanning(len(p1_arr))
        spec1 = np.abs(np.fft.fftshift(np.fft.fft(p1_arr * win, n=n_fft))) ** 2
        spec2 = np.abs(np.fft.fftshift(np.fft.fft(p2_arr * win, n=n_fft))) ** 2
        spec2_clean = np.abs(np.fft.fftshift(np.fft.fft(p2_clean * win, n=n_fft))) ** 2

        spectrogram_ch1.append(spec1)
        spectrogram_ch2.append(spec2)
        spectrogram_ch2_clutter_free.append(spec2_clean)

        if idx % 10 == 0:
            print(f"    -> Traitement à t = {t_start:.1f} s / {total_dur:.0f} s...")

    spectrogram_ch1 = np.array(spectrogram_ch1).T
    spectrogram_ch2 = np.array(spectrogram_ch2).T
    spectrogram_ch2_clutter_free = np.array(spectrogram_ch2_clutter_free).T

    freqs = np.fft.fftshift(np.fft.fftfreq(n_fft, d=1e-3))
    mask = np.abs(freqs) <= doppler_span
    freqs = freqs[mask]
    
    spectrogram_ch1 = spectrogram_ch1[mask, :]
    spectrogram_ch2 = spectrogram_ch2[mask, :]
    spectrogram_ch2_clutter_free = spectrogram_ch2_clutter_free[mask, :]

    return time_points[:spectrogram_ch1.shape[1]], freqs, spectrogram_ch1, spectrogram_ch2, spectrogram_ch2_clutter_free, dop

def plot_spectrogram(time_pts, freqs, spec_ch1, spec_ch2, spec_clean, prn, dop, out_png):
    fig, axes = plt.subplots(3, 1, figsize=(14, 11), sharex=True)
    
    extent = [time_pts[0], time_pts[-1], freqs[0], freqs[-1]]

    # Normalisation dB
    db_ch1 = 10 * np.log10(spec_ch1 / np.max(spec_ch1) + 1e-9)
    db_ch2 = 10 * np.log10(spec_ch2 / np.max(spec_ch1) + 1e-9)
    db_clean = 10 * np.log10(spec_clean / np.max(spec_ch1) + 1e-9)

    im0 = axes[0].imshow(db_ch1, extent=extent, aspect="auto", origin="lower", cmap="viridis", vmin=-40, vmax=0)
    axes[0].set_title(f"CH1 Référence — Signal Direct GPS PRN {prn} (Doppler nominal {dop:+.1f} Hz)", fontweight="bold")
    axes[0].set_ylabel("Doppler bistatique (Hz)")
    axes[0].grid(True, linestyle=":", alpha=0.6)
    plt.colorbar(im0, ax=axes[0], label="dB")

    im1 = axes[1].imshow(db_ch2, extent=extent, aspect="auto", origin="lower", cmap="inferno", vmin=-50, vmax=-10)
    axes[1].set_title("CH2 Surveillance (Brute) — Signal reçu par l'antenne orientée vers l'Est", fontweight="bold")
    axes[1].set_ylabel("Doppler bistatique (Hz)")
    axes[1].grid(True, linestyle=":", alpha=0.6)
    plt.colorbar(im1, ax=axes[1], label="dB")

    im2 = axes[2].imshow(db_clean, extent=extent, aspect="auto", origin="lower", cmap="magma", vmin=-55, vmax=-15)
    axes[2].set_title("CH2 Surveillance — Fouillis direct supprimé (Recherche de signature en 'S' / Cible)", fontweight="bold")
    axes[2].set_xlabel("Temps d'enregistrement (secondes)", fontweight="bold")
    axes[2].set_ylabel("Doppler bistatique (Hz)")
    axes[2].grid(True, linestyle=":", alpha=0.6)
    plt.colorbar(im2, ax=axes[2], label="dB")

    plt.suptitle(f"Radar Passif Bi-statique : Spectrogramme Temps-Doppler — Survol Avion (PRN {prn})", fontsize=14, fontweight="bold")
    plt.tight_layout()
    plt.savefig(out_png, dpi=180)
    print(f"[+] Spectrogramme Temps-Doppler sauvegardé dans : {out_png}")

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ref_file")
    parser.add_argument("surv_file")
    parser.add_argument("--prn", type=int, default=29)
    parser.add_argument("--dop", type=float, default=2100.0)
    parser.add_argument("--dur", type=float, default=42.0)
    parser.add_argument("--span", type=float, default=200.0)
    parser.add_argument("--png", default="flyby_spectrogram.png")
    args = parser.parse_args()

    t_pts, freqs, s1, s2, sc, dop = compute_flyby_spectrogram(
        args.ref_file, args.surv_file, args.prn, args.dop, total_dur=args.dur, doppler_span=args.span
    )
    plot_spectrogram(t_pts, freqs, s1, s2, sc, args.prn, dop, args.png)

if __name__ == "__main__":
    main()
