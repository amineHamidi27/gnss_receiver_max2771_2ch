#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""GPS satellite azimuth / elevation from broadcast ephemerides (RINEX 3 nav, e.g. convbin of the app's .rtcm3,
RTCM 1019) at a given GPST, seen from the median GNSS fix of the app log ($POS lines, position never printed).
IS-GPS-200 user algorithm; the ephemeris with the nearest toe is used.
Usage: sat_azel.py NAV.rnx APP.log "YYYY/MM/DD hh:mm:ss"   -> prints G##:az:el (input of radar_fixe.py --azel)
"""
import datetime
import sys
import numpy as np

GM = 3.986005e14
WE = 7.2921151467e-5
GPS0 = datetime.datetime(1980, 1, 6)


def read_nav(path):
    """{prn: [record, ...]}, record = [toc fields..., 29 broadcast values] as floats (RINEX 3 GPS)."""
    lines = open(path).read().split("END OF HEADER")[1].splitlines()[1:]
    recs = {}
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith("G") and i + 7 < len(lines):
            vals = [l[23 + 19 * k:42 + 19 * k] for k in range(3)]
            for j in range(1, 8):
                ll = lines[i + j]
                vals += [ll[4 + 19 * k:23 + 19 * k] for k in range(4)]
            recs.setdefault(int(l[1:3]), []).append([float(x.replace("D", "E")) if x.strip() else 0.0 for x in vals])
            i += 8
        else:
            i += 1
    return recs


def rx_ecef(log):
    """ECEF of the median $POS fix of the app log (lat f[8], lon f[9], height f[10])."""
    p = []
    for l in open(log, errors="replace"):
        if l.startswith("$POS"):
            f = l.split(",")
            try:
                la, lo, h = float(f[8]), float(f[9]), float(f[10])
            except (ValueError, IndexError):
                continue
            if (la, lo) != (0.0, 0.0) and abs(la) <= 90:
                p.append((la, lo, h))
    if len(p) < 10:
        raise SystemExit("not enough $POS lines in the log")
    la, lo, h = np.median(np.array(p), axis=0)
    la, lo = np.radians(la), np.radians(lo)
    a, e2 = 6378137.0, 6.69437999014e-3
    n = a / np.sqrt(1 - e2 * np.sin(la) ** 2)
    r0 = np.array([(n + h) * np.cos(la) * np.cos(lo), (n + h) * np.cos(la) * np.sin(lo), (n * (1 - e2) + h) * np.sin(la)])
    enu = np.array([[-np.sin(lo), np.cos(lo), 0.0],
                    [-np.sin(la) * np.cos(lo), -np.sin(la) * np.sin(lo), np.cos(la)],
                    [np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]])
    return r0, enu


def sat_pos(v, tow):
    crs, dn, m0, cuc, ecc, cus, sqa, toe, cic, om0, cis, i0, crc, w, omd, idot = v[4:20]
    tk = tow - toe
    tk -= 604800 * round(tk / 604800)
    a = sqa ** 2
    m = m0 + (np.sqrt(GM / a ** 3) + dn) * tk
    e = m
    for _ in range(10):
        e = m + ecc * np.sin(e)
    ph = np.arctan2(np.sqrt(1 - ecc ** 2) * np.sin(e), np.cos(e) - ecc) + w
    u = ph + cus * np.sin(2 * ph) + cuc * np.cos(2 * ph)
    r = a * (1 - ecc * np.cos(e)) + crs * np.sin(2 * ph) + crc * np.cos(2 * ph)
    inc = i0 + idot * tk + cis * np.sin(2 * ph) + cic * np.cos(2 * ph)
    om = om0 + (omd - WE) * tk - WE * toe
    x, y = r * np.cos(u), r * np.sin(u)
    return np.array([x * np.cos(om) - y * np.cos(inc) * np.sin(om), x * np.sin(om) + y * np.cos(inc) * np.cos(om),
                     y * np.sin(inc)]), tk


def azel(nav, log, t_gpst, max_age_s=4 * 3600):
    """{prn: (az, el)} of the satellites above the horizon at t_gpst (datetime, GPST)."""
    recs = read_nav(nav)
    r0, enu = rx_ecef(log)
    tow = (t_gpst - GPS0).total_seconds() % 604800
    out = {}
    for prn, rs in recs.items():
        best = min(rs, key=lambda v: abs(((tow - v[11] + 302400) % 604800) - 302400))
        s, tk = sat_pos(best, tow)
        if abs(tk) > max_age_s:
            continue
        e, n, u = enu @ ((s - r0) / np.linalg.norm(s - r0))
        el = np.degrees(np.arcsin(u))
        if el > 0:
            out[prn] = (float(np.degrees(np.arctan2(e, n)) % 360), float(el))
    return out


if __name__ == "__main__":
    t = datetime.datetime.strptime(sys.argv[3], "%Y/%m/%d %H:%M:%S")
    print(",".join(f"G{p:02d}:{a:.1f}:{e:.1f}" for p, (a, e) in sorted(azel(sys.argv[1], sys.argv[2], t).items())))
