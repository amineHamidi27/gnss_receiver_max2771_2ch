#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
"""
Diagnostic Code-Minus-Carrier (CMC) pour récepteur GNSS SDR (MAX2771 / PocketSDR / RINEX).

Vérifie la cohérence du signe de la phase de porteuse L1 par rapport à la pseudo-distance :
    CMC(t) = P1(t) - lambda1 * L1(t)

Critère :
  - Signe CORRECT : courbe quasi-plate (dérive < 0.1 m/s, bruit code +/- 1 m).
  - Signe INVERSÉ : rampe linéaire rapide (dérive de 100 à 1000 m/s = 2 * vitesse radiale + 2 * horloge).
  - Demi-cycle non corrigé (Costas 180°) : sauts discrets de 0.5 cycle (~9.5 cm).
"""

import sys
import os
import argparse
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

C = 299792458.0
F_L1 = 1575.42e6
LAMBDA_L1 = C / F_L1  # ~0.19029367 m


def parse_pocketsdr_log(filepath):
    """Extrait les observations ($OBS) depuis un log PocketSDR (ex: position.log)."""
    # $OBS,time,year,month,day,hour,min,sec,sat,sig,cn0,pseudorange,carrier_phase,doppler,...
    sat_data = {}
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if not line.startswith("$OBS"):
                continue
            parts = line.strip().split(",")
            if len(parts) < 14:
                continue
            try:
                t = float(parts[1])
                sat = parts[8].strip()
                sig = parts[9].strip()
                cn0 = float(parts[10])
                pr = float(parts[11])
                cp = float(parts[12])
                dop = float(parts[13])
            except ValueError:
                continue

            if pr <= 0 or cp == 0:
                continue

            key = (sat, sig)
            if key not in sat_data:
                sat_data[key] = []
            sat_data[key].append((t, pr, cp, dop, cn0))
    return sat_data


def analyze_cmc(sat_data, out_png="cmc_diagnostic.png"):
    """Calcule le CMC et génère un rapport graphique et textuel."""
    if not sat_data:
        print("Aucune observation valide trouvée.")
        return

    plt.figure(figsize=(12, 7))
    print(f"\n{'Sat/Sig':<10} {'Points':<8} {'Durée (s)':<10} {'Pente CMC (m/s)':<18} {'Écart-type (m)':<16} {'Diagnostic'}")
    print("-" * 80)

    any_plotted = False
    for (sat, sig), obs in sorted(sat_data.items()):
        if len(obs) < 15:
            continue

        arr = np.array(obs)
        # Découpage en arcs continus (dt <= 2.0 s)
        time_diffs = np.diff(arr[:, 0])
        split_indices = np.where(time_diffs > 2.0)[0] + 1
        arcs = np.split(arr, split_indices)

        for arc_idx, arc in enumerate(arcs):
            if len(arc) < 15:
                continue

            t = arc[:, 0] - arc[0, 0]
            pr = arc[:, 1]
            cp = arc[:, 2]
            dop = arc[:, 3]

            dt_total = t[-1] - t[0]
            if dt_total < 10.0:
                continue

            # CMC = P - lambda * L
            cmc = pr - LAMBDA_L1 * cp
            cmc_detrend = cmc - cmc[0]

            poly = np.polyfit(t, cmc, deg=1)
            slope_mps = poly[0]
            std_m = np.std(cmc - np.polyval(poly, t))

            # Diagnostic
            if abs(slope_mps) < 0.2:
                status = "✅ CORRECT (Phase et Code cohérents)"
            elif abs(slope_mps) > 5.0:
                status = f"❌ INVERSÉ (Pente {slope_mps:+.1f} m/s !)"
            else:
                status = f"⚠️ DÉRIVE SUSPECTE ({slope_mps:+.2f} m/s)"

            tag = f"{sat}/{sig}" if len(arcs) == 1 else f"{sat}/{sig}#arc{arc_idx+1}"
            print(f"{tag:<14} {len(arc):<8} {dt_total:<10.1f} {slope_mps:<18.3f} {std_m:<16.3f} {status}")

            plt.plot(arc[:, 0] - arr[0, 0], cmc_detrend, label=f"{tag}: {slope_mps:+.2f} m/s")
            any_plotted = True

    if not any_plotted:
        print("Pas assez de points continus pour tracer.")
        return

    plt.title("Diagnostic Code-Minus-Carrier (CMC) : $P_1 - \\lambda_1 L_1$", fontsize=13)
    plt.xlabel("Temps relatif (s)", fontsize=11)
    plt.ylabel("Ecart CMC relatif (P1 - lambda1 * L1) - offset0 (m)", fontsize=11)
    plt.grid(True, linestyle="--", alpha=0.6)
    plt.legend(loc="best", fontsize=9)
    plt.tight_layout()
    plt.savefig(out_png, dpi=150)
    print(f"\nGraphique sauvegarde sous : {out_png}")


def main():
    parser = argparse.ArgumentParser(description="Vérification du signe de la phase L1 par Code-Minus-Carrier (CMC).")
    parser.add_argument("log_file", nargs="?", default="position.log", help="Fichier log PocketSDR ou RTKLIB (défaut: position.log)")
    parser.add_argument("--out", default="cmc_diagnostic.png", help="Chemin de l'image de sortie (défaut: cmc_diagnostic.png)")
    args = parser.parse_args()

    if not os.path.exists(args.log_file):
        print(f"Erreur : fichier '{args.log_file}' introuvable.")
        sys.exit(1)

    print(f"Analyse de {args.log_file} ...")
    sat_data = parse_pocketsdr_log(args.log_file)
    analyze_cmc(sat_data, out_png=args.out)


if __name__ == "__main__":
    main()
