#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Carrier frequency of each Iridium satellite, measured against GPS time with one shared TCXO.

The SDR board drives both MAX2771 channels from one TCXO: CH2 tracks GNSS (the EliseSDR app solves the
receiver clock bias dtr every second), CH1 receives Iridium (the app logs every decoded IRA frame). So
  - GNSS gives the TCXO frequency error eps(t) = d(dtr)/dt against the satellites' atomic clocks;
  - an Iridium burst received at f = F_RA (1 + delta_sat) + fd - eps F_LO      (LO and ADC from the TCXO)
    gives the satellite's own carrier error:
        delta_sat F_RA = f - F_RA - fd + eps F_LO
    with fd the Doppler of the TLE orbit (time-shifted onto the decoded IRA positions, as verif_ira.py)
    seen from the GNSS fix.
Also printed: the TCXO error seen by Iridium alone, eps_iri = -(f - F_RA - fd) / F_LO, against eps(t):
how well Iridium could hold the TCXO if GNSS were lost.
Only frequencies are printed (the GNSS fix is used, never shown).
Usage: osc_iridium.py [IRA_JSONL] [--log APP_LOG] [--tle FILE] [--win 120] [--save PREFIX]
"""
import argparse
import calendar
import glob
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tle_orbits
from iri_common import C, F_RA, llh2ecef

APP = os.path.expanduser("~/EliseSDR")
F_LO = 1621.25e6          # CH1 LO of elise_IRIDIUM_24MHz.conf (Iridium)
GPS_UTC = 18.0            # GPST - UTC (s), leap seconds since 2017


def gnss_clock(path, win):
    """Unix times, TCXO error eps (s/s) on windows of win s, and the median fix (lat, lon, h)."""
    t, dtr, llh = [], [], []
    for l in open(path, errors="replace"):
        if not l.startswith("$POS"):
            continue
        r = l.strip().split(",")
        y, mo, d, hh, mi = (int(float(x)) for x in r[2:7])
        t.append(calendar.timegm((y, mo, d, hh, mi, 0)) + float(r[7]) - GPS_UTC)
        llh.append([float(x) for x in r[8:11]])
        dtr.append(float(r[-1]))
    t, dtr = np.array(t), np.array(dtr)
    if len(t) < 30:
        raise SystemExit(f"{path}: too few $POS lines ({len(t)})")
    # remove clock jumps (receiver clock steering by whole ms): keep the steps of a continuous clock
    dd = np.diff(dtr)
    bad = np.abs(dd) > 1e-5 * np.maximum(np.diff(t), 1)
    dd[bad] = np.median(dd[~bad])
    dc = np.r_[0.0, np.cumsum(dd)]
    tc, ec = [], []
    for a in np.arange(t[0], t[-1] - win / 2, win / 2):            # half-overlapping windows
        m = (t >= a) & (t < a + win)
        if m.sum() > win / 3:
            tc.append(t[m].mean()); ec.append(np.polyfit(t[m] - t[m].mean(), dc[m], 1)[0])
    return np.array(tc), np.array(ec), np.median(np.array(llh), axis=0), bad.sum()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ira", nargs="?")
    ap.add_argument("--log")
    ap.add_argument("--tle", default=next((f for f in (f"{APP}/iridium/iridium-supgp.tle", f"{APP}/iridium/iridium-NEXT.tle")
                                             if os.path.exists(f)), None), help="operator SupGP preferred over the public GP")
    ap.add_argument("--win", type=float, default=120.0, help="GNSS clock-rate window (s)")
    ap.add_argument("--save", help="figure prefix")
    ap.add_argument("--freq", choices=("demod", "qdg", "fine"), default="fine",
                    help="burst frequency: demodulator (x^4 FFT peak, ~9 Hz bins), QDG (preamble spectrum) or fine "
                         "(x^4 line over the whole burst, interpolated); fine/qdg need app logs from 2026-12-06 19:30 on")
    ap.add_argument("--shift", action="store_true",
                    help="evaluate the TLE orbit time-shifted onto the IRA positions (default: at the frame time)")
    a = ap.parse_args()
    if a.tle is None:
        ap.error(f"no TLE file in {APP}/iridium (run the app's Iridium page once, or give --tle)")
    fn = a.ira or max(glob.glob(f"{APP}/iridium/ira_*.jsonl"), key=os.path.getmtime)
    lg = a.log or max(glob.glob(f"{APP}/elisesdr_*.log"), key=os.path.getmtime)
    tc, ec, ref, njump = gnss_clock(lg, a.win)
    print(f"GNSS ({os.path.basename(lg)}): TCXO {np.median(ec) * 1e9:+.2f} ppb (from {ec.min() * 1e9:+.2f} to "
          f"{ec.max() * 1e9:+.2f}), {len(ec)} windows of {a.win:.0f} s over {(tc[-1] - tc[0]) / 60:.0f} min, "
          f"{njump} clock jumps removed")

    key = {"demod": "freq_hz", "qdg": "freq_qdg_hz", "fine": "freq_fine_hz"}[a.freq]
    rows = []
    for l in open(fn, errors="replace"):
        try:
            rows.append(json.loads(l))
        except ValueError:
            pass
    sv = [r for r in rows if r["sv"] and 700 < r["alt_km"] < 900 and r["sat"] > 0
          and r.get(key) is not None]
    off = np.array([r["clock_off_s"] if r["clock_off_s"] is not None else np.nan for r in sv], float)
    off0 = off[np.isfinite(off)][-1] if np.isfinite(off).any() else 0.0
    tw = np.array([r["wall_ms"] for r in sv]) / 1e3
    t = tw - off0
    inside = (tw >= tc[0]) & (tw <= tc[-1])                         # GNSS clock known at that time
    if not sv:
        raise SystemExit(f"no IRA frame with {key} in {fn} (older log: use --freq demod)")
    # compare the estimators on the same frames: keep those with all three when the log has them
    if any(r.get("freq_fine_hz") is not None for r in sv):
        sv = [r for r in sv if all(r.get(k) is not None for k in ("freq_hz", "freq_qdg_hz", "freq_fine_hz"))]
    print(f"Iridium ({os.path.basename(fn)}, frequency: {a.freq}): {len(sv)} IRA frames with a satellite position, "
          f"{inside.sum()} inside the GNSS span")
    sid = np.array([r["sat"] for r in sv])
    p = np.array([[r["x"], r["y"], r["z"]] for r in sv], float)
    u = p / np.linalg.norm(p, axis=1, keepdims=True)
    f = np.array([r[key] for r in sv])
    eps = np.interp(tw, tc, ec)
    X = llh2ecef(np.array([ref[0]]), np.array([ref[1]]), ref[2])[0]
    sats = tle_orbits.load_tle(a.tle)

    print("\nper satellite (frames inside the GNSS span; delta = carrier error of the satellite against GPS):")
    print(f"  orbit: TLE {'shifted onto the IRA positions' if a.shift else 'at the frame time (as the QDG)'}")
    print("  IRA = TLE                        frames  span s | delta median   IQR   (ppb)  | TCXO by Iridium - by GNSS")
    out = []
    for s in np.unique(sid):
        i = np.where((sid == s) & inside)[0]
        if len(i) < 3:
            continue
        name, dt, _ = tle_orbits.match(sats, t[i], u[i] * (6378e3 + 775e3))
        if name is None:
            continue
        # orbit at the frame time (as the app QDG) or shifted onto the decoded IRA positions (--shift)
        P, V = tle_orbits.pv_ecef(sats[name], t[i] + (dt if a.shift else 0.0))
        r = P - X
        fd = -F_RA / C * np.sum(r * V, axis=1) / np.linalg.norm(r, axis=1)
        b = f[i] - F_RA - fd                                         # offset seen by the receiver
        delta = b + eps[i] * F_LO                                    # satellite carrier error (Hz)
        de = -b / F_LO - eps[i]                                      # TCXO by Iridium - by GNSS
        # along-track orbit error of this satellite: a time error tau_s gives tau_s x Doppler rate. Fit
        # delta = c_s + tau_s * rate (robust); c_s is the carrier error free of it (passes of >= 20 frames)
        fit = None
        if len(i) >= 20:
            P1, V1 = tle_orbits.pv_ecef(sats[name], t[i] + 0.5); P2, V2 = tle_orbits.pv_ecef(sats[name], t[i] - 0.5)
            rate = (-F_RA / C * np.sum((P1 - X) * V1, axis=1) / np.linalg.norm(P1 - X, axis=1)
                    + F_RA / C * np.sum((P2 - X) * V2, axis=1) / np.linalg.norm(P2 - X, axis=1))
            A = np.c_[np.ones_like(rate), rate]; w = np.ones_like(delta)
            for _ in range(5):
                x, *_ = np.linalg.lstsq(A * w[:, None], delta * w, rcond=None)
                res = delta - A @ x; sg = 1.4826 * np.median(np.abs(res)); w = 1 / np.maximum(1, np.abs(res) / (2.5 * sg))
            cov = np.linalg.inv((A * w[:, None]).T @ (A * w[:, None])) * sg ** 2
            fit = (x[0], np.sqrt(cov[0, 0]), x[1], np.sqrt(cov[1, 1]), sg)
        out.append((s, name, t[i], delta, de, fit))
        print(f"  {s:3d} = {name:13s} shift {dt:+5.2f} s {len(i):5d} {np.ptp(t[i]):6.0f} | {np.median(delta):+7.1f} Hz "
              f"{np.subtract(*np.percentile(delta, [75, 25])):5.1f} Hz ({np.median(delta) / F_RA * 1e9:+6.2f}) | "
              f"{np.median(de) * 1e9:+6.2f} ppb")
        if fit:
            print(f"      with its orbit error: c = {fit[0]:+5.1f} ± {fit[1]:.1f} Hz ({fit[0] / F_RA * 1e9:+.2f} ± "
                  f"{fit[1] / F_RA * 1e9:.2f} ppb), tau = {fit[2] * 1e3:+.0f} ± {fit[3] * 1e3:.0f} ms "
                  f"(~{fit[2] * 7.45e3:+.0f} m along track), residual {fit[4]:.1f} Hz")
    if not out:
        raise SystemExit("no satellite with 3 frames inside the GNSS span yet")
    allD = np.concatenate([o[3] for o in out]); allE = np.concatenate([o[4] for o in out])
    med = np.array([np.median(o[3]) for o in out])
    print(f"\nall: delta median {np.median(allD):+.1f} Hz ({np.median(allD) / F_RA * 1e9:+.2f} ppb); "
          f"between satellites (medians): spread {np.ptp(med):.1f} Hz, std {np.std(med):.1f} Hz over {len(out)} satellites")
    fits = [o[5] for o in out if o[5]]
    if len(fits) >= 2:
        c = np.array([q[0] for q in fits]); sc = np.array([q[1] for q in fits])
        chi = np.sum(((c - np.average(c, weights=sc ** -2)) / sc) ** 2)
        print(f"with orbit error per satellite ({len(fits)} passes): c weighted mean "
              f"{np.average(c, weights=sc ** -2) / F_RA * 1e9:+.2f} ppb, spread {np.ptp(c):.1f} Hz, "
              f"chi2 {chi:.1f} for {len(fits) - 1} dof (>> dof: the satellites differ)")
    print(f"TCXO by Iridium alone - by GNSS: median {np.median(allE) * 1e9:+.2f} ppb, "
          f"IQR {np.subtract(*np.percentile(allE, [75, 25])) * 1e9:.2f} ppb per frame")

    if a.save:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        t0 = tc[0]
        fig, ax = plt.subplots(2, 1, figsize=(10, 6.5), sharex=True)
        ax[0].plot((tc - t0) / 60, ec * 1e9, "k-", lw=2, label="GNSS (pente du biais d'horloge)")
        for s, name, ti, d, de, _ in out:
            ax[0].plot((ti - t0) / 60, (de + np.interp(ti + off0, tc, ec)) * 1e9, ".", ms=4, label=f"Iridium {name}")
            ax[1].plot((ti - t0) / 60, d, ".", ms=5, label=name)
        ax[0].set_ylabel("erreur du TCXO (ppb)"); ax[0].grid(alpha=0.3); ax[0].legend(fontsize=7, ncol=3)
        ax[1].set_ylabel("écart de porteuse du satellite (Hz)"); ax[1].set_xlabel("temps (min)")
        ax[1].grid(alpha=0.3); ax[1].legend(fontsize=7, ncol=4)
        fig.suptitle("Un TCXO, deux constellations : oscillateurs des satellites Iridium contre le temps GPS")
        fig.tight_layout(); fig.savefig(a.save + ".png", dpi=110)
        print(f"written {a.save}.png")


if __name__ == "__main__":
    main()
