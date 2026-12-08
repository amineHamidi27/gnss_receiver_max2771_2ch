#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Does Iridium keep the TCXO on time while GPS is jammed? (capture + digital jamming, run.sh)

Inputs (DIR): gnss_clean.log / gnss_jam.log (pocket_trk on the clean and on the CH2-jammed capture),
ch1/b_P.npz + ch1/ra_meta.json (Iridium ring-alert bursts of CH1, untouched by the jammer), brouillage.txt.
  - truth: TCXO error eps(t) from the clean GNSS (slope of the receiver clock bias, 60 s windows)
  - GNSS under jamming: availability of fixes and C/N0 per J/N step, eps where still available
  - Iridium: each burst gives b = foa - fd - (F_RA - f_centre) for its satellite (Doppler association at the
    position fixed before the jam), eps_iri = -b / F_LO per 60 s; calibrated against GNSS before the jam only
    (Iridium carrier and orbit offsets), then used alone during the jam
  - holdover errors during the jam: free-running TCXO (last GNSS value) against Iridium-disciplined
Only errors are printed (the position is used, never shown).
Usage: jam_iridium.py DIR --tle FILE [--t0 240 --t1 480] [--save PREFIX]
"""
import argparse
import json
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "261205_geoloc_qdg"))
import tle_orbits
import osc_iridium as O
from iri_common import C, F_RA, llh2ecef
from iri_extract import MARGIN

WIN = 60.0


def cn0_per_step(log, edges):
    """Median C/N0 of the GNSS channels in lock, per interval of file time (s)."""
    t, c = [], []
    for l in open(log, errors="replace"):
        if l.startswith("$CH,"):
            r = l.split(",")
            t.append(float(r[1])); c.append(float(r[8]))
    t, c = np.array(t), np.array(c)
    return [np.median(c[(t >= a) & (t < b)]) if np.any((t >= a) & (t < b)) else np.nan for a, b in zip(edges[:-1], edges[1:])]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir"); ap.add_argument("--tle", required=True)
    ap.add_argument("--t0", type=float, default=240.0); ap.add_argument("--t1", type=float, default=480.0)
    ap.add_argument("--steps", default="0,5,10,15,20,25,30,35")
    ap.add_argument("--gate", type=float, default=60.0, help="tight association gate (Hz)")
    ap.add_argument("--min-cal", type=int, default=10, help="bursts to calibrate a satellite")
    ap.add_argument("--min-win", type=int, default=20, help="bursts per 60 s window")
    ap.add_argument("--save")
    a = ap.parse_args()
    steps = [float(v) for v in a.steps.split(",")]
    tf0 = json.load(open(f"{a.dir}/ch1/ra_meta.json"))["t_start_unix"] - MARGIN     # unix time of file t = 0
    J0, J1 = tf0 + a.t0, tf0 + a.t1

    tc, ec, ref, _ = O.gnss_clock(f"{a.dir}/gnss_clean.log", WIN)
    try:
        tj, ej, _, _ = O.gnss_clock(f"{a.dir}/gnss_jam.log", WIN)
    except SystemExit:
        tj, ej = np.array([]), np.array([])
    X = llh2ecef(np.array([ref[0]]), np.array([ref[1]]), ref[2])[0]
    up = X / np.linalg.norm(X)

    # GNSS availability and C/N0 per jamming step (file time)
    edges = [0.0, a.t0] + [a.t0 + (k + 1) * (a.t1 - a.t0) / len(steps) for k in range(len(steps))] + [a.t1 + 1e9]
    def fixes(log):
        n = []
        tp = []
        for l in open(log, errors="replace"):
            if l.startswith("$POS"):
                tp.append(float(l.split(",")[1]))
        tp = np.array(tp)
        return [np.sum((tp >= x) & (tp < y)) / max(min(y, tp.max() if len(tp) else y) - x, 1) for x, y in zip(edges[:-1], edges[1:])]
    fc, fj = fixes(f"{a.dir}/gnss_clean.log"), fixes(f"{a.dir}/gnss_jam.log")
    cc, cj = cn0_per_step(f"{a.dir}/gnss_clean.log", edges), cn0_per_step(f"{a.dir}/gnss_jam.log", edges)
    labels = ["avant"] + [f"J/N {s:+.0f} dB" for s in steps] + ["après"]
    print("GNSS per jamming step (file time):      fixes/s clean | jammed     C/N0 clean | jammed (dB-Hz)")
    for k, lab in enumerate(labels):
        print(f"  {lab:12s} {edges[k]:5.0f}-{min(edges[k + 1], 9999):5.0f} s:   {fc[k]:4.2f} | {fj[k]:4.2f}"
              f"          {cc[k]:5.1f} | {cj[k]:5.1f}")

    # Iridium bursts -> b per burst
    z = np.load(f"{a.dir}/ch1/b_P.npz")
    t, foa = z["t"], z["foa"]
    dcen = F_RA - float(z["f_center_rf"])
    sats = tle_orbits.load_tle(a.tle)
    names = list(sats)
    PV = [tle_orbits.pv_ecef(sats[n], t) for n in names]
    P = np.stack([q[0] for q in PV], 1); V = np.stack([q[1] for q in PV], 1)
    r = P - X; rho = np.linalg.norm(r, axis=-1)
    fd = -F_RA / C * np.sum(r * V, axis=-1) / rho
    vis = (r @ up) / rho > 0
    bk = np.where(vis, foa[:, None] - fd - dcen, np.nan)              # b if burst k came from satellite s
    pre = t < J0
    eps_pre = np.interp(t[pre], tc, ec)
    b_pred = -np.median(eps_pre) * O.F_LO                             # GNSS-predicted b before the jam
    res = np.abs(bk - b_pred)
    s_best = np.nanargmin(np.where(np.isfinite(res), res, np.inf), axis=1)
    b = bk[np.arange(len(t)), s_best]
    ok = np.abs(b - b_pred) < 150.0                                   # TCXO drift << Doppler differences
    print(f"\nIridium: {len(t)} bursts, {ok.sum()} associated to a satellite (|b - b_before| < 150 Hz)")
    # tight association: gate GATE Hz (TCXO drift over the jam ~3 Hz, burst noise ~30 Hz IQR) and no second
    # satellite inside 2 x GATE (ambiguous bursts dropped); only quantities known before the jam are used
    nin = np.sum(res < 2 * a.gate, axis=1)
    ok2 = (np.abs(b - b_pred) < a.gate) & (nin == 1)
    print(f"  tight: {ok2.sum()} bursts (|b - b_before| < {a.gate:.0f} Hz, no other satellite within {2 * a.gate:.0f} Hz)")

    et_b = np.interp(t, tc, ec, left=np.nan, right=np.nan)            # truth per burst (calibration only)
    pre_b = (t < J0 - 5.0) & np.isfinite(et_b)
    # per-satellite offset c_s = b + eps_GNSS * F_LO, learnt before the jam (robust median, >= MIN_CAL bursts);
    # satellites not seen before the jam take the median over all calibrated bursts
    c_all = np.median((b + et_b * O.F_LO)[ok2 & pre_b]) if np.any(ok2 & pre_b) else 0.0
    c_s = {}
    for s in np.unique(s_best[ok2 & pre_b]):
        m = ok2 & pre_b & (s_best == s)
        if m.sum() >= a.min_cal:
            c_s[s] = np.median((b + et_b * O.F_LO)[m])
    print(f"  per-satellite calibration before the jam (>= {a.min_cal} bursts), Hz (ppb):")
    for s, v in sorted(c_s.items(), key=lambda kv: names[kv[0]]):
        print(f"    {names[s]:13s} n = {np.sum(ok2 & pre_b & (s_best == s)):4d}  c = {v:+6.1f} ({v / O.F_LO * 1e9:+5.2f})")
    print(f"    others: {c_all:+6.1f} ({c_all / O.F_LO * 1e9:+5.2f})")
    bcal = b - np.array([c_s.get(s, c_all) for s in s_best])
    jam_b = ok2 & (t > J0) & (t < J1)
    print(f"  bursts used during the jam: {jam_b.sum()}, from calibrated satellites "
          f"{np.sum(jam_b & np.isin(s_best, list(c_s)))}")

    grid = np.arange(t[0] + WIN / 2, t[-1] - WIN / 2, WIN / 2)
    et = np.interp(grid, tc, ec, left=np.nan, right=np.nan)
    calm = (grid < J0 - WIN / 2) & np.isfinite(et)
    jam = (grid > J0 + WIN / 2) & (grid < J1 - WIN / 2)
    last = np.interp(J0, tc, ec)                                      # last GNSS value before the jam
    e_free = et[jam] - last
    dt = WIN / 2

    def per_window(bb, m, global_cal):
        e = np.array([-np.median(bb[m & (np.abs(t - g) < WIN / 2)]) / O.F_LO
                      if np.sum(m & (np.abs(t - g) < WIN / 2)) >= a.min_win else np.nan for g in grid])
        c = np.nanmedian(e[calm] - et[calm]) if global_cal else 0.0     # learnt while GNSS is there
        return e - c, c
    variants = [("A  Doppler gate 150 Hz, one global offset", *per_window(b, ok, True)),
                (f"B  tight gate {a.gate:.0f} Hz, one global offset", *per_window(b, ok2, True)),
                ("C  tight gate + per-satellite offset", *per_window(bcal, ok2, False))]
    print(f"\nduring the jam ({jam.sum()} windows of {WIN:.0f} s, >= {a.min_win} bursts each), TCXO error against the truth:")
    rms = lambda x: np.sqrt(np.nanmean(x ** 2)) * 1e9
    print(f"  {'free running (last GNSS value)':42s} rms {rms(e_free):5.2f} ppb, max {np.nanmax(np.abs(e_free)) * 1e9:5.2f} ppb, "
          f"time after {a.t1 - a.t0:.0f} s {np.nansum(e_free) * dt * 1e9:+5.0f} ns")
    for lab, e, c in variants:
        ej_ = e[jam] - et[jam]
        nwin = np.sum(np.isfinite(ej_))
        print(f"  {lab:42s} rms {rms(ej_):5.2f} ppb, max {np.nanmax(np.abs(ej_)) * 1e9:5.2f} ppb, "
              f"time {np.nansum(ej_) * dt * 1e9:+5.0f} ns ({nwin} windows)")
    eic = variants[-1][1]
    e_iri = eic[jam] - et[jam]

    if a.save:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        m = lambda x: (np.asarray(x) - tf0) / 60
        for k in range(len(steps)):
            ax[0].axvspan(m(tf0 + edges[k + 1]), m(tf0 + edges[k + 2]), color="red", alpha=0.04 + 0.025 * k)
        ax[0].step(m(tf0 + np.array(edges[1:-1])), list(cj[1:-1]) + [cj[-2]], where="post", label="C/N0 brouillé")
        ax[0].step(m(tf0 + np.array(edges[1:-1])), list(cc[1:-1]) + [cc[-2]], where="post", label="C/N0 propre")
        ax[0].set_ylabel("C/N0 GNSS (dB-Hz)"); ax[0].legend(fontsize=8); ax[0].grid(alpha=0.3)
        ax[1].plot(m(tc), ec * 1e9, "k-", lw=2, label="vérité (GNSS sans brouillage)")
        if len(tj): ax[1].plot(m(tj), ej * 1e9, "o", ms=4, color="tab:red", label="GNSS brouillé")
        ax[1].plot(m(grid), eic * 1e9, "s-", ms=3, color="tab:blue", label="Iridium seul (calibré par satellite avant)")
        ax[1].axhline(last * 1e9, color="gray", ls="--", label="oscillateur libre (dernière valeur GNSS)")
        ax[1].set_ylabel("erreur du TCXO (ppb)"); ax[1].legend(fontsize=8); ax[1].grid(alpha=0.3)
        ax[2].plot(m(grid[jam]), e_free * 1e9, "--", color="gray", label="oscillateur libre")
        ax[2].plot(m(grid[jam]), e_iri * 1e9, "s-", ms=3, color="tab:blue", label="discipliné par Iridium (calibré par satellite)")
        ax[2].set_ylabel("erreur pendant le brouillage (ppb)"); ax[2].set_xlabel("temps (min)")
        ax[2].legend(fontsize=8); ax[2].grid(alpha=0.3)
        for x in (ax[0], ax[1], ax[2]):
            x.axvline(m(J0), color="red", lw=0.8); x.axvline(m(J1), color="red", lw=0.8)
        fig.suptitle("Brouillage GPS numérique sur CH2 : Iridium (CH1) garde-t-il le TCXO à l'heure ?")
        fig.tight_layout(); fig.savefig(a.save + ".png", dpi=110)
        print(f"written {a.save}.png")


if __name__ == "__main__":
    main()
