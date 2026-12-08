#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Two-step Doppler geolocation on REAL data: Iridium ring-alert (IRA) bursts of 2026-10-19.

Same geometry as the QDG paper with the roles swapped: the emitters (Iridium satellites, LEO 780 km)
move along known orbits, the unknown is our static receiver. Step 1 was done by iridium-toolkit: one
frequency of arrival (FOA) per burst + the satellite position decoded from the IRA message. Step 2 here:
least squares over (lat, lon) of the receiver + one frequency offset per satellite (TCXO + its oscillator).

  f_meas = F_RA + b - (F_RA / c) * d rho / dt,     rho = |p_sat(t) - p_rx|
  p_sat(t): SGP4 orbit (TLE) of the matching satellite, time-shifted onto the decoded IRA positions.

The truth is the RTK reference of the antenna (data/exp_261205_rtk/reference_llh.npy, private): only the
error is printed, never coordinates. Assumes the 2026-10-19 recording was made at that same place.

Usage: .venv/bin/python ira_doppler_2step.py [ira.jsonl ...]     (venv with sgp4, see README)
"""
import json
import sys
import numpy as np

C = 299792458.0
F_RA = 1626.270833e6        # Iridium ring-alert simplex channel (Hz)
R_IRA = 6378e3              # sphere used by iridium-toolkit for lat/lon/alt (m)
A_WGS, E2 = 6378137.0, 6.69437999014e-3
ROOT = __file__.rsplit("/experiments/", 1)[0]
DEFAULT = [ROOT + "/data/iridium_tcxo/ira_261019_1215_sans_correction.jsonl"]


def llh2ecef(lat, lon, h):
    la, lo = np.radians(lat), np.radians(lon)
    n = A_WGS / np.sqrt(1 - E2 * np.sin(la) ** 2)
    return np.stack([(n + h) * np.cos(la) * np.cos(lo), (n + h) * np.cos(la) * np.sin(lo),
                     (n * (1 - E2) + h) * np.sin(la)], -1)


def load(files):
    rows = []
    for fn in files:
        for line in open(fn):
            x = json.loads(line)
            if x.get("type") == "IRA" and x["sat"] > 0 and 700 < x["alt"] < 900:
                rows.append((x["t_rx"], x["sat"], x["lat"], x["lon"], x["alt"], x["freq"]))
    return np.array(rows)


W_E = 7.2921151467e-5      # Earth rotation (rad/s)


def _rz(th):
    """Rotation matrices about z for angles th (n,) -> (n, 3, 3)."""
    c, s = np.cos(th), np.sin(th)
    z, o = np.zeros_like(th), np.ones_like(th)
    return np.stack([np.stack([c, -s, z], -1), np.stack([s, c, z], -1), np.stack([z, z, o], -1)], -2)


def circ_orbit(prm, tt):
    """Circular orbit in an inertial frame aligned with ECEF at tt = 0, returned in ECEF (pos, vel).
    prm = (pole colatitude, pole longitude, radius, phase at tt = 0, angular rate)."""
    th, ph, r, u0, n = prm
    w = np.array([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)])      # orbit pole
    a = np.cross([0.0, 0.0, 1.0], w); a /= np.linalg.norm(a)                         # ascending node
    b = np.cross(w, a)
    u = u0 + n * tt
    pi = r * (np.cos(u)[:, None] * a + np.sin(u)[:, None] * b)
    vi = r * n * (-np.sin(u)[:, None] * a + np.cos(u)[:, None] * b)
    R = _rz(-W_E * tt)                                                               # inertial -> ECEF
    p = np.einsum('nij,nj->ni', R, pi)
    v = np.einsum('nij,nj->ni', R, vi) - np.cross([0.0, 0.0, W_E], p)
    return p, v


def fit_circ(tt, p):
    """Least-squares circular orbit through ECEF positions p (n, 3) at times tt (s, centred)."""
    from scipy.optimize import least_squares
    pi = np.einsum('nij,nj->ni', _rz(W_E * tt), p)                                   # to inertial
    w = np.cross(pi[0], pi[-1]); w /= np.linalg.norm(w)
    if w[2] < 0:
        w = -w
    a = np.cross([0.0, 0.0, 1.0], w); a /= np.linalg.norm(a)
    b = np.cross(w, a)
    u = np.unwrap(np.arctan2(pi @ b, pi @ a))
    n0, u00 = np.polyfit(tt, u, 1)
    x0 = [np.arccos(w[2]), np.arctan2(w[1], w[0]), np.linalg.norm(pi, axis=1).mean(), u00, n0]
    sol = least_squares(lambda x: (circ_orbit(x, tt)[0] - p).ravel(), x0, x_scale=[1e-3, 1e-3, 1e3, 1e-3, 1e-6])
    return sol.x


TLE_FILE = __file__.rsplit("/", 1)[0] + "/tle/iridium-NEXT_261205.tle"


def sat_tracks(d, deg=4, clip_m=8e3, model="tle"):
    """Per satellite: trajectory -> position / velocity at each burst.
    model "tle" : SGP4 orbit of the matching Iridium NEXT satellite + one time shift fitted on the IRA
                  positions (default; the IRA altitude is biased by ~+20.7 km, the direction is right);
          "circ": circular orbit fitted on the IRA positions; "poly": polynomial per axis (both suffer
                  from the IRA altitude bias: velocity ~2.7 % too high)."""
    t, sat = d[:, 0], d[:, 1].astype(int)
    la, lo = np.radians(d[:, 2]), np.radians(d[:, 3])
    r = R_IRA + d[:, 4] * 1e3                       # geocentric (sphere) as in iridium-toolkit
    p = np.c_[r * np.cos(la) * np.cos(lo), r * np.cos(la) * np.sin(lo), r * np.sin(la)]
    P, V, keep = np.zeros_like(p), np.zeros_like(p), np.zeros(len(t), bool)
    if model == "tle":
        import tle_orbits
        sats = tle_orbits.load_tle(TLE_FILE)
    for s in np.unique(sat):
        i = np.where(sat == s)[0]
        if len(i) < 8:
            continue
        tt = t[i] - t[i].mean()
        ok = np.ones(len(i), bool)
        if model == "tle":
            # compare directions only (unit vectors x TLE radius): the IRA altitude is biased
            u = p[i] / np.linalg.norm(p[i], axis=1)[:, None]
            name, dt, _ = tle_orbits.match(sats, t[i], u * (6378e3 + 775e3))
            P[i], V[i] = tle_orbits.pv_ecef(sats[name], t[i] + dt)
            res = np.linalg.norm(u - P[i] / np.linalg.norm(P[i], axis=1)[:, None], axis=1) * 7153e3
            ok = res < max(clip_m, 3 * np.median(res))
            keep[i] = ok
            print(f"  sat {s:3d} = {name}, shift {dt:+.2f} s: {ok.sum():3d}/{len(i)} bursts, {np.ptp(tt):4.0f} s, "
                  f"direction fit rms {np.sqrt(np.mean(res[ok]**2))/1e3:.2f} km")
            continue
        for _ in range(3):                           # drop badly decoded positions
            if model == "circ":
                prm = fit_circ(tt[ok], p[i[ok]])
                Pi, Vi = circ_orbit(prm, tt)
            else:
                cf = [np.polyfit(tt[ok], p[i[ok], k], deg) for k in range(3)]
                Pi = np.stack([np.polyval(cf[k], tt) for k in range(3)], -1)
                Vi = np.stack([np.polyval(np.polyder(cf[k]), tt) for k in range(3)], -1)
            res = np.linalg.norm(Pi - p[i], axis=1)
            ok = res < max(clip_m, 3 * np.median(res))
        P[i], V[i] = Pi, Vi
        keep[i] = ok
        print(f"  sat {s:3d}: {ok.sum():3d}/{len(i)} bursts, {np.ptp(tt):4.0f} s, position fit rms {np.sqrt(np.mean(res[ok]**2))/1e3:.2f} km")
    return P, V, keep


def solve(P, V, f, sat, h, lat_c, lon_c, levels=((800e3, 4e3), (12e3, 100.0), (300.0, 5.0))):
    """Grid least squares on (lat, lon); one frequency offset per satellite (its oscillator + our TCXO),
    solved per grid point."""
    groups = [sat == s for s in np.unique(sat)]
    def debias(res):
        for g in groups:
            res[..., g] -= res[..., g].mean(axis=-1, keepdims=True)
        return res
    for half, step in levels:
        g = np.arange(-half, half + step / 2, step)
        dn, de = np.meshgrid(g, g)
        lat = lat_c + np.degrees(dn.ravel() / 6371e3)
        lon = lon_c + np.degrees(de.ravel() / (6371e3 * np.cos(np.radians(lat_c))))
        best, cost = None, np.inf
        for s in range(0, len(lat), 4096):
            X = llh2ecef(lat[s:s + 4096], lon[s:s + 4096], h)
            r = P[None] - X[:, None]
            rr = np.einsum('gbk,bk->gb', r, V) / np.linalg.norm(r, axis=-1)
            pred = F_RA - F_RA / C * rr
            res = f[None] - pred
            res = debias(res)
            c = np.sum(res ** 2, axis=1)
            j = np.argmin(c)
            if c[j] < cost:
                cost, best = c[j], (lat[s + j], lon[s + j])
        lat_c, lon_c = best
    X = llh2ecef(lat_c, lon_c, h)
    r = P - X
    res = f - (F_RA - F_RA / C * np.einsum('bk,bk->b', r, V) / np.linalg.norm(r, axis=1))
    b = [res[g].mean() for g in groups]
    return lat_c, lon_c, b, np.std(debias(res))


def main():
    files = sys.argv[1:] or DEFAULT
    d = load(files)
    print(f"{len(d)} IRA bursts with a valid satellite position")
    P, V, keep = sat_tracks(d)
    P, V, f, sat = P[keep], V[keep], d[keep, 5], d[keep, 1].astype(int)
    ref = np.load(ROOT + "/data/exp_261205_rtk/reference_llh.npy")
    # start from the middle of France, 800 km search: no use of the truth
    lat, lon, b, rms = solve(P, V, f, sat, ref[2], 46.5, 2.5)
    k = np.radians(1.0) * 6371e3
    dn, de = (lat - ref[0]) * k, (lon - ref[1]) * k * np.cos(np.radians(ref[0]))
    print(f"two-step Doppler fix with {len(f)} bursts: error {np.hypot(dn, de)/1e3:.2f} km "
          f"(N {dn/1e3:+.2f}, E {de/1e3:+.2f} km), offsets per sat {", ".join(f"{x:+.0f}" for x in b)} Hz, FOA residual rms {rms:.0f} Hz")


if __name__ == "__main__":
    main()
