#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Statistiques de précision d'une session statique (antenne immobile).

Lit des fichiers NMEA (.nmea, trames GGA) ou RTKLIB (.pos) et affiche, pour chacun :
nombre d'époques, satellites utilisés, dispersion horizontale (RMS 2D, CEP50, R95),
écart-type vertical, saut max entre deux époques et dérive.
Avec --ref, les écarts sont calculés par rapport à un point connu (exactitude) ;
sinon par rapport à la position moyenne (précision seulement).

Usage :
  python3 tools/pos_stats.py ~/EliseSDR/avant.nmea ~/EliseSDR/apres.nmea
  python3 tools/pos_stats.py apres.nmea --ref LAT,LON,H --skip 60
"""

import argparse
import math
import sys

import numpy as np

A_WGS84 = 6378137.0
E2_WGS84 = 6.69437999014e-3


def nmea_deg(v, hem):
    d = int(float(v) / 100)
    deg = d + (float(v) - 100 * d) / 60.0
    return -deg if hem in ("S", "W") else deg


def read_nmea(path):
    """GGA -> rows (t_s, lat, lon, h_ellipsoid, quality, nsat)."""
    rows = []
    for line in open(path, errors="ignore"):
        f = line.strip().split("*")[0].split(",")
        if len(f) < 12 or not f[0].endswith("GGA") or not f[2] or f[6] in ("", "0"):
            continue
        t = int(f[1][0:2]) * 3600 + int(f[1][2:4]) * 60 + float(f[1][4:])
        h = float(f[9]) + float(f[11] or 0.0)   # altitude MSL + ondulation geoide
        rows.append((t, nmea_deg(f[2], f[3]), nmea_deg(f[4], f[5]), h, int(f[6]), int(f[7])))
    return rows


def read_pos(path):
    """RTKLIB .pos (lat/lon/height) -> rows (t_s, lat, lon, h, Q, ns)."""
    rows = []
    for line in open(path, errors="ignore"):
        if line.startswith("%") or not line.strip():
            continue
        f = line.split()
        hh, mm, ss = f[1].split(":")
        t = int(hh) * 3600 + int(mm) * 60 + float(ss)
        rows.append((t, float(f[2]), float(f[3]), float(f[4]), int(f[5]), int(f[6])))
    return rows


def to_enu(lat, lon, h, lat0, lon0, h0):
    """Petits écarts en mètres (est, nord, haut) autour de (lat0, lon0, h0)."""
    phi = math.radians(lat0)
    rn = A_WGS84 / math.sqrt(1 - E2_WGS84 * math.sin(phi) ** 2)
    rm = rn * (1 - E2_WGS84) / (1 - E2_WGS84 * math.sin(phi) ** 2)
    e = np.radians(lon - lon0) * (rn + h0) * math.cos(phi)
    n = np.radians(lat - lat0) * (rm + h0)
    return e, n, h - h0


def stats(path, ref, skip):
    rows = read_pos(path) if path.endswith(".pos") else read_nmea(path)
    rows = rows[skip:]
    if len(rows) < 2:
        print(f"{path}: pas assez d'époques avec position ({len(rows)})")
        return
    a = np.array(rows)
    t, lat, lon, h, q, ns = a.T
    lat0, lon0, h0 = ref if ref else (lat.mean(), lon.mean(), h.mean())
    e, n, u = to_enu(lat, lon, h, lat0, lon0, h0)
    r = np.hypot(e, n)
    jumps = np.hypot(np.diff(e), np.diff(n))
    dur = (t[-1] - t[0]) % 86400
    drift = np.hypot(np.polyfit(t - t[0], e, 1)[0], np.polyfit(t - t[0], n, 1)[0]) * 60 if dur > 0 else 0.0
    qual = ", ".join(f"Q{int(k)}={int((q == k).sum())}" for k in np.unique(q))
    print(f"\n=== {path}")
    print(f"  époques : {len(a)} sur {dur:.0f} s   qualité : {qual}")
    print(f"  satellites utilisés : min {ns.min():.0f} / moy {ns.mean():.1f} / max {ns.max():.0f}")
    print(f"  référence : {'point donné (--ref) -> EXACTITUDE' if ref else 'moyenne de la session -> PRÉCISION seulement'}")
    if ref:
        print(f"  biais moyen : E {e.mean():+.2f} m  N {n.mean():+.2f} m  U {u.mean():+.2f} m")
    print(f"  horizontal : RMS 2D {np.sqrt(np.mean(r**2)):.2f} m   CEP50 {np.percentile(r, 50):.2f} m   "
          f"R95 {np.percentile(r, 95):.2f} m   max {r.max():.2f} m")
    print(f"  vertical   : écart-type {u.std():.2f} m   |max| {np.abs(u).max():.2f} m")
    print(f"  saut max entre 2 époques : {jumps.max():.2f} m   dérive : {drift:.2f} m/min")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", help=".nmea ou .pos")
    p.add_argument("--ref", help="point connu lat,lon,h_ellipsoïdale (deg, deg, m)")
    p.add_argument("--skip", type=int, default=0, help="ignorer les N premières époques (convergence)")
    args = p.parse_args()
    ref = tuple(float(x) for x in args.ref.split(",")) if args.ref else None
    for f in args.files:
        stats(f, ref, args.skip)


if __name__ == "__main__":
    sys.exit(main())
