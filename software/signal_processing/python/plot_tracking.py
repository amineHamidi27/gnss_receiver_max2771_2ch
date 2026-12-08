#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Plot C/N0 and tracking status from pocket_trk log."""
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

log_file = "experiments/261016_diagnostic_complet/08_trk_live.log"
out_png = "experiments/261016_diagnostic_complet/08_tracking_cn0.png"

sat_data = {}
with open(log_file, "r") as f:
    for line in f:
        # $CH,time,sat_idx,rf,sat,sig,prn,lock,cn0,...
        if line.startswith("$CH,"):
            parts = line.strip().split(",")
            if len(parts) >= 10:
                t = float(parts[1])
                sat = parts[4]
                cn0 = float(parts[8])
                lock = float(parts[7])
                if sat not in sat_data:
                    sat_data[sat] = {"t": [], "cn0": [], "lock": []}
                sat_data[sat]["t"].append(t)
                sat_data[sat]["cn0"].append(cn0)
                sat_data[sat]["lock"].append(lock)

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
fig.suptitle("Session de Poursuite Temps Réel (pocket_trk — GPS L1CA + Galileo E1B)", fontsize=13, fontweight="bold")

colors = plt.cm.tab10.colors
for idx, (sat, data) in enumerate(sat_data.items()):
    col = colors[idx % len(colors)]
    ax1.plot(data["t"], data["cn0"], "o-", ms=3, label=f"{sat} (max {max(data['cn0']):.1f} dB-Hz)", color=col)
    ax2.plot(data["t"], data["lock"], ".-", label=sat, color=col)

ax1.set_ylabel("C/N0 (dB-Hz)")
ax1.set_title("Rapport Signal-sur-Bruit (C/N0) des Satellites Suivis")
ax1.grid(True, alpha=0.3)
ax1.legend(loc="upper left", bbox_to_anchor=(1, 1), fontsize=9)
ax1.set_ylim(30, 55)

ax2.set_xlabel("Temps écoulé (s)")
ax2.set_ylabel("Durée de verrouillage (s)")
ax2.set_title("Maintien du Verrouillage de Phase (Lock Time)")
ax2.grid(True, alpha=0.3)
ax2.legend(loc="upper left", bbox_to_anchor=(1, 1), fontsize=9)

plt.tight_layout()
plt.savefig(out_png, dpi=150)
print(f"Tracking plot saved to: {out_png}")
