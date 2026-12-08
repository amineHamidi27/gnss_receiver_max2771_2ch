#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Check the QDG chain against what the satellites say about themselves: decoded IRA frames.

The EliseSDR app writes every decoded ring-alert (IRA) frame to ~/EliseSDR/iridium/ira_*.jsonl: Iridium
satellite number, beam, satellite position sent in the frame (ECEF, 4 km units), burst frequency, and the
median clock offset (system clock - Iridium time, IBC frames) used by the real-time QDG. Checks:
  1. orbits and time base: each IRA satellite is matched to its TLE satellite (directions, as
     ira_doppler_2step.py: the IRA altitude is biased); the fitted time shift is the error of the time used
     by the QDG (system clock corrected by the IBC offset) plus the TLE drift: it should be ~0
  2. Doppler model: frequency - F_RA - Doppler(TLE, at the GNSS fix) = receiver offset b, per satellite;
     it should be the same for all satellites and close to the QDG / two-step b
  3. association: the satellite chosen by Doppler at the GNSS fix (as pdoa_solve.py) is the one that sent
     the frame
  4. beam centres (IRA frames with a ground point): distance to the GNSS fix
The GNSS fix is the median of the app's $POS lines (or --ref-npy); only distances and errors are printed.
Usage: verif_ira.py IRA_JSONL [--tle FILE] [--log APP_LOG | --ref-npy FILE] [--h 200]
"""
import argparse
import glob
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tle_orbits
from iri_common import C, F_RA, llh2ecef, horiz_err

APP = os.path.expanduser("~/EliseSDR")


def ref_from_log(path):
    """Median (lat, lon, h) of the $POS lines of an app log (fields 8-10)."""
    d = [l.split(",")[8:11] for l in open(path, errors="replace") if l.startswith("$POS")]
    if not d:
        return None
    return np.median(np.array(d, float), axis=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ira", nargs="?", help="ira_*.jsonl (default: newest in ~/EliseSDR/iridium)")
    ap.add_argument("--tle", default=next((f for f in (f"{APP}/iridium/iridium-supgp.tle", f"{APP}/iridium/iridium-NEXT.tle")
                                             if os.path.exists(f)), None), help="operator SupGP preferred over the public GP")
    ap.add_argument("--log", help="app log with $POS lines (default: newest ~/EliseSDR/elisesdr_*.log)")
    ap.add_argument("--ref-npy")
    ap.add_argument("--tol", type=float, default=300.0, help="association tolerance (Hz)")
    a = ap.parse_args()
    if a.tle is None:
        ap.error(f"no TLE file in {APP}/iridium (run the app's Iridium page once, or give --tle)")
    files = glob.glob(f"{APP}/iridium/ira_*.jsonl")
    if not a.ira and not files:
        raise SystemExit(f"no ira_*.jsonl in {APP}/iridium: run Iridium in the app first (or give the file)")
    fn = a.ira or max(files, key=os.path.getmtime)
    rows = []
    for l in open(fn, errors="replace"):
        try:
            rows.append(json.loads(l))
        except ValueError:
            pass                                  # truncated last line (app stopped while writing)
    sv = [r for r in rows if r["sv"] and 700 < r["alt_km"] < 900 and r["sat"] > 0]
    gp = [r for r in rows if not r["sv"]]
    print(f"{os.path.basename(fn)}: {len(rows)} IRA frames, {len(sv)} with a satellite position, "
          f"{len(gp)} with a beam centre, {len({r['sat'] for r in sv})} satellites")
    if a.ref_npy:
        ref = np.load(a.ref_npy)
    else:
        logs = glob.glob(f"{APP}/elisesdr_*.log")
        if not a.log and not logs:
            raise SystemExit("no app log: give --log or --ref-npy")
        lg = a.log or max(logs, key=os.path.getmtime)
        ref = ref_from_log(lg)
        if ref is None:
            raise SystemExit(f"no $POS in {lg}: give --ref-npy")
    X = llh2ecef(np.array([ref[0]]), np.array([ref[1]]), ref[2])[0]
    up = X / np.linalg.norm(X)
    sats = tle_orbits.load_tle(a.tle)
    # the app QDG applies its current median offset to all bursts of a solve: same here, with the last
    # value logged (the per-frame value is NaN for the first IBC points, then noisy)
    off = np.array([r["clock_off_s"] if r["clock_off_s"] is not None else np.nan for r in sv], float)
    fin = np.isfinite(off)
    off0 = off[fin][-1] if fin.any() else 0.0
    t = np.array([r["wall_ms"] for r in sv]) / 1e3 - off0          # transmit time, as the app QDG
    print(f"time base: IBC clock correction {off0 * 1e3:+.0f} ms (last median, logged on {fin.sum()}/{len(sv)} frames, "
          f"range {np.ptp(off[fin]) * 1e3 if fin.any() else 0:.0f} ms)" if fin.any() else "time base: system clock (no IBC offset yet)")
    sid = np.array([r["sat"] for r in sv])
    p = np.array([[r["x"], r["y"], r["z"]] for r in sv], float)
    u = p / np.linalg.norm(p, axis=1, keepdims=True)
    f = np.array([r["freq_hz"] for r in sv])

    # 1. orbits and time base, 2. Doppler offset per satellite
    print("\n1-2. per satellite: TLE match, time shift, direction rms, offset b at the GNSS fix")
    name_of, b_all = {}, []
    for s in np.unique(sid):
        i = np.where(sid == s)[0]
        if len(i) < 3:
            continue
        name, dt, _ = tle_orbits.match(sats, t[i], u[i] * (6378e3 + 775e3))
        if name is None:
            print(f"  IRA {s:3d}: no TLE match"); continue
        name_of[s] = name
        P, V = tle_orbits.pv_ecef(sats[name], t[i] + dt)
        res = np.linalg.norm(u[i] - P / np.linalg.norm(P, axis=1, keepdims=True), axis=1) * 7153e3
        P0, V0 = tle_orbits.pv_ecef(sats[name], t[i])                 # no shift: what the QDG uses
        r = P0 - X
        rho = np.linalg.norm(r, axis=1)
        fd = -F_RA / C * np.sum(r * V0, axis=1) / rho
        el = np.degrees(np.arcsin(r @ up / rho))
        b = f[i] - F_RA - fd
        b_all += list(b)
        print(f"  IRA {s:3d} = {name:12s} {len(i):4d} frames, {np.ptp(t[i]):4.0f} s, el {el.min():4.0f}-{el.max():3.0f} deg | "
              f"shift {dt:+6.2f} s, dir rms {np.sqrt(np.mean(res ** 2)) / 1e3:5.2f} km | "
              f"b median {np.median(b):+6.0f} Hz, spread (IQR) {np.subtract(*np.percentile(b, [75, 25])):4.0f} Hz")
    if b_all:
        print(f"  all satellites: b median {np.median(b_all):+.0f} Hz")

    # 3. association by Doppler at the GNSS fix, as pdoa_solve.py
    b0 = np.median(b_all) if b_all else 0.0
    names = list(sats)
    PV = [tle_orbits.pv_ecef(sats[n], t) for n in names]
    Pk = np.stack([q[0] for q in PV], 1); Vk = np.stack([q[1] for q in PV], 1)    # (K, S, 3)
    r = Pk - X
    rho = np.linalg.norm(r, axis=-1)
    fdk = -F_RA / C * np.sum(r * Vk, axis=-1) / rho
    vis = (r @ up) / rho > 0
    resk = np.where(vis, np.abs(f[:, None] - F_RA - fdk - b0), np.inf)
    pick = np.argmin(resk, axis=1)
    okk = resk[np.arange(len(t)), pick] < a.tol
    known = np.array([s in name_of for s in sid])
    good = np.array([names[pick[k]] == name_of.get(sid[k]) for k in range(len(t))])
    m = okk & known
    print(f"\n3. association by Doppler at the GNSS fix (b {b0:+.0f} Hz, within {a.tol:.0f} Hz): "
          f"{m.sum()}/{known.sum()} frames associated, {(good & m).sum()} to the satellite that sent them "
          f"({100 * (good & m).sum() / max(m.sum(), 1):.0f} %)")

    # 4. beam centres
    if gp:
        q = np.array([[r["x"], r["y"], r["z"]] for r in gp], float)
        # geocentric -> geodetic latitude (the reference is geodetic; ~0.19 deg = 20 km at 45 deg)
        lat = np.degrees(np.arctan(np.tan(np.arctan2(q[:, 2], np.hypot(q[:, 0], q[:, 1]))) / (1 - 6.69437999014e-3)))
        lon = np.degrees(np.arctan2(q[:, 1], q[:, 0]))
        e = horiz_err(lat, lon, ref)[0] / 1e3
        print(f"\n4. beam centres: {len(gp)} frames, distance to the GNSS fix median {np.median(e):.0f} km, "
              f"min {e.min():.0f} km, max {e.max():.0f} km (4 km quantisation)")


if __name__ == "__main__":
    main()
