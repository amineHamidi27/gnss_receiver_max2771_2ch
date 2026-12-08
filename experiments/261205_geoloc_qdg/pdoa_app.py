#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Baseline azimuth of two antennas from the EliseSDR app log (no raw capture): pdoa_YYYYMMDD_HHMMSS.jsonl.

The app writes one line per demodulated Iridium burst when CH1 and CH2 are on the same LO (conf elise_IRIDIUM2):
wall time, Iridium clock offset, burst frequency, coherence and phase dphi = arg(sum x1 conj x2) between the
channels (same samples, same filter; whole burst). Same model as pdoa_solve.py:
  dphi = 2 pi / lambda * (d . u) + phi0   (mod 2 pi), d from the CH2 antenna to the CH1 antenna, horizontal
Steps:
  1. ring-alert bursts only (|f - F_RA| < 50 kHz: the satellite is found from the Doppler), coherence >= COH
  2. receiver offset b: mode of f - F_RA - fd over all (burst, visible satellite) pairs at the reference position
  3. each burst goes to the one satellite within GATE Hz of b (no second one within 2 GATE)
  4. azimuth and phi0 maximising the phasor coherence R; second peak (mirror ambiguity of near-polar passes)
  --swap-at HH:MM[:SS] (local time): antennas swapped during the session without stopping the app (same
  phi0, same LO lock): the two halves are fitted apart and the azimuth must turn by 180 deg; also the
  joint fit with the baseline reversed after the swap, which shares phi0.
Only azimuths and errors are printed (the reference position is used, never shown).
Usage: pdoa_app.py LOG.jsonl [LOG2.jsonl ...] --tle FILE --ref-npy FILE [--base 0.20] [--swap-at 11:30]
"""
import argparse
import datetime
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from iri_common import F_RA, llh2ecef, sat_states, predict
from pdoa_solve import directions, fit_azimuth, LAM


def load(paths):
    t, f, coh, dphi = [], [], [], []
    for p in paths:
        for line in open(p, errors="replace"):
            try:
                r = json.loads(line)
            except ValueError:
                continue                                   # line cut by a stop of the app
            if r.get("freq_hz") is None or r.get("dphi_rad") is None or r.get("coh") is None:
                continue
            off = r.get("clock_off_s")
            t.append(r["wall_ms"] / 1e3 - (off if off is not None else 0.0))   # Iridium transmit time
            f.append(r["freq_hz"]); coh.append(r["coh"]); dphi.append(r["dphi_rad"])
    return np.array(t), np.array(f), np.array(coh), np.array(dphi)


def fit(dphi, U, base, label):
    az, R, phi0 = fit_azimuth(dphi, U, base)
    i = np.argmax(R)
    far = np.abs(np.angle(np.exp(1j * (az - az[i])))) > np.radians(20)
    j = np.argmax(np.where(far, R, -1))
    d = base * np.array([np.sin(az[i]), np.cos(az[i]), 0.0])
    res = np.angle(np.exp(1j * (dphi - 2 * np.pi / LAM * U @ d - phi0[i])))
    print(f"{label}: azimuth CH2 -> CH1 {np.degrees(az[i]):5.1f} deg, R = {R[i]:.2f} "
          f"(second {np.degrees(az[j]):5.1f} deg, R = {R[j]:.2f}), phi0 {np.degrees(phi0[i]):+4.0f} deg, "
          f"residual {np.degrees(np.sqrt(np.mean(res ** 2))):.0f} deg rms, {len(dphi)} bursts")
    return az, R, phi0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--tle", required=True)
    ap.add_argument("--ref-npy", required=True, help="reference position (lat, lon, h) measured at this place")
    ap.add_argument("--base", type=float, default=0.20, help="antenna spacing, centre to centre (m)")
    ap.add_argument("--coh", type=float, default=0.2)
    ap.add_argument("--gate", type=float, default=60.0, help="Doppler association gate (Hz)")
    ap.add_argument("--swap-at", help="local time HH:MM[:SS] of the antenna swap (same session)")
    ap.add_argument("--save", help="figure prefix")
    a = ap.parse_args()
    ref = np.load(a.ref_npy)
    t, f, coh, dphi = load(a.logs)
    ra = (np.abs(f - F_RA) < 50e3) & (coh >= a.coh)
    print(f"{len(t)} bursts in the log, {ra.sum()} ring-alert bursts with coherence >= {a.coh} "
          f"(median coherence {np.median(coh[np.abs(f - F_RA) < 50e3]) if np.any(np.abs(f - F_RA) < 50e3) else np.nan:.2f})")
    if ra.sum() < 20:
        raise SystemExit("too few ring-alert bursts (is CH2 on the same LO as CH1? conf elise_IRIDIUM2)")
    t, f, dphi = t[ra], f[ra], dphi[ra]

    X = llh2ecef(np.array([ref[0]]), np.array([ref[1]]), float(ref[2]))
    names, P, V = sat_states(a.tle, t, ref[0], ref[1])
    fd, vis = predict(X, P, V, 0.0)
    cand = np.where(vis[0], f[:, None] - F_RA - fd[0], np.nan)            # b if burst k came from satellite s
    c = cand[np.isfinite(cand) & (np.abs(cand) < 3000)]
    h, e = np.histogram(c, bins=np.arange(-3000, 3001, 10))
    m = e[np.argmax(h)] + 5
    b = np.median(c[np.abs(c - m) < 30])
    res = np.abs(cand - b)
    idx = np.nanargmin(np.where(np.isfinite(res), res, np.inf), axis=1)
    best = res[np.arange(len(t)), idx]
    nnear = np.sum(np.nan_to_num(res, nan=np.inf) < 2 * a.gate, axis=1)
    ok = (best < a.gate) & (nnear == 1)
    print(f"receiver offset b {b:+.0f} Hz; {ok.sum()} bursts given to {len(set(idx[ok]))} satellites "
          f"(|f - fd - b| < {a.gate:.0f} Hz, unambiguous)")
    if ok.sum() < 20:
        raise SystemExit("too few associated bursts")
    t, dphi, idx, P = t[ok], dphi[ok], idx[ok], P[ok]
    U = directions(ref[0], ref[1], float(ref[2]), P, idx)

    curves = [("toute la session", *fit(dphi, U, a.base, "whole session"))]
    if a.swap_at:
        day = datetime.datetime.fromtimestamp(np.median(t)).date()
        hm = [int(v) for v in a.swap_at.split(":")] + [0]
        ts = datetime.datetime(day.year, day.month, day.day, hm[0], hm[1], hm[2]).timestamp()
        bef, aft = t < ts - 30, t > ts + 30                                # 30 s margin around the swap
        if bef.sum() < 20 or aft.sum() < 20:
            raise SystemExit(f"too few bursts around the swap: {bef.sum()} before, {aft.sum()} after")
        az1, R1, p1 = fit(dphi[bef], U[bef], a.base, "before the swap")
        az2, R2, p2 = fit(dphi[aft], U[aft], a.base, "after the swap ")
        i1, i2 = np.argmax(R1), np.argmax(R2)
        turn = (np.degrees(az2[i2] - az1[i1]) + 360) % 360
        print(f"turn of the azimuth: {turn:.1f} deg (expected 180); phi0 change {np.degrees(np.angle(np.exp(1j * (p2[i2] - p1[i1])))):+.0f} deg "
              f"(expected 0: same LO lock)")
        # joint fit: baseline d before, -d after, one phi0
        sgn = np.where(aft, -1.0, 1.0)[bef | aft]
        dj, Uj = dphi[bef | aft], U[bef | aft] * sgn[:, None]
        curves.append(("avant", az1, R1, p1)); curves.append(("après", az2, R2, p2))
        curves.append(("commun (base retournée après)", *fit(dj, Uj, a.base, "joint (d, then -d)")))

    if a.save:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(8, 4))
        for lab, az, R, _ in curves:
            ax.plot(np.degrees(az), R, label=lab)
        ax.set_xlabel("azimut de CH2 → CH1 (°, depuis le nord)"); ax.set_ylabel("cohérence de phase R")
        ax.grid(alpha=0.3); ax.legend(fontsize=8)
        ax.set_title(f"PDOA depuis l'appli, base {a.base * 100:.0f} cm")
        fig.tight_layout(); fig.savefig(a.save + ".png", dpi=110)
        print(f"written {a.save}.png")


if __name__ == "__main__":
    main()
