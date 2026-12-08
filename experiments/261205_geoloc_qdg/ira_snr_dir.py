#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""SNR of the decoded IRA frames against the satellite direction, before / after a change of the Iridium antenna.

Each IRA frame carries the position of the satellite that sent it (x, y, z in 4 km units: direction only, the
altitude is biased): the satellite is put on that direction at the Iridium orbit radius, and its azimuth and
elevation are computed from the receiver (median GNSS fix of the app log, used, never printed).
Before / after the time --at (local HH:MM[:SS]): number of frames and median SNR per azimuth sector and per
elevation band, and the SNR change per sector for the satellites seen in both periods.
Usage: ira_snr_dir.py IRA.jsonl --log elisesdr_*.log --at 12:27:44 [--margin 30] [--save PREFIX]
"""
import argparse
import datetime
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import osc_iridium as O
from iri_common import llh2ecef

R_ORB = 6371e3 + 780e3
SECT = [("N", 315, 45), ("E", 45, 135), ("S", 135, 225), ("O", 225, 315)]


def load(path):
    t, snr, xyz, sat = [], [], [], []
    for line in open(path, errors="replace"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("snr_db") is None or r.get("x") is None or r.get("sv") or (r["x"], r["y"], r["z"]) == (0, 0, 0):
            continue                                   # no satellite position in this frame
        t.append(r["wall_ms"] / 1e3); snr.append(r["snr_db"]); xyz.append((r["x"], r["y"], r["z"])); sat.append(r["sat"])
    return np.array(t), np.array(snr), np.array(xyz, float), np.array(sat)


def az_el(xyz, ref):
    u = xyz / np.linalg.norm(xyz, axis=1, keepdims=True)
    P = u * R_ORB
    X = llh2ecef(np.array([ref[0]]), np.array([ref[1]]), ref[2])[0]
    la, lo = np.radians(ref[0]), np.radians(ref[1])
    E = np.array([-np.sin(lo), np.cos(lo), 0.0])
    N = np.array([-np.sin(la) * np.cos(lo), -np.sin(la) * np.sin(lo), np.cos(la)])
    U = np.array([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])
    r = P - X
    r /= np.linalg.norm(r, axis=1, keepdims=True)
    az = (np.degrees(np.arctan2(r @ E, r @ N)) + 360) % 360
    el = np.degrees(np.arcsin(r @ U))
    return az, el


def in_sector(az, a0, a1):
    return (az >= a0) & (az < a1) if a0 < a1 else (az >= a0) | (az < a1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ira"); ap.add_argument("--log", required=True)
    ap.add_argument("--at", required=True, help="local time of the change, HH:MM[:SS]")
    ap.add_argument("--margin", type=float, default=30.0, help="seconds left out around the change")
    ap.add_argument("--save")
    a = ap.parse_args()
    _, _, ref, _ = O.gnss_clock(a.log, 60.0)
    t, snr, xyz, sat = load(a.ira)
    az, el = az_el(xyz, ref)
    day = datetime.datetime.fromtimestamp(np.median(t)).date()
    hm = [int(v) for v in a.at.split(":")] + [0]
    tc = datetime.datetime(day.year, day.month, day.day, hm[0], hm[1], hm[2]).timestamp()
    bef, aft = t < tc - a.margin, t > tc + a.margin
    vis = el > 0
    print(f"{len(t)} IRA frames with a satellite position; before {np.sum(bef & vis)} "
          f"({(tc - t[bef].min()) / 60 if bef.any() else 0:.0f} min), after {np.sum(aft & vis)} "
          f"({(t[aft].max() - tc) / 60 if aft.any() else 0:.0f} min)")
    print("\nper azimuth sector (satellite seen from the receiver): frames, median SNR (dB)")
    print("  sector     before            after          change")
    for name, a0, a1 in SECT:
        m = in_sector(az, a0, a1) & vis
        b, f = snr[m & bef], snr[m & aft]
        mb = np.median(b) if len(b) else np.nan; mf = np.median(f) if len(f) else np.nan
        print(f"  {name:2s} {a0:3d}-{a1:3d}  {len(b):4d}  {mb:5.1f} dB    {len(f):4d}  {mf:5.1f} dB    {mf - mb:+5.1f} dB")
    print("\nper elevation band:")
    for e0, e1 in ((0, 15), (15, 30), (30, 60), (60, 90)):
        m = (el >= e0) & (el < e1)
        b, f = snr[m & bef], snr[m & aft]
        mb = np.median(b) if len(b) else np.nan; mf = np.median(f) if len(f) else np.nan
        print(f"  {e0:2d}-{e1:2d} deg   {len(b):4d}  {mb:5.1f} dB    {len(f):4d}  {mf:5.1f} dB    {mf - mb:+5.1f} dB")
    print("\nper satellite (IRA number): frames, median SNR, azimuth / elevation range")
    for s in np.unique(sat[vis]):
        for lab, m in (("before", bef), ("after ", aft)):
            k = (sat == s) & m & vis
            if k.sum():
                print(f"  sat {s:3d} {lab}: {k.sum():3d} frames, {np.median(snr[k]):5.1f} dB, "
                      f"az {az[k].min():3.0f}-{az[k].max():3.0f} deg, el {el[k].min():2.0f}-{el[k].max():2.0f} deg")

    if a.save:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig = plt.figure(figsize=(11, 5))
        for i, (lab, m) in enumerate((("antenne à plat (avant)", bef), ("antenne inclinée (après)", aft))):
            ax = fig.add_subplot(1, 2, i + 1, projection="polar")
            ax.set_theta_zero_location("N"); ax.set_theta_direction(-1)
            k = m & vis
            sc = ax.scatter(np.radians(az[k]), 90 - el[k], c=snr[k], cmap="turbo", vmin=np.percentile(snr, 5),
                            vmax=np.percentile(snr, 95), s=14)
            ax.set_rlim(0, 90); ax.set_rticks([30, 60, 90]); ax.set_yticklabels(["60°", "30°", "0°"])
            ax.set_title(lab, fontsize=10)
        fig.colorbar(sc, ax=fig.axes, label="SNR (dB)", shrink=0.8)
        fig.suptitle("SNR des trames IRA selon la direction du satellite")
        fig.savefig(a.save + ".png", dpi=110)
        print(f"written {a.save}.png")


if __name__ == "__main__":
    main()
