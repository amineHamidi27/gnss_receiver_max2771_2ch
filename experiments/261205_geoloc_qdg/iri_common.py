# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Shared pieces of the Iridium geolocation chain (step C): constants, geometry, satellite predictions."""
import json
import os
import numpy as np

C = 299792458.0
F_RA = 1626.270833e6          # Iridium ring-alert simplex channel (Hz)
F_LO = 1621.25e6              # CH1 LO of elise_IRIDIUM_24MHz.conf
FS_IN = 24e6
FS = 125e3                    # after decimation around the ring-alert channel
A_WGS, E2 = 6378137.0, 6.69437999014e-3
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def llh2ecef(lat, lon, h):
    la, lo = np.radians(lat), np.radians(lon)
    n = A_WGS / np.sqrt(1 - E2 * np.sin(la) ** 2)
    return np.stack([(n + h) * np.cos(la) * np.cos(lo), (n + h) * np.cos(la) * np.sin(lo),
                     (n * (1 - E2) + h) * np.sin(la)], -1)


def ecef2llh(p):
    x, y, z = p
    lon = np.arctan2(y, x)
    r = np.hypot(x, y)
    lat = np.arctan2(z, r * (1 - E2))
    for _ in range(6):
        n = A_WGS / np.sqrt(1 - E2 * np.sin(lat) ** 2)
        h = r / np.cos(lat) - n
        lat = np.arctan2(z, r * (1 - E2 * n / (n + h)))
    return np.degrees(lat), np.degrees(lon), h


def save_meta(path, **kw):
    json.dump(kw, open(path, "w"), indent=1)


def load_meta(path):
    return json.load(open(path))


def sat_states(tle_path, t, lat_c=46.5, lon_c=2.5, el_min=-5.0):
    """Position / velocity (K, S, 3) of the Iridium satellites seen from around (lat_c, lon_c) at the
    burst times t (K,). Keeps the satellites above el_min at some burst time (coarse visibility only;
    the solvers apply the real elevation mask per grid point)."""
    import tle_orbits
    sats = tle_orbits.load_tle(tle_path)
    X = llh2ecef(lat_c, lon_c, 0.0)
    up = X / np.linalg.norm(X)
    names, P, V = [], [], []
    for name, s in sats.items():
        p, v = tle_orbits.pv_ecef(s, t)
        r = p - X
        el = np.degrees(np.arcsin((r @ up) / np.linalg.norm(r, axis=1)))
        if el.max() > el_min:
            names.append(name); P.append(p); V.append(v)
    return names, np.stack(P, 1), np.stack(V, 1)


def predict(X, P, V, el_mask=8.0):
    """Doppler (Hz, without receiver offset) of each satellite at each burst for grid points X (G, 3):
    returns fd (G, K, S) and visibility (G, K, S). Iridium mask: 8.2 deg."""
    r = P[None] - X[:, None, None, :]                       # (G, K, S, 3)
    rho = np.linalg.norm(r, axis=-1)
    fd = -F_RA / C * np.einsum('gksj,ksj->gks', r, V) / rho
    up = X / np.linalg.norm(X, axis=1, keepdims=True)
    sin_el = np.einsum('gksj,gj->gks', r, up) / rho
    return fd, sin_el > np.sin(np.radians(el_mask))


def grid(lat_c, lon_c, half, step):
    g = np.arange(-half, half + step / 2, step)
    dn, de = np.meshgrid(g, g)
    lat = lat_c + np.degrees(dn.ravel() / 6371e3)
    lon = lon_c + np.degrees(de.ravel() / (6371e3 * np.cos(np.radians(lat_c))))
    return lat, lon


def horiz_err(lat, lon, ref):
    k = np.radians(1.0) * 6371e3
    dn, de = (lat - ref[0]) * k, (lon - ref[1]) * k * np.cos(np.radians(ref[0]))
    return np.hypot(dn, de), dn, de
