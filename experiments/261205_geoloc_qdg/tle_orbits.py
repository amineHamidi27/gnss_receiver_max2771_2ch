# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Iridium NEXT orbits from TLE (SGP4), in ECEF, and matching with the IRA-decoded positions.

The IRA message gives an Iridium-internal satellite number, not the NORAD number: each IRA satellite is
matched to the TLE satellite whose trajectory fits its decoded positions best, with one time shift
(an old TLE drifts mainly along the track, i.e. in time). TEME -> ECEF by GMST rotation (no polar motion,
error ~10 m, negligible here).
"""
import numpy as np
from sgp4.api import Satrec, jday

W_E = 7.2921151467e-5


def load_tle(path):
    lines = [l.rstrip() for l in open(path) if l.strip()]
    sats = {}
    for i in range(0, len(lines) - 2, 3):
        if lines[i + 1].startswith("1 ") and lines[i + 2].startswith("2 "):
            sats[lines[i].strip()] = Satrec.twoline2rv(lines[i + 1], lines[i + 2])
    return sats


def _gmst(jd_ut1):
    t = (jd_ut1 - 2451545.0) / 36525.0
    g = 67310.54841 + (876600 * 3600 + 8640184.812866) * t + 0.093104 * t ** 2 - 6.2e-6 * t ** 3
    return np.radians((g % 86400) / 240.0)


def pv_ecef(sat, unix_t):
    """Position / velocity (m, m/s) in ECEF at unix times (array)."""
    unix_t = np.atleast_1d(np.asarray(unix_t, float))
    jd = 2440587.5 + unix_t / 86400.0
    jd_i, fr = np.floor(jd), jd - np.floor(jd)
    e, r, v = sat.sgp4_array(jd_i, fr)
    r, v = np.asarray(r) * 1e3, np.asarray(v) * 1e3
    th = _gmst(jd)
    c, s = np.cos(th), np.sin(th)
    p = np.c_[c * r[:, 0] + s * r[:, 1], -s * r[:, 0] + c * r[:, 1], r[:, 2]]
    vr = np.c_[c * v[:, 0] + s * v[:, 1], -s * v[:, 0] + c * v[:, 1], v[:, 2]]
    vel = vr - np.cross([0.0, 0.0, W_E], p)
    return p, vel


def match(sats, t, p, shifts=np.arange(-300.0, 300.1, 1.0)):
    """Best (name, time shift, rms m) for IRA positions p (n, 3) at unix times t.
    The TLE satellite at time t + shift is compared with the decoded position at t."""
    best = (None, 0.0, np.inf)
    for name, s in sats.items():
        pc, _ = pv_ecef(s, t)
        if np.median(np.linalg.norm(pc - p, axis=1)) > 3000e3:      # other orbital plane: skip
            continue
        for dt in shifts:
            q, _ = pv_ecef(s, t + dt)
            rms = np.sqrt(np.mean(np.sum((q - p) ** 2, axis=1)))
            if rms < best[2]:
                best = (name, dt, rms)
    name, dt, _ = best
    if name is None:
        return best
    for dt2 in np.arange(dt - 1.0, dt + 1.0, 0.02):                  # refine the shift
        q, _ = pv_ecef(sats[name], t + dt2)
        rms = np.sqrt(np.mean(np.sum((q - p) ** 2, axis=1)))
        if rms < best[2]:
            best = (name, dt2, rms)
    return best
