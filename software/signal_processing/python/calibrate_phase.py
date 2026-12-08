#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
"""
Étalonnage de phase inter-canaux (CH1 vs CH2) en configuration L1/L1 avec RÉPLIQUE COMMUNE.
Méthode rigoureuse :
  1. Acquisition précise (Doppler, phase de code) sur CH1.
  2. Ajustement fin de la porteuse sur CH1 (suivi de phase ou fit polynomial).
  3. Projection de CH1 ET CH2 sur la MÊME réplique locale (porteuse + code de CH1).
  4. Calcul du produit croisé P1(t) * P2*(t) pour chaque bloc de 1 ms.
  5. Élimination des bits de navigation et mesure du déphasage réel CH1 - CH2.
"""
import os
import sys
import numpy as np
from scipy import signal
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

def load_iq(path, n_samples, offset_samples):
    raw = np.fromfile(path, dtype=np.int8, count=2 * n_samples, offset=2 * offset_samples)
    return (raw[0::2] - 1j * raw[1::2]).astype(np.complex64)

def find_acquisition(x, prn, dop_hint, fs):
    """Recherche fine FFT sur CH1 (Doppler et début du code)."""
    n_ms = int(fs / 1000)
    code = ca_code(prn)
    rep = code[np.floor(np.arange(n_ms) * CHIP / fs).astype(int) % 1023]
    Rf = np.conj(np.fft.fft(rep))
    t = np.arange(n_ms) / fs
    
    best_p, best_dop, best_coff, best_sgn = -1, dop_hint, 0, 1
    for sgn in (+1, -1):
        for fd in np.arange(dop_hint - 150, dop_hint + 151, 5):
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
    return best_dop, best_coff, best_sgn

def correlate_common_replica(x1, x2, prn, dop_hint, fs, dur_s=2.0):
    """Génère la réplique sur CH1 et l'applique STRICTEMENT à l'identique sur CH1 et CH2."""
    n_ms = int(fs / 1000)
    nblk = int(dur_s * 1000)
    code = ca_code(prn)
    t_1ms = np.arange(n_ms) / fs
    
    # 1. Acquisition sur CH1
    dop, coff, sgn = find_acquisition(x1, prn, dop_hint, fs)
    rate = CHIP * (1 + sgn * dop / F_L1)
    
    # 2. Corrélation brute 1 ms sur CH1 pour extraire la phase de référence
    p1_raw = []
    for k in range(nblk):
        seg1 = x1[k * n_ms:(k + 1) * n_ms]
        chips = np.floor(((np.arange(n_ms) + k * n_ms - coff) * rate / fs) % 1023).astype(int)
        carr = np.exp(-2j * np.pi * sgn * dop * (t_1ms + k * 1e-3))
        p1_raw.append(np.sum(seg1 * code[chips] * carr))
    p1_raw = np.array(p1_raw, dtype=np.complex64)
    
    # Élimination des sauts de bits BPSK (élévation au carré de la phase) et ajustement fin du Doppler
    phi_2x = np.unwrap(np.angle(p1_raw ** 2))
    t_s = np.arange(nblk) * 1e-3
    poly_2x = np.polyfit(t_s, phi_2x, deg=2)
    carrier_fine_corr = np.exp(-1j * 0.5 * np.polyval(poly_2x, t_s))
    
    # 3. Application de la MÊME RÉPLIQUE COMPLETE (code + porteuse ajustée) à CH1 et CH2
    p1_list, p2_list = [], []
    for k in range(nblk):
        chips = np.floor(((np.arange(n_ms) + k * n_ms - coff) * rate / fs) % 1023).astype(int)
        # Porteuse nominale + correction fine commune
        carr = np.exp(-2j * np.pi * sgn * dop * (t_1ms + k * 1e-3)) * carrier_fine_corr[k]
        replica = code[chips] * carr
        
        # Corrélation sur CH1 et CH2 avec la réplique UNIQUE
        val1 = np.sum(x1[k * n_ms:(k + 1) * n_ms] * replica)
        val2 = np.sum(x2[k * n_ms:(k + 1) * n_ms] * replica)
        p1_list.append(val1)
        p2_list.append(val2)
        
    p1 = np.array(p1_list, dtype=np.complex64)
    p2 = np.array(p2_list, dtype=np.complex64)
    return p1, p2, dop

def main():
    f1 = "experiments/261016_diagnostic_complet/03_L1L1_3s_ch1.bin"
    f2 = "experiments/261016_diagnostic_complet/03_L1L1_3s_ch2.bin"
    out_png = "experiments/261016_diagnostic_complet/04_phase_calibration_ch1_ch2.png"
    
    fs = 24e6
    dur = 2.0
    toff = 0.5
    n_samples = int(dur * fs)
    off_samples = int(toff * fs)
    
    print(f"Chargement de {dur}s d'échantillons IQ synchrones sur CH1 et CH2...")
    x1 = load_iq(f1, n_samples, off_samples)
    x2 = load_iq(f2, n_samples, off_samples)
    
    prns = [
        {"prn": 20, "dop": 1701},
        {"prn": 5,  "dop": -777},
        {"prn": 15, "dop": 3475}
    ]
    
    fig, axes = plt.subplots(len(prns), 2, figsize=(13, 3.2 * len(prns)))
    fig.suptitle("Étalonnage de Phase Inter-Canaux CH1 vs CH2 (Réplique Commune)", fontsize=13, fontweight="bold")
    
    summary = []
    for idx, sat in enumerate(prns):
        prn = sat["prn"]
        dop_hint = sat["dop"]
        print(f"\nTraitement PRN {prn} avec réplique commune extraite sur CH1...")
        p1, p2, fine_dop = correlate_common_replica(x1, x2, prn, dop_hint, fs, dur)
        
        # Produit croisé P1 * P2*
        cross = p1 * np.conj(p2)
        
        # Déphasage instantané
        dphi_rad = np.angle(cross)
        dphi_deg = np.rad2deg(np.unwrap(dphi_rad))
        
        # Rapport d'amplitude
        amp_ratio_db = 20 * np.log10(np.abs(p2) / (np.abs(p1) + 1e-12))
        
        # Moyenne complexe cohérente
        mean_cross = np.mean(cross)
        mean_phase_deg = np.rad2deg(np.angle(mean_cross))
        
        # Résidus après retrait de la moyenne
        res_phase = np.rad2deg(np.angle(cross * np.exp(-1j * np.angle(mean_cross))))
        std_phase_deg = np.std(res_phase)
        mean_gain_db = float(np.mean(amp_ratio_db))
        
        # Dérive temporelle (°/s)
        t_ms = np.arange(len(p1))
        t_s = t_ms * 1e-3
        slope_deg_s = np.polyfit(t_s, dphi_deg, 1)[0]
        
        print(f"  PRN {prn:2d} | Phase moyenne CH1-CH2 : {mean_phase_deg:+6.1f}° | Ecart-type : {std_phase_deg:5.2f}° | Derive : {slope_deg_s:+6.2f}°/s | Gain CH2/CH1 : {mean_gain_db:+5.2f} dB")
        summary.append((prn, mean_phase_deg, std_phase_deg, slope_deg_s, mean_gain_db))
        
        # Graphe de gauche : constellation IQ de P1 * P2*
        ax_iq = axes[idx, 0]
        ax_iq.scatter(cross.real, cross.imag, s=4, alpha=0.4, c=t_ms, cmap="coolwarm")
        ax_iq.axhline(0, color="gray", lw=0.5)
        ax_iq.axvline(0, color="gray", lw=0.5)
        ax_iq.set_title(f"PRN {prn} : Constellation P1 · P2* (Déphasage = {mean_phase_deg:+.1f}°)")
        ax_iq.set_xlabel("Re")
        ax_iq.set_ylabel("Im")
        ax_iq.grid(True, alpha=0.3)
        
        # Graphe de droite : Déphasage vs Temps
        ax_t = axes[idx, 1]
        ax_t.plot(t_ms, dphi_deg, lw=1.0, label=f"Δφ (t) | pente = {slope_deg_s:+.2f}°/s")
        ax_t.axhline(mean_phase_deg, color="r", ls="--", lw=1.0, label=f"Moyenne = {mean_phase_deg:+.1f}° (σ = {std_phase_deg:.1f}°)")
        ax_t.set_title(f"PRN {prn} : Déphasage Instantané vs Temps (Gain CH2/CH1 : {mean_gain_db:+.2f} dB)")
        ax_t.set_xlabel("Temps (ms)")
        ax_t.set_ylabel("Phase relative (°)")
        ax_t.grid(True, alpha=0.3)
        ax_t.legend(loc="upper right", fontsize=8)
        
    plt.tight_layout()
    plt.savefig(out_png, dpi=150)
    print(f"\nFigure enregistrée : {out_png}")
    
    print("\n" + "="*60)
    print("RÉSULTATS DE L'ÉTALONNAGE AVEC RÉPLIQUE COMMUNE :")
    for prn, m_ph, s_ph, sl, g_db in summary:
        print(f"  PRN {prn:2d} -> Phase = {m_ph:+6.1f}° (std = {s_ph:4.1f}°, dérive = {sl:+6.2f}°/s), Gain = {g_db:+5.2f} dB")
    print("="*60)

if __name__ == "__main__":
    main()
