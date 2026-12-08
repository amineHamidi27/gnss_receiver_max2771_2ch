#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Step C.3: position of the receiver from the compressed Iridium bursts - QDG vs two-step.

Unknowns: latitude, longitude (height fixed) and the receiver frequency offset b (TCXO), common to all
bursts. The satellites come from TLE (SGP4); a burst may come from any satellite in view: no decoding,
no association.
  QDG     : E(p, b) = sum_k sum_s vis_ks D_k[ bin(fd_ks(p) + b) ]   D_k = compressed SNR spectrum of burst k,
            max-filtered (wide at the coarse levels, +-1 bin at the end) minus its mean: a satellite that
            did not send burst k adds ~0 on average, the one that did adds its SNR
  2 steps : J(p, b) = sum_k min( min_s (FOA_k - fd_ks(p) - b)^2, tau^2 )   on the bursts above THR2_DB
Coarse to fine (LEVELS): position grid, b range, table width and clip shrink together.

Usage: iri_solve.py BURSTS.npz TLE [--ref lat,lon,h | --ref-npy file] [--h m] [--b-hz value]
Only the error is printed when a reference is given (coordinates of the receiver stay private).
"""
import argparse
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from iri_common import F_RA, llh2ecef, sat_states, predict, grid, horiz_err

EL_MASK = 0.0          # deg (set by --elmask)
THR2_DB = 13.0         # two-step: bursts whose peak SNR in the 2.56 ms frame exceeds this


def load(path):
    z = np.load(path)
    nfft, fs = int(z["nfft"]), float(z["fs"])
    K = len(z["t"])
    T = np.zeros((K, nfft), np.float32)
    T[z["frame"], z["bin"].astype(np.int64) % nfft] = z["snr"]
    return z, T, nfft, fs


def dilate(T, w):
    """Max-filter of +-w bins along frequency, minus the noise mean of each spectrum, taken outside the
    peak region (the mean over all bins would include the burst itself and penalise every satellite in
    view, pulling the fix towards places that see fewer satellites)."""
    from scipy.ndimage import maximum_filter1d
    D = maximum_filter1d(T, size=2 * w + 1, axis=1, mode="wrap")
    n = D.shape[1]
    pk = np.argmax(D, axis=1)
    dist = np.abs((np.arange(n)[None, :] - pk[:, None] + n // 2) % n - n // 2)
    out = dist > w + 40                                   # outside the tone main lobe (+-13 bins) + margin
    mu = (D * out).sum(axis=1) / np.maximum(out.sum(axis=1), 1)
    return D - mu[:, None]


def costs(lat, lon, h, b_list, ctx, which, D, tau, w=1):
    """Cost (G, B) for grid points (lat, lon) and offsets b_list. which: 'qdg' (table D) or '2s' (clip tau)."""
    T, nfft, fs, P, V, foa, sel, dcen = ctx
    X = llh2ecef(lat, lon, h)
    out = np.empty((len(lat), len(b_list)))
    kk = np.arange(T.shape[0])[None, :, None]
    for s in range(0, len(lat), 32):
        fd, vis = predict(X[s:s + 32], P, V, EL_MASK)            # (g, K, S)
        fd = fd + dcen
        for j, b in enumerate(b_list):
            if which == "qdg" and w == 0:
                x = (fd + b) * nfft / fs                             # fine level: linear interpolation
                i0 = np.floor(x).astype(np.int64); fr = x - i0
                val = D[kk, i0 % nfft] * (1 - fr) + D[kk, (i0 + 1) % nfft] * fr
                out[s:s + 32, j] = np.where(vis, val, 0.0).sum(axis=(1, 2))
            elif which == "qdg":
                kb = np.rint((fd + b) * nfft / fs).astype(np.int64) % nfft
                out[s:s + 32, j] = np.where(vis, D[kk, kb], 0.0).sum(axis=(1, 2))
            else:
                r = (foa[None, :, None] - fd - b) ** 2
                r = np.where(vis, r, np.inf).min(axis=2)
                out[s:s + 32, j] = -np.minimum(r[:, sel], tau ** 2).sum(axis=1)
    return out


# coarse to fine: (grid half-size m, step m, b half-range Hz, b step Hz, table half-width bins, tau Hz)
# the Doppler moves by up to ~40 Hz per km: each level tolerates the error of its own grid step
LEVELS_LEGACY = ((1200e3, 40e3, 1500.0, 250.0, 26, 1200.0),
                 (120e3, 10e3, 800.0, 100.0, 8, 600.0),
                 (30e3, 2e3, 250.0, 25.0, 3, 300.0),
                 (4e3, 250.0, 60.0, 10.0, 1, 100.0),
                 (400.0, 25.0, 10.0, 2.0, 1, 50.0),
                 (40.0, 5.0, 2.0, 1.0, 1, 50.0))
# 2026-12-06: with +-1 bin at the fine levels the tone peak is a ~60 Hz plateau along which position and b
# slide together (found while porting to the app: 2.1 km on synthetic bursts). Fine levels now use the
# undilated table with linear interpolation, and ties take the centre of the tied points (--legacy: old).
LEVELS = ((1200e3, 40e3, 1500.0, 250.0, 26, 1200.0),
          (120e3, 10e3, 800.0, 100.0, 8, 600.0),
          (30e3, 2e3, 250.0, 25.0, 3, 300.0),
          (8e3, 500.0, 120.0, 10.0, 0, 100.0),
          (400.0, 25.0, 10.0, 2.0, 0, 50.0),
          (40.0, 5.0, 2.0, 1.0, 0, 50.0))
LEGACY = False


def solve(ctx, h, which, lat_c=46.5, lon_c=2.5, b_fixed=None):
    T = ctx[0]
    b = 0.0 if b_fixed is None else b_fixed
    tables = {}
    for half, step, bh, bs, w, tau in (LEVELS_LEGACY if LEGACY else LEVELS):
        if which == "qdg" and w not in tables:
            tables[w] = dilate(T, w) if w > 0 else dilate(T, 0)
        lat, lon = grid(lat_c, lon_c, half, step)
        bl = np.array([b]) if b_fixed is not None else b + np.arange(-bh, bh + bs / 2, bs)
        c = costs(lat, lon, h, bl, ctx, which, tables.get(w), tau, w)
        if LEGACY:
            i, j = np.unravel_index(np.argmax(c), c.shape)
            lat_c, lon_c, b = lat[i], lon[i], bl[j]
        else:          # centre of the connected tied region around the best point (as the app's plateauCentre)
            from scipy.ndimage import label
            ng = int(round(np.sqrt(len(lat))))
            tie = (c >= c.max() - 1e-9 * abs(c.max())).reshape(ng, ng, len(bl))
            lab, _ = label(tie)
            ib = np.unravel_index(np.argmax(c), (ng, ng, len(bl)))
            sel = (lab == lab[ib]).reshape(len(lat), len(bl))
            ii, jj = np.nonzero(sel)
            lat_c, lon_c, b = lat[ii].mean(), lon[ii].mean(), bl[jj].mean()
    return lat_c, lon_c, b, c.max()


def fit_share(ctx, lat, lon, h, b, tol=50.0):
    """Share of the two-step bursts whose FOA is within tol Hz of a satellite prediction at the fix."""
    T, nfft, fs, P, V, foa, sel, dcen = ctx
    fd, vis = predict(llh2ecef(np.array([lat]), np.array([lon]), h), P, V, EL_MASK)
    if not sel.any():
        return 0.0
    r = np.where(vis[0], np.abs(foa[:, None] - fd[0] - dcen - b), np.inf).min(axis=1)
    return float(np.mean(r[sel] < tol))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bursts"); ap.add_argument("tle")
    ap.add_argument("--ref"); ap.add_argument("--ref-npy"); ap.add_argument("--h", type=float, default=None)
    ap.add_argument("--b-hz", type=float, default=None)
    ap.add_argument("--methods", default="qdg,2s")
    ap.add_argument("--thr2", type=float, default=THR2_DB, help="two-step burst threshold (dB)")
    ap.add_argument("--elmask", type=float, default=0.0,
                    help="elevation mask (deg). 0: the 2026-12-06 test received IRIDIUM 171 at 3-7 deg, SNR ~30 dB")
    ap.add_argument("--save", help="write the estimates (lat lon b) to this file (private)")
    ap.add_argument("--legacy", action="store_true", help="schedule before 2026-12-06 (+-1 bin at the fine levels)")
    a = ap.parse_args()
    ref = None
    if a.ref:
        ref = np.array([float(v) for v in a.ref.split(",")])
    elif a.ref_npy:
        ref = np.load(a.ref_npy)
    h = a.h if a.h is not None else (ref[2] if ref is not None else 300.0)
    z, T, nfft, fs = load(a.bursts)
    t, foa, peak = z["t"], z["foa"], z["peak"]
    names, P, V = sat_states(a.tle, t)
    dcen = F_RA - float(z["f_center_rf"])
    sel = 10 * np.log10(np.maximum(peak, 1e-9)) > a.thr2
    ctx = (T, nfft, fs, P, V, foa, sel, dcen)
    global EL_MASK, LEGACY
    EL_MASK = a.elmask
    LEGACY = a.legacy
    print(f"{len(t)} bursts ({sel.sum()} above {a.thr2:.0f} dB for the two-step), {len(names)} satellites "
          f"in view over {np.ptp(t):.0f} s, noise att {float(z['att']):+.0f} dB")
    res = {}
    for which in a.methods.split(","):
        if which == "2s" and not sel.any():
            print("  2-step : no burst above the threshold, quality  0.000")
            continue
        lat, lon, b, c = solve(ctx, h, which, b_fixed=a.b_hz)
        res[which] = (lat, lon, b)
        # quality: QDG = mean SNR collected per burst; 2-step = share of bursts within 50 Hz of the fit
        if which == "qdg":
            q = c / len(t)
        else:
            q = fit_share(ctx, lat, lon, h, b)
        msg = f"  {'QDG' if which == 'qdg' else '2-step':7s}: b {b:+7.0f} Hz, quality {q:6.3f}"
        if ref is not None:
            e, dn, de = horiz_err(lat, lon, ref)
            msg += f", error {e/1e3:7.2f} km (N {dn/1e3:+.2f}, E {de/1e3:+.2f})"
        print(msg, flush=True)
    if a.save:
        with open(a.save, "w") as f:
            for k, (lat, lon, b) in res.items():
                f.write(f"{k} {lat:.6f} {lon:.6f} {b:.1f}\n")


if __name__ == "__main__":
    main()
