#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Radar Passif Bi-statique GNSS (GPS L1 C/A) — Version 3 (ECA-MTI Robuste)
Calcul de la CAF (Cross-Ambiguity Function) 2D Range-Doppler avec :
  - Synchronisation et poursuite de phase porteuse sur CH1 (Direct)
  - Suppression du trajet direct (DPI) par projection orthogonale ECA (Extensive Cancellation Algorithm)
  - Détection de cibles mobiles (avions, véhicules) sans divergence ni amplification de bruit
  - Support de recherche temporelle (scan de capture)

Usage :
  python3 software/signal_processing/python/radar_caf.py \\
      data/radar_261016_202348/radar_ref_ch1.bin \\
      data/radar_261016_202348/radar_surv_ch2.bin \\
      --prn 29 --dop 1138 --toff 14.0 --dur 1.0 --chips 15.0 --png caf_target.png
"""

import argparse
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

C_LIGHT   = 299792458.0
F_L1      = 1575.42e6
LAMBDA_L1 = C_LIGHT / F_L1
CHIP_RATE = 1.023e6

G2_TAPS = {
    1:(2,6),   2:(3,7),   3:(4,8),   4:(5,9),   5:(1,9),
    6:(2,10),  7:(1,8),   8:(2,9),   9:(3,10), 10:(2,3),
   11:(3,4),  12:(5,6),  13:(6,7),  14:(7,8),  15:(8,9),
   16:(9,10), 17:(1,4),  18:(2,5),  19:(3,6),  20:(4,7),
   21:(5,8),  22:(6,9),  23:(1,3),  24:(4,6),  25:(5,7),
   26:(6,8),  27:(7,9),  28:(8,10), 29:(1,6),  30:(2,7),
   31:(3,8),  32:(4,9)
}

def ca_code(prn):
    g1, g2 = [1]*10, [1]*10
    out = []
    a, b = G2_TAPS[prn]
    for _ in range(1023):
        out.append(g1[9] ^ g2[a-1] ^ g2[b-1])
        g1 = [g1[2] ^ g1[9]] + g1[:9]
        g2 = [g2[1]^g2[2]^g2[5]^g2[7]^g2[8]^g2[9]] + g2[:9]
    return 1 - 2*np.array(out, dtype=np.float32)

def load_iq(path, n_samples, offset_samples):
    raw = np.fromfile(path, dtype=np.int8,
                      count=2*n_samples, offset=2*offset_samples)
    if len(raw) < 2*n_samples:
        raise ValueError(f"Fichier {path} trop court : {len(raw)//2} ech lus, {n_samples} attendus")
    return (raw[0::2] - 1j*raw[1::2]).astype(np.complex64)

def find_carrier_and_code(x1, prn, dop_hint, fs):
    n_ms = int(fs / 1000)
    code = ca_code(prn)
    rep  = code[np.floor(np.arange(n_ms)*CHIP_RATE/fs).astype(int) % 1023]
    Rf   = np.conj(np.fft.fft(rep))
    t    = np.arange(n_ms) / fs

    best_p, best_dop, best_coff, best_sgn = -1, dop_hint, 0, 1
    for sgn in (+1, -1):
        for fd in np.arange(dop_hint - 80, dop_hint + 81, 2):
            acc = np.zeros(n_ms)
            for k in range(5):
                seg = x1[k*n_ms:(k+1)*n_ms] * np.exp(-2j*np.pi*sgn*fd*(t + k*1e-3))
                acc += np.abs(np.fft.ifft(np.fft.fft(seg)*Rf))**2
            pk = np.argmax(acc)
            if acc[pk] > best_p:
                best_p, best_dop, best_coff, best_sgn = acc[pk], fd, pk, sgn
    return best_dop, best_coff, best_sgn

def compute_radar_caf(x1, x2, prn, dop, coff, sgn, fs,
                      dur_s=1.0, max_delay_chips=15.0, doppler_span_hz=200.0):
    n_ms  = int(fs / 1000)
    nblk  = int(dur_s * 1000)
    code  = ca_code(prn)
    t_1ms = np.arange(n_ms) / fs
    rate  = CHIP_RATE * (1 + sgn*dop/F_L1)
    chips = np.floor((np.arange(n_ms)*rate/fs) % 1023).astype(int)
    Rf_ref = np.conj(np.fft.fft(code[chips]))

    # Poursuite de phase de la porteuse directe sur CH1
    p1_raw = []
    for k in range(nblk):
        idx = coff + k*n_ms
        if idx + n_ms > len(x1): break
        carr = np.exp(-2j*np.pi*sgn*dop*(t_1ms + k*1e-3))
        p1_raw.append(np.sum(x1[idx:idx+n_ms] * code[chips] * carr))
    p1_raw = np.array(p1_raw, dtype=np.complex64)
    phi_2x = np.unwrap(np.angle(p1_raw**2))
    t_s    = np.arange(len(p1_raw)) * 1e-3
    poly   = np.polyfit(t_s, phi_2x, deg=2)
    corr_fine = np.exp(-1j*0.5*np.polyval(poly, t_s))

    # Matrice Fast-Time / Slow-Time
    max_d_samp    = int(max_delay_chips * (fs / CHIP_RATE))
    delay_indices = np.arange(-max_d_samp//6, max_d_samp)
    n_delays      = len(delay_indices)

    fs_ch1 = np.zeros((nblk, n_delays), dtype=np.complex64)
    fs_ch2 = np.zeros((nblk, n_delays), dtype=np.complex64)

    for k in range(nblk):
        idx = coff + k*n_ms
        if idx + n_ms > len(x1) or idx + n_ms > len(x2): break
        carr = np.exp(-2j*np.pi*sgn*dop*(t_1ms + k*1e-3)) * corr_fine[k]
        c1 = np.fft.ifft(np.fft.fft(x1[idx:idx+n_ms] * carr) * Rf_ref)
        c2 = np.fft.ifft(np.fft.fft(x2[idx:idx+n_ms] * carr) * Rf_ref)
        fs_ch1[k, :] = c1[delay_indices]
        fs_ch2[k, :] = c2[delay_indices]

    # --- SUPPRESSION DPI PAR PROJECTION ECA ---
    # Identification du pic de trajet direct sur CH2 (autour de retard ~ 0)
    pow_profile = np.sum(np.abs(fs_ch2)**2, axis=0)
    best_delay_idx = np.argmax(pow_profile)

    # Base de sous-espace DPI (multi-taps autour du pic direct + dérive polynomiale)
    tap_range = np.arange(max(0, best_delay_idx - 2), min(n_delays, best_delay_idx + 3))
    Basis = [fs_ch2[:, t:t+1] for t in tap_range]
    Basis.append(np.ones((nblk, 1)))
    Basis.append(t_s[:, None])
    X = np.hstack(Basis)
    P_orth = np.eye(nblk) - X @ np.linalg.pinv(X)
    fs_ch2_clean = P_orth @ fs_ch2

    # CAF Range-Doppler via FFT slow-time avec fenêtrage de Hanning
    n_fft = 2048
    win   = np.hanning(nblk)[:, None]
    caf1       = np.fft.fftshift(np.fft.fft(fs_ch1 * win, n=n_fft, axis=0), axes=0)
    caf2_raw   = np.fft.fftshift(np.fft.fft(fs_ch2 * win, n=n_fft, axis=0), axes=0)
    caf2_clean = np.fft.fftshift(np.fft.fft(fs_ch2_clean * win, n=n_fft, axis=0), axes=0)

    dop_f = np.fft.fftshift(np.fft.fftfreq(n_fft, d=1e-3))
    mask  = np.abs(dop_f) <= doppler_span_hz

    delays_m = (delay_indices / fs) * C_LIGHT

    # Mesure de suppression
    p_direct_raw   = np.max(np.abs(caf2_raw))
    p_direct_clean = np.max(np.abs(caf2_clean))
    supp_db        = 20*np.log10(p_direct_raw / (p_direct_clean + 1e-12))

    return {
        "delays_m"      : delays_m,
        "doppler_freqs" : dop_f[mask],
        "v_bistatic_ms" : dop_f[mask] * LAMBDA_L1,
        "caf_ch1"       : np.abs(caf1[mask, :]),
        "caf_ch2_raw"   : np.abs(caf2_raw[mask, :]),
        "caf_ch2_clean" : np.abs(caf2_clean[mask, :]),
        "supp_db"       : supp_db,
        "dop"           : dop,
        "coff"          : coff,
        "dur_s"         : dur_s,
    }

def plot_radar_results(res, prn, toff, out_png):
    dm   = res["delays_m"]
    dop  = res["doppler_freqs"]
    dur  = res["dur_s"]
    rmax = np.max(res["caf_ch1"]) + 1e-9

    db_ch1   = 20*np.log10(res["caf_ch1"] / rmax + 1e-9)
    db_raw   = 20*np.log10(res["caf_ch2_raw"] / rmax + 1e-9)
    db_clean = 20*np.log10(res["caf_ch2_clean"] / rmax + 1e-9)

    ext = [dm[0], dm[-1], dop[0], dop[-1]]

    fig = plt.figure(figsize=(18, 11), facecolor="#0e1117")
    plt.rcParams.update({'text.color': 'white', 'axes.labelcolor': 'white',
                         'xtick.color': 'white', 'ytick.color': 'white'})
    gs  = fig.add_gridspec(2, 3, hspace=0.35, wspace=0.3)

    # 1. CH1 Référence
    ax1 = fig.add_subplot(gs[0, 0])
    im1 = ax1.imshow(db_ch1, extent=ext, aspect="auto", origin="lower",
                     cmap="viridis", vmin=-45, vmax=0)
    ax1.set_title(f"CH1 Référence — GPS PRN {prn} (Direct)", fontweight="bold")
    ax1.set_xlabel("Retard bistatique (m)"); ax1.set_ylabel("Doppler bistatique (Hz)")
    ax1.grid(True, ls=":", alpha=0.3)
    c1 = plt.colorbar(im1, ax=ax1); c1.set_label("dB", color='white'); c1.ax.tick_params(colors='white')

    # 2. CH2 Surveillance Brut
    ax2 = fig.add_subplot(gs[0, 1])
    im2 = ax2.imshow(db_raw, extent=ext, aspect="auto", origin="lower",
                     cmap="magma", vmin=-50, vmax=-5)
    ax2.set_title("CH2 Surveillance — Signal Brut (avec DPI)", fontweight="bold")
    ax2.set_xlabel("Retard bistatique (m)"); ax2.set_ylabel("Doppler bistatique (Hz)")
    ax2.grid(True, ls=":", alpha=0.3)
    c2 = plt.colorbar(im2, ax=ax2); c2.set_label("dB", color='white'); c2.ax.tick_params(colors='white')

    # 3. CH2 Surveillance après ECA (DPI supprimé)
    ax3 = fig.add_subplot(gs[0, 2])
    im3 = ax3.imshow(db_clean, extent=ext, aspect="auto", origin="lower",
                     cmap="inferno", vmin=-55, vmax=-15)
    ax3.set_title(f"CH2 Surveillance — Après ECA (-{res['supp_db']:.1f} dB DPI)", fontweight="bold", color="#00ffcc")
    ax3.set_xlabel("Retard bistatique (m)"); ax3.set_ylabel("Doppler bistatique (Hz)")
    ax3.grid(True, ls=":", alpha=0.3)
    c3 = plt.colorbar(im3, ax=ax3); c3.set_label("dB", color='white'); c3.ax.tick_params(colors='white')

    # 4. Coupe en distance au pic Doppler
    ax4 = fig.add_subplot(gs[1, 0:2])
    # Trouver le Doppler max de cible (hors DC direct +/- 10 Hz)
    mask_target_dop = np.abs(dop) >= 12.0
    sub_clean = res["caf_ch2_clean"][mask_target_dop, :]
    idx_target = np.unravel_index(np.argmax(sub_clean), sub_clean.shape)
    dop_tgt = dop[mask_target_dop][idx_target[0]]
    dist_tgt = dm[idx_target[1]]
    snr_tgt = 20*np.log10(np.max(sub_clean) / (np.median(sub_clean) + 1e-12))

    idx_d0 = np.argmin(np.abs(dop))
    idx_dtgt = np.argmin(np.abs(dop - dop_tgt))

    ax4.plot(dm, db_raw[idx_d0, :], 'r--', lw=1.5, label="CH2 Brut (Doppler = 0 Hz)")
    ax4.plot(dm, db_clean[idx_d0, :], color='gray', lw=1.2, label="CH2 ECA (Doppler = 0 Hz)")
    ax4.plot(dm, db_clean[idx_dtgt, :], color="#00ffcc", lw=2.0,
             label=f"CH2 ECA Coupe Cible (Doppler = {dop_tgt:+.1f} Hz, v={dop_tgt*LAMBDA_L1:+.1f} m/s)")
    ax4.axvline(dist_tgt, color='#ff0055', ls=':', lw=1.5, label=f"Cible détectée @ {dist_tgt:.0f} m (SNR={snr_tgt:.1f} dB)")

    ax4.set_title(f"Profils de Distance Bistatique (Instant t = {toff:.1f} s)", fontweight="bold")
    ax4.set_xlabel("Distance bistatique (m)"); ax4.set_ylabel("Amplitude relative (dB)")
    ax4.set_ylim([-55, -5])
    ax4.grid(True, ls=":", alpha=0.3)
    ax4.legend(loc="upper right", facecolor="#1a1c23", edgecolor="gray")

    # 5. Panneau Informations Cible
    ax5 = fig.add_subplot(gs[1, 2])
    ax5.axis("off")
    info_text = (
        f"RADAR PASSIF GNSS (L1 C/A)\n"
        f"------------------------------------\n"
        f"Illuminateur : GPS PRN {prn}\n"
        f"Doppler Direct : {res['dop']:+.1f} Hz\n"
        f"Fente temporelle : t = {toff:.1f} s (Tint = {dur:.1f} s)\n"
        f"Suppression DPI : -{res['supp_db']:.1f} dB\n"
        f"------------------------------------\n"
        f"DETECTION CIBLE MOBILE :\n"
        f"Distance bistatique : {dist_tgt:.0f} m\n"
        f"Vitesse bistatique  : {dop_tgt*LAMBDA_L1:+.1f} m/s ({dop_tgt*LAMBDA_L1*3.6:+.1f} km/h)\n"
        f"Doppler cible       : {dop_tgt:+.1f} Hz\n"
        f"Rapport SNR         : {snr_tgt:.1f} dB\n"
        f"------------------------------------\n"
        f"Etat : {'CIBLE CONFIRMEE' if snr_tgt > 13 else 'BRUIT'}"
    )
    ax5.text(0.05, 0.5, info_text, fontsize=11, family="monospace",
             verticalalignment="center",
             bbox=dict(boxstyle="round,pad=1", facecolor="#1a1c23", edgecolor="#00ffcc", lw=1.5))

    fig.suptitle(f"Radar Passif Bi-statique GNSS — MAX2771 2-CH (PRN {prn}, t={toff:.1f}s)",
                 fontsize=15, fontweight="bold", color="white", y=0.98)
    plt.savefig(out_png, dpi=130, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close()
    print(f"[+] Figure sauvegardée : {out_png}")

def main():
    p = argparse.ArgumentParser(description="Radar Passif GNSS CAF 2D")
    p.add_argument("ref_file", help="CH1 (antenne référence)")
    p.add_argument("surv_file", help="CH2 (antenne surveillance)")
    p.add_argument("--prn", type=int, default=29)
    p.add_argument("--dop", type=float, default=1138.0)
    p.add_argument("--toff", type=float, default=14.0, help="Offset temps dans la capture (s)")
    p.add_argument("--dur", type=float, default=1.0, help="Temps d'intégration cohérente (s)")
    p.add_argument("--fs", type=float, default=12e6)
    p.add_argument("--chips", type=float, default=15.0, help="Portée max en chips C/A")
    p.add_argument("--span-dop", type=float, default=200.0, help="Plage Doppler bistatique (+/- Hz)")
    p.add_argument("--png", default="radar_caf_result.png")
    args = p.parse_args()

    ns  = int((args.dur + 0.1) * args.fs)
    off = int(args.toff * args.fs)

    print(f"[1/4] Chargement IQ @ t={args.toff:.1f} s ({args.dur:.2f} s @ {args.fs/1e6:.0f} MHz)...")
    x1 = load_iq(args.ref_file,  ns, off)
    x2 = load_iq(args.surv_file, ns, off)

    print(f"[2/4] Synchronisation fine PRN {args.prn}...")
    dop, coff, sgn = find_carrier_and_code(x1, args.prn, args.dop, args.fs)
    print(f"      -> Doppler = {dop:+.1f} Hz, Coff = {coff} ech, sgn = {sgn:+d}")

    print(f"[3/4] Calcul CAF 2D et suppression DPI ECA...")
    res = compute_radar_caf(x1, x2, prn=args.prn, dop=dop, coff=coff, sgn=sgn,
                            fs=args.fs, dur_s=args.dur,
                            max_delay_chips=args.chips,
                            doppler_span_hz=args.span_dop)

    print(f"[4/4] Tracé de la carte Range-Doppler...")
    plot_radar_results(res, args.prn, args.toff, args.png)

if __name__ == "__main__":
    main()
