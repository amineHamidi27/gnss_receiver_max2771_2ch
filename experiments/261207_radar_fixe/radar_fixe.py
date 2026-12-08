#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Passive GNSS radar on a FIXED target (GPS L1 C/A, two coherent MAX2771 channels).

CH1 (antenna to the sky) is the reference, CH2 (antenna towards the target) the surveillance channel.
For each satellite, the echo of a fixed target at distance d and azimuth az_t is expected at the extra path
    dR = d (1 - cos(el) cos(az_sat - az_t))          (receiver and target at about the same height)
and at ~0 Hz from the direct path. The script looks there instead of taking the maximum of the whole map
(the radar_caf.py detector of 2026-10-16 compared the map maximum with its median at 13 dB: noise alone gives
~12 dB over ~60k cells, and its "target" was a narrowband line at -68 Hz over all ranges).

Processing, per satellite, in 1 s blocks:
  - carrier wipe at IF + Doppler, 1 ms circular correlation of both channels with the local C/A replica;
  - code delay tracked on CH1 (peak per block), per-ms prompt p1 of CH1: z = c * conj(p1)/|p1| removes the
    navigation bits and the carrier phase on both channels (same TCXO): direct path and fixed echoes become
    constant over the block;
  - coherent sum over the block at a few small Doppler offsets (the echo moves by < 1 Hz as the satellite moves);
  - direct-path removal: CH2 = a T + b T' + c T'' + echo, with T the CH1 delay profile averaged over the whole
    capture (main lobe AND C/A sidelobes at about -24 dB, the latter being stronger than the expected echo)
    and T', T'' its delay derivatives (delay and filter-shape differences between channels), fitted on the
    main lobe;
  - incoherent sum of |residual|^2 over the blocks; z-score of each cell against the median of the map
    outside the main lobe (sum of N exponentials: std = mean / sqrt(N)).
No ECA over all ranges: it removes everything that does not move, the fixed target included.

Usage:
  radar_fixe.py ch1.bin ch2.bin --dist 900 --az-tgt 120 --satlog ~/EliseSDR/elisesdr_*.log [--prn 10,13]
                [--dur 60] [--png out]
  (satellite azimuth / elevation from the app log $SAT lines nearest the capture time, or --azel G10:266:8)
"""
import argparse
import datetime
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../software/signal_processing/python"))
from radar_caf import ca_code       # noqa: E402

C = 299792458.0
F_L1 = 1575.42e6
CHIP = 1.023e6


def read_tag(path):
    tag = {}
    for line in open(path + ".tag"):
        if "=" in line:
            k, v = line.split("=", 1)
            tag[k.strip()] = v.strip()
    fs = float(tag["F_S"]) * 1e6
    flo = float(tag["F_LO"]) * 1e6
    t = datetime.datetime.strptime(tag["TIME"][:19], "%Y/%m/%d %H:%M:%S") if "TIME" in tag else None
    return fs, F_L1 - flo, t


class Reader:
    """INT8X2 samples (I, Q) as written by pocket_dump; complex I - jQ (Pocket SDR convention)."""
    def __init__(self, path):
        self.m = np.memmap(path, dtype=np.int8, mode="r")
        self.n = len(self.m) // 2

    def get(self, k0, n):
        if k0 + n > self.n:
            return None
        r = np.asarray(self.m[2 * k0: 2 * (k0 + n)], dtype=np.float32)
        return (r[0::2] - 1j * r[1::2]).astype(np.complex64)


def replica_fft(prn, fs):
    n_ms = int(round(fs * 1e-3))
    code = ca_code(prn)
    rep = code[(np.arange(n_ms) * CHIP / fs).astype(int) % 1023]
    return np.conj(np.fft.fft(rep)), n_ms


def acquire(rd, fs, fif, prn, k0=0, dops=None, nms=10):
    """(Doppler Hz, code position in samples, peak / mean ratio) on nms ms non-coherent from sample k0."""
    R, n_ms = replica_fft(prn, fs)
    x = rd.get(k0, nms * n_ms)
    t = np.arange(n_ms * nms) / fs
    best = (0.0, 0, 0.0)
    for grid in (np.arange(-5000, 5001, 250) if dops is None else dops, None):
        if grid is None:
            grid = np.arange(best[0] - 250, best[0] + 251, 25)
        for fd in grid:
            X = (x * np.exp(-2j * np.pi * (fif + fd) * t)).reshape(nms, n_ms)
            p = np.sum(np.abs(np.fft.ifft(np.fft.fft(X, axis=1) * R, axis=1)) ** 2, axis=0)
            k = int(np.argmax(p))
            r = p[k] / np.mean(p)
            if r > best[2]:
                best = (float(fd), k, r)
    return best


def wrap(d, n):
    return (d + n / 2) % n - n / 2


def process_prn(r1, r2, fs, fif, prn, dur, d_lo_m=-1500.0, d_hi_m=5000.0, fgrid=np.arange(-2.0, 2.01, 0.5),
                acq=None, log=print):
    """Delay x small-Doppler maps of CH2 after direct-path removal, for one satellite."""
    R, n_ms = replica_fft(prn, fs)
    fd, pos0, ratio = acq or acquire(r1, fs, fif, prn)
    # code drift: second acquisition 1 s later at the same Doppler
    _, pos1, _ = acquire(r1, fs, fif, prn, k0=int(fs), dops=[fd])
    rate = wrap(pos1 - pos0, n_ms) / 1000.0                       # samples per ms
    offs = np.arange(int(np.floor(d_lo_m / C * fs)), int(np.ceil(d_hi_m / C * fs)) + 1)
    main = np.abs(offs) <= 1.5 * fs / CHIP
    nf = len(fgrid)
    E = np.exp(-2j * np.pi * np.outer(fgrid, np.arange(1000) * 1e-3)).astype(np.complex64)
    Z1s, Z2s, info = [], [], []
    pos = float(pos0)
    nblk = int(dur)
    for b in range(nblk):
        x1 = r1.get(b * int(fs), 1000 * n_ms); x2 = r2.get(b * int(fs), 1000 * n_ms)
        if x1 is None or x2 is None:
            break
        t = (np.arange(1000 * n_ms) / fs + b).astype(np.float64)
        carr = np.exp(-2j * np.pi * (fif + fd) * t).astype(np.complex64)
        C1 = np.fft.ifft(np.fft.fft((x1 * carr).reshape(1000, n_ms), axis=1) * R, axis=1)
        C2 = np.fft.ifft(np.fft.fft((x2 * carr).reshape(1000, n_ms), axis=1) * R, axis=1)
        pk = np.rint(pos + rate * np.arange(1000)).astype(int)
        idx = (pk[:, None] + offs[None, :]) % n_ms
        c1 = np.take_along_axis(C1, idx, axis=1); c2 = np.take_along_axis(C2, idx, axis=1)
        i0 = int(np.argmin(np.abs(offs)))
        p1 = c1[:, i0]
        a = np.abs(p1)
        good = a > 0.3 * np.median(a)                             # CH1 LO phase hits: drop those ms
        w = np.where(good, np.conj(p1) / np.maximum(a, 1e-12), 0).astype(np.complex64)
        # code tracking: parabola on the CH1 power around the prompt
        pw = np.sum(np.abs(c1[good]) ** 2, axis=0)
        y0, y1, y2 = pw[i0 - 1], pw[i0], pw[i0 + 1]
        den = y0 - 2 * y1 + y2
        dlt = float(np.clip(0.5 * (y0 - y2) / den, -1, 1)) if den < 0 else 0.0
        # carrier: residual Doppler from the squared prompts (bits removed)
        q = p1[good] ** 2
        dph = np.angle(np.sum(q[1:] * np.conj(q[:-1]))) / 2 if len(q) > 2 else 0.0
        fres = dph / (2 * np.pi * 1e-3)
        z1 = c1 * w[:, None]; z2 = c2 * w[:, None]
        Z1s.append(z1.sum(axis=0)); Z2s.append(E @ z2)
        info.append((b, fd, pos, rate, good.mean(), dlt, fres))
        pos = pos + rate * 1000 + dlt
        rate = rate + 0.3 * dlt / 1000.0
        fd = fd + float(np.clip(fres, -20, 20))
    nb = len(Z1s)
    if nb < 3:
        raise RuntimeError(f"PRN {prn}: only {nb} blocks")
    T = np.sum(Z1s, axis=0)
    Td = np.gradient(T); Tdd = np.gradient(Td)
    B = np.stack([T, Td, Tdd], axis=1)                           # shape / delay difference between channels
    A = B[main]
    P = np.zeros((nf, len(offs))); Praw = np.zeros((nf, len(offs)))
    for Z2 in Z2s:
        for j in range(nf):
            coef, *_ = np.linalg.lstsq(A, Z2[j, main], rcond=None)
            res = Z2[j] - B @ coef
            P[j] += np.abs(res) ** 2
            Praw[j] += np.abs(Z2[j]) ** 2
    return dict(prn=prn, offs=offs, dm=offs / fs * C, main=main, fgrid=fgrid, P=P, Praw=Praw, T=T, nb=nb,
                ratio=ratio, info=np.array(info))


def zmap(P, main, nb):
    mu = np.median(P[:, ~main])
    return (P - mu) / (mu / np.sqrt(nb))


def predicted_dr(dist, az_t, az_s, el_s):
    return dist * (1 - np.cos(np.radians(el_s)) * np.cos(np.radians(az_s - az_t)))


def satlog_azel(path, t_utc, max_dt=900.0, max_extra=2700.0, fit_s=600.0):
    """GPS PRN -> (az, el) at [t_utc] from the app log $SAT lines (tag TIME is GPST, UTC + 18 s: ignored),
    tracked satellites only: nearest line within [max_dt] s, else the last [fit_s] s of the track extrapolated
    linearly (up to [max_extra] s after its end; ~0.5 deg/min of motion, a few degrees of error at 30 min)."""
    tr = {}
    for line in open(path, errors="replace"):
        if not line.startswith("$SAT,"):
            continue
        f = line.strip().split(",")
        if len(f) < 15 or not f[8].startswith("G"):
            continue
        try:
            ep = datetime.datetime(int(f[2]), int(f[3]), int(f[4]), int(f[5]), int(f[6]), int(float(f[7])))
            az, el = float(f[12]), float(f[13])
        except ValueError:
            continue
        if f[10] != "1" or el <= 0 or (az == 0 and el == 0):     # not tracked: az / el are 0
            continue
        tr.setdefault(int(f[8][1:]), []).append(((ep - t_utc).total_seconds(), az, el))
    out = {}
    for prn, v in tr.items():
        a = np.array(v)
        k = int(np.argmin(np.abs(a[:, 0])))
        if abs(a[k, 0]) <= max_dt:
            out[prn] = (float(a[k, 1]), float(a[k, 2]))
            continue
        if a[:, 0].max() < 0 and -a[:, 0].max() <= max_extra:
            w = a[:, 0] >= a[:, 0].max() - fit_s
            if w.sum() >= 5 and np.ptp(a[w, 0]) >= 120:
                azu = np.degrees(np.unwrap(np.radians(a[w, 1])))
                pa = np.polyfit(a[w, 0], azu, 1); pe = np.polyfit(a[w, 0], a[w, 2], 1)
                el0 = min(float(np.polyval(pe, 0.0)), 89.9)              # near zenith dR ~ d whatever az
                if el0 > 0:
                    out[prn] = (float(np.polyval(pa, 0.0)) % 360, el0)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ch1"); ap.add_argument("ch2")
    ap.add_argument("--dist", type=float, required=True, help="distance to the target (m)")
    ap.add_argument("--az-tgt", type=float, required=True, help="azimuth of the target from the receiver (deg)")
    ap.add_argument("--satlog", help="app log with $SAT lines (satellite azimuth / elevation)")
    ap.add_argument("--nav", help="RINEX nav (convbin of the app .rtcm3): azimuth / elevation from the broadcast "
                    "ephemerides at mid-capture, receiver = median $POS of --satlog (preferred over the $SAT lines)")
    ap.add_argument("--azel", help="manual PRN:az:el list, e.g. G10:266:8,G13:291:80")
    ap.add_argument("--prn", help="GPS PRN list (default: all acquired on CH1)")
    ap.add_argument("--dur", type=float, default=60.0)
    ap.add_argument("--zth", type=float, default=5.0)
    ap.add_argument("--png")
    ap.add_argument("--save", help="npz of the z profiles (input of carte_radar.py)")
    a = ap.parse_args()
    fs, fif, t_cap = read_tag(a.ch1)
    r1, r2 = Reader(a.ch1), Reader(a.ch2)
    print(f"fs {fs / 1e6:g} MS/s, IF {fif / 1e3:+.0f} kHz, {min(r1.n, r2.n) / fs:.0f} s of samples, capture {t_cap}")
    azel = {}
    if a.satlog and t_cap is not None:
        if a.nav:
            from sat_azel import azel as eph_azel
            azel.update(eph_azel(a.nav, os.path.expanduser(a.satlog),
                                 t_cap + datetime.timedelta(seconds=5 + a.dur / 2)))
            print(f"az/el from the ephemerides ({len(azel)} GPS satellites above the horizon)")
        else:
            azel.update(satlog_azel(os.path.expanduser(a.satlog), t_cap))
    if a.azel:
        for it in a.azel.split(","):
            p, az, el = it.split(":"); azel[int(p.lstrip("G"))] = (float(az), float(el))
    prns = [int(p) for p in a.prn.split(",")] if a.prn else range(1, 33)
    acqs = {}
    for p in prns:
        r = acquire(r1, fs, fif, p)
        if a.prn or r[2] > 8.0:
            acqs[p] = r
        elif p in azel and predicted_dr(a.dist, a.az_tgt, *azel[p]) > 2 * C / CHIP:
            print(f"  PRN {p:2d}: would be testable (echo at {predicted_dr(a.dist, a.az_tgt, *azel[p]):.0f} m, az "
                  f"{azel[p][0]:.0f} el {azel[p][1]:.0f}) but NOT ACQUIRED on the reference (peak/mean {r[2]:.1f})")
            continue
            print(f"  PRN {p:2d}: Doppler {r[0]:+6.0f} Hz, peak/mean {r[2]:5.1f}"
                  + (f", az {azel[p][0]:.0f} el {azel[p][1]:.0f} -> echo expected at "
                     f"{predicted_dr(a.dist, a.az_tgt, *azel[p]):.0f} m" if p in azel else ", no az/el"))
    lobe = 1.5 * C / CHIP
    chip = C / CHIP
    out = []
    for p, acq in acqs.items():
        res = process_prn(r1, r2, fs, fif, p, a.dur, acq=acq)
        z = zmap(res["P"], res["main"], res["nb"]); zr = zmap(res["Praw"], res["main"], res["nb"])
        # C/A autocorrelation sidelobes of this PRN (+63 / -65 / 1023, -24 dB) at whole-chip lags: the direct path
        # leaves a residue there (seen on G28 at 2 chips = 586 m on two captures with different geometry)
        cc = 2.0 * ca_code(p).astype(float) - 1.0 if ca_code(p).min() >= 0 else ca_code(p).astype(float)
        sll = [k * chip for k in range(2, 21) if abs(np.dot(cc, np.roll(cc, k))) > 1.5]
        near_sl = np.zeros(len(res["dm"]), bool)
        for x in sll:
            near_sl |= np.abs(res["dm"] - x) < 2 * chip               # residue as wide as the main lobe (+-1.5 chip seen)
        res["sll"] = sll
        ok = ~res["main"] & (res["dm"] > 0) & ~near_sl
        jf, jd = np.unravel_index(np.argmax(np.where(ok[None, :], z, -np.inf)), z.shape)
        res.update(z=z, zmax=z[jf, jd], dmax=res["dm"][jd])
        line = (f"PRN {p:2d}: {res['nb']} blocks, max z {z[jf, jd]:5.1f} at {res['dm'][jd]:6.0f} m {res['fgrid'][jf]:+.1f} Hz"
                f" (before direct-path removal {np.max(np.where(ok[None, :], zr, -np.inf)):5.1f})")

        def win_z(dr):
            w = ok & (np.abs(res["dm"] - dr) <= chip)
            if not w.any():
                return np.nan, np.nan
            zz = np.max(z[:, w], axis=0)
            return float(np.max(zz)), float(res["dm"][w][np.argmax(zz)])
        if p in azel:
            dr = predicted_dr(a.dist, a.az_tgt, *azel[p])
            dc = predicted_dr(a.dist, a.az_tgt + 180.0, *azel[p])          # control: target behind the receiver
            res["dr"] = dr
            sl_hit = any(abs(dr - x) < 2.5 * chip for x in sll)
            res["testable"] = dr > lobe + 0.5 * chip and not sl_hit   # the window is cut at the lobe edge
            zp, dp = win_z(dr)
            zc, _ = win_z(dc) if abs(dc - dr) > 2 * chip and dc > lobe + chip else (np.nan, np.nan)
            res.update(zp=zp, dp=dp, zc=zc)
            line += (f" | expected {dr:5.0f} m: z {zp:5.1f} (peak {dp:5.0f} m), control {dc:5.0f} m: z {zc:5.1f}"
                     + ("" if res["testable"] else "  NOT TESTABLE (" + ("on a C/A sidelobe of this PRN"
                        if sl_hit and dr > lobe + 0.5 * chip else "inside the direct-path lobe") + ")"))
            if res["testable"]:
                line += "  TESTABLE"
        if sll:
            line += f"  [C/A sidelobes masked at {', '.join(f'{x:.0f}' for x in sll if x < res['dm'][-1])} m]"
        print(line)
        out.append(res)
    # verdict: the target is seen only if several satellites have their peak at THEIR OWN predicted extra path,
    # those paths differing (a fixed multipath or a sidelobe residue stays at the same delay on every satellite)
    hits = [r for r in out if r.get("testable") and r["zp"] > a.zth]
    tst = [r for r in out if r.get("testable")]
    drs = sorted(r["dr"] for r in hits)
    spread = drs[-1] - drs[0] if len(drs) > 1 else 0.0
    ctrl = [r for r in tst if np.isfinite(r["zc"]) and r["zc"] > a.zth]
    print(f"\nVERDICT: {len(tst)} testable satellites, {len(hits)} with z > {a.zth:g} at their predicted path"
          f" (spread of the predicted paths {spread:.0f} m), {len(ctrl)} with z > {a.zth:g} in the control window")
    if len(hits) >= 2 and spread > 2 * chip and len(ctrl) == 0:
        print("  TARGET SEEN: echoes at the predicted path on several satellites with different paths")
    elif hits:
        print("  NOT CONFIRMED: a peak on one satellite or at nearly the same path (fixed multipath / residue?)")
    else:
        print("  NO ECHO above the threshold at the predicted paths")
    if a.save and out:
        sv = [r for r in out if "dr" in r]
        np.savez(a.save, prn=[r["prn"] for r in sv], az=[azel[r["prn"]][0] for r in sv],
                 el=[azel[r["prn"]][1] for r in sv], dr=[r["dr"] for r in sv],
                 testable=[r["testable"] for r in sv], dm=out[0]["dm"],
                 z=np.array([np.where(np.any([np.abs(r["dm"] - x) < 2 * chip for x in r["sll"]] or [np.zeros(len(r["dm"]), bool)], axis=0),
                                      0.0, np.max(r["z"], axis=0)) for r in sv]) if sv else np.zeros((0, len(out[0]["dm"]))),
                 lobe=lobe + chip, zth=a.zth, dist=a.dist, az_tgt=a.az_tgt)
        print(f"written {a.save}")
    if a.png and out:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axs = plt.subplots(len(out), 1, figsize=(11, 2.6 * len(out)), squeeze=False)
        for ax, res in zip(axs[:, 0], out):
            zz = np.max(res["z"], axis=0)
            ax.plot(res["dm"], zz, lw=1)
            ax.axvspan(-lobe, lobe, color="0.85", label="lobe direct (exclu)")
            for i, x in enumerate(res.get("sll", [])):
                ax.axvspan(x - 2 * C / CHIP, x + 2 * C / CHIP, color="orange", alpha=0.25,
                           label="lobe secondaire C/A (exclu)" if i == 0 else None)
            ax.axhline(a.zth, color="r", ls=":", lw=1, label=f"seuil z = {a.zth:g}")
            if "dr" in res:
                ax.axvspan(res["dr"] - C / CHIP, res["dr"] + C / CHIP, color="g", alpha=0.2, label="écho attendu")
            ax.set_ylabel(f"PRN {res['prn']}\nz"); ax.grid(alpha=0.3)
        axs[0, 0].legend(fontsize=8, loc="upper right"); axs[-1, 0].set_xlabel("trajet en plus (m)")
        fig.suptitle(f"Radar passif GNSS, cible fixe à {a.dist:.0f} m, azimut {a.az_tgt:.0f}°")
        fig.tight_layout(); fig.savefig(a.png + ".png", dpi=110)
        print(f"written {a.png}.png")


if __name__ == "__main__":
    main()
