#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Plot PVT positions and satellite skyplot from 09_pvt_fix.log."""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

log_file = "experiments/261016_diagnostic_complet/09_pvt_fix.log"
out_png = "experiments/261016_diagnostic_complet/09_position_pvt_fix.png"

lats, lons, alts, times = [], [], [], []
sats_used = []

with open(log_file, "r") as f:
    for line in f:
        # $POS,time,date,time_gpst,lat,lon,alt,ns,nv,...
        if line.startswith("$POS,"):
            parts = line.strip().split(",")
            if len(parts) >= 12:
                t = float(parts[1])
                lat = float(parts[8])
                lon = float(parts[9])
                alt = float(parts[10])
                ns = int(parts[11])
                times.append(t)
                lats.append(lat)
                lons.append(lon)
                alts.append(alt)
                sats_used.append(ns)

lats = np.array(lats)
lons = np.array(lons)
alts = np.array(alts)

# Convert lat/lon deviations to meters
lat_mean = np.mean(lats)
lon_mean = np.mean(lons)
d_north = (lats - lat_mean) * 111319.5
d_east = (lons - lon_mean) * (111319.5 * np.cos(np.radians(lat_mean)))

fig = plt.figure(figsize=(14, 6))

# Subplot 1: Horizontal scatter
ax1 = fig.add_subplot(1, 2, 1)
sc = ax1.scatter(d_east, d_north, c=alts, cmap="plasma", s=35, edgecolors="k", lw=0.5)
cbar = plt.colorbar(sc, ax=ax1)
cbar.set_label("Altitude (m)")
ax1.plot(0, 0, "r+", ms=12, mew=2, label="Moyenne")
ax1.set_xlabel("Déviation Est (m)")
ax1.set_ylabel("Déviation Nord (m)")
ax1.set_title(f"Dispersion Horizontale PVT (Fix GPS+GAL)\nMoyenne: {lat_mean:.6f}°N, {lon_mean:.6f}°E")
ax1.grid(True, alpha=0.3)
ax1.axis("equal")
ax1.legend()

# Subplot 2: Altitude & Satellites count over time
ax2 = fig.add_subplot(1, 2, 2)
ax2_twin = ax2.twinx()

p1 = ax2.plot(times, alts, "b-o", ms=4, label="Altitude (m)")
p2 = ax2_twin.plot(times, sats_used, "g--s", ms=4, label="Satellites résolus")

ax2.set_xlabel("Temps écoulé (s)")
ax2.set_ylabel("Altitude (m)", color="b")
ax2_twin.set_ylabel("Nombre de Satellites", color="g")
ax2.set_title(f"Évolution Temporelle de l'Altitude & Nombre de Satellites\n(Alt Moyenne = {np.mean(alts):.2f} m, σ = {np.std(alts):.2f} m)")
ax2.grid(True, alpha=0.3)

lines = p1 + p2
labels = [l.get_label() for l in lines]
ax2.legend(lines, labels, loc="upper right")

plt.tight_layout()
plt.savefig(out_png, dpi=150)
print(f"PVT Fix plot saved to: {out_png}")
