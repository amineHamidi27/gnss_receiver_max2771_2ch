#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Doppler + interferometric phase (PDOA) on the Iridium ring-alert bursts, two antennas (pdoa_test.sh).

Model (spectrum sense P on both channels): a satellite in the unit direction u (local East, North, Up) gives
  dphi = arg(x1 conj(x2)) = 2 pi / lambda * (d . u) + phi0      (mod 2 pi)
with d the baseline from the CH2 antenna to the CH1 antenna (horizontal, known length, unknown azimuth) and
phi0 the phase offset between the two MAX2771 channels (unknown, constant). No ambiguity to resolve by hand:
the fit maximises the phasor coherence R = |mean exp(j (dphi - 2 pi / lambda d.u))| (phi0 = its argument).
Steps:
  1. position from the Doppler (QDG and two-step, iri_solve.py) - the phase is not used
  2. each burst of pdoa.csv is given to the satellite whose Doppler fits it at that fix (within 60 Hz);
     the QDG fix if it agrees with the two-step fix (50 km, 50 Hz), else the two-step one
  3. baseline azimuth and phi0 at the Doppler fix: R(azimuth), residual phase
  4. position from the phase alone (association kept): R over a grid around the Doppler fix
Only errors are printed (reference: ref_gps_llh.npy of a capture made at the same place).
Usage: pdoa_solve.py PDOA_DIR TLE --ref-npy FILE [--base 0.5] [--coh 0.2]
"""
import argparse
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import iri_solve
from iri_common import C, F_RA, llh2ecef, sat_states, predict, horiz_err

LAM = C / F_RA


def haversine_km(la1, lo1, la2, lo2):
    p1, p2, dl = np.radians(la1), np.radians(la2), np.radians(lo2 - lo1)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(a))


def enu_basis(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    e = np.array([-np.sin(lo), np.cos(lo), 0.0])
    n = np.array([-np.sin(la) * np.cos(lo), -np.sin(la) * np.sin(lo), np.cos(la)])
    u = np.array([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])
    return np.stack([e, n, u])                        # rows: E, N, U


def directions(lat, lon, h, P, idx):
    """Unit vectors (K, 3) in ENU from (lat, lon, h) to the satellite idx[k] of burst k (P: (K, S, 3))."""
    X = llh2ecef(lat, lon, h)
    r = P[np.arange(len(idx)), idx] - X
    r /= np.linalg.norm(r, axis=1, keepdims=True)
    return r @ enu_basis(lat, lon).T


def fit_azimuth(dphi, U, base, az=np.radians(np.arange(0.0, 360.0, 0.5))):
    """R(azimuth) and phi0 for a horizontal baseline of length base (m)."""
    d = base * np.stack([np.sin(az), np.cos(az), np.zeros_like(az)], 1)      # (A, 3) East, North, Up
    model = 2 * np.pi / LAM * (U @ d.T)                                      # (K, A)
    z = np.exp(1j * (dphi[:, None] - model)).mean(axis=0)
    return az, np.abs(z), np.angle(z)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir"); ap.add_argument("tle")
    ap.add_argument("--ref-npy", required=True)
    ap.add_argument("--base", type=float, default=0.5, help="antenna spacing (m)")
    ap.add_argument("--coh", type=float, default=0.2, help="bursts with a lower CH1/CH2 coherence are left out")
    ap.add_argument("--fix", choices=["auto", "qdg", "2s"], default="auto",
                    help="Doppler fix for the association (auto: QDG if it agrees with the two-step fix)")
    ap.add_argument("--at", help="also print R and phi0 at these azimuths (deg, comma separated)")
    ap.add_argument("--save", help="figure prefix")
    a = ap.parse_args()
    ref = np.load(a.ref_npy)
    h = float(ref[2])
    t0 = json.load(open(f"{a.dir}/ch1/ra_meta.json"))["t_start_unix"]

    # 1. Doppler position (QDG and two-step), as iri_solve.py
    z, T, nfft, fs = iri_solve.load(f"{a.dir}/ch1/b_P.npz")
    t, foa, peak = z["t"], z["foa"], z["peak"]
    names, P, V = sat_states(a.tle, t)
    dcen = F_RA - float(z["f_center_rf"])
    sel = 10 * np.log10(np.maximum(peak, 1e-9)) > iri_solve.THR2_DB
    ctx = (T, nfft, fs, P, V, foa, sel, dcen)
    fixes = {}
    for which in ("qdg", "2s"):
        lat, lon, b, _ = iri_solve.solve(ctx, h, which)
        fixes[which] = (lat, lon, b)
        e, dn, de = horiz_err(lat, lon, ref)
        print(f"Doppler {'QDG' if which == 'qdg' else '2-step':7s}: error {e / 1e3:6.2f} km, b {b:+.0f} Hz")
    # fix used for the association: QDG if it agrees with the two-step fix (within 50 km and 50 Hz of b), as the
    # app (QdgSolver.consistent): the QDG cost can peak on a second hot spot far along the same parallel
    # (2026-12-07: 1348 km, b -318 Hz; the former rule |b| < 500 Hz let it through)
    qa, qb = fixes["qdg"], fixes["2s"]
    agree = haversine_km(qa[0], qa[1], qb[0], qb[1]) <= 50.0 and abs(qa[2] - qb[2]) <= 50.0
    use = ("qdg" if agree else "2s") if a.fix == "auto" else a.fix
    if a.fix == "auto" and not agree:
        print(f"QDG rejected: {haversine_km(qa[0], qa[1], qb[0], qb[1]):.0f} km and {qa[2] - qb[2]:+.0f} Hz from the two-step fix")
    lat0, lon0, b0 = fixes[use]
    print(f"association and phase fit at the {'QDG' if use == 'qdg' else '2-step'} fix")

    # 2. phase bursts and their satellite (Doppler association at the QDG fix)
    R = np.loadtxt(f"{a.dir}/pdoa.csv", delimiter=",")
    keep = R[:, 4] >= a.coh                                   # cohP
    tk, fk, dphi = t0 + R[keep, 0], R[keep, 1], R[keep, 5]
    nP, Pk, Vk = sat_states(a.tle, tk)
    fd, vis = predict(llh2ecef(np.array([lat0]), np.array([lon0]), h), Pk, Vk, 0.0)
    res = np.where(vis[0], np.abs(fk[:, None] - fd[0] - b0), np.inf)
    idx = np.argmin(res, axis=1)
    ok = res[np.arange(len(idx)), idx] < 60.0
    print(f"{keep.sum()} phase bursts (coherence >= {a.coh}), {ok.sum()} given to a satellite "
          f"({len(set(idx[ok]))} satellites)")
    if ok.sum() < 5:
        raise SystemExit("too few associated bursts for the phase fit")
    tk, dphi, idx, Pk = tk[ok], dphi[ok], idx[ok], Pk[ok]

    # 3. baseline azimuth and phi0 at the Doppler fix
    U = directions(lat0, lon0, h, Pk, idx)
    az, Raz, phi0 = fit_azimuth(dphi, U, a.base)
    i = np.argmax(Raz)
    d = a.base * np.array([np.sin(az[i]), np.cos(az[i]), 0.0])
    resid = np.angle(np.exp(1j * (dphi - 2 * np.pi / LAM * U @ d - phi0[i])))
    # second best azimuth more than 20 deg away (ambiguity)
    far = np.abs(np.angle(np.exp(1j * (az - az[i])))) > np.radians(20)
    j = np.argmax(np.where(far, Raz, -1))
    print(f"baseline CH2 -> CH1: azimuth {np.degrees(az[i]):.1f} deg (from North, clockwise), "
          f"R = {Raz[i]:.2f} (second {np.degrees(az[j]):.0f} deg, R = {Raz[j]:.2f}), "
          f"phi0 {np.degrees(phi0[i]):+.0f} deg, residual phase rms {np.degrees(np.sqrt(np.mean(resid ** 2))):.0f} deg")
    # same at the reference position (shows how much the Doppler fix error matters)
    Ur = directions(ref[0], ref[1], h, Pk, idx)
    if a.at:
        for v in a.at.split(","):
            k = np.argmin(np.abs(np.angle(np.exp(1j * (az - np.radians(float(v)))))))
            print(f"  at azimuth {np.degrees(az[k]):5.1f} deg: R = {Raz[k]:.2f}, phi0 {np.degrees(phi0[k]):+.0f} deg")
    azr, Rr, _ = fit_azimuth(dphi, Ur, a.base)
    print(f"  (at the GPS reference: azimuth {np.degrees(azr[np.argmax(Rr)]):.1f} deg, R = {Rr.max():.2f})")

    # 4. position from the phase alone (association kept), grid around the Doppler fix
    best = (-1, None)
    for half, step in ((60e3, 3e3), (6e3, 300.0)):
        g = np.arange(-half, half + step / 2, step)
        c0 = best[1] if best[1] is not None else (lat0, lon0)
        for dn in g:
            for de in g:
                la = c0[0] + np.degrees(dn / 6371e3)
                lo = c0[1] + np.degrees(de / (6371e3 * np.cos(np.radians(c0[0]))))
                r = fit_azimuth(dphi, directions(la, lo, h, Pk, idx), a.base,
                                az=np.radians(np.arange(0.0, 360.0, 2.0)))[1].max()
                if r > best[0]:
                    best = (r, (la, lo))
    e, _, _ = horiz_err(best[1][0], best[1][1], ref)
    e0, _, _ = horiz_err(lat0, lon0, ref)
    print(f"phase alone: error {e / 1e3:.2f} km (R = {best[0]:.2f}) | Doppler fix used {e0 / 1e3:.2f} km")

    if a.save:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(10, 3.8))
        ax[0].plot(np.degrees(az), Raz); ax[0].set_xlabel("azimut de CH2 → CH1 (°, depuis le nord)")
        ax[0].set_ylabel("cohérence de phase R"); ax[0].grid(alpha=0.3)
        ax[1].scatter(tk - t0, np.degrees(resid), c=idx, s=10, cmap="tab10")
        ax[1].set_xlabel("temps (s)"); ax[1].set_ylabel("phase résiduelle (°)"); ax[1].set_ylim(-180, 180)
        ax[1].grid(alpha=0.3)
        fig.suptitle(f"Iridium, 2 antennes ({a.base * 100:.0f} cm) : orientation et résidus")
        fig.tight_layout(); fig.savefig(a.save + ".png", dpi=110)
        print(f"written {a.save}.png")


if __name__ == "__main__":
    main()
