"""Offline ionosphere (TEC) analysis of the dual-frequency SDR receiver (2x MAX2771) recordings.

Per satellite and per continuous arc:
  P4 = P2 - P1 (code), L4 = L1*lam1 - L2*lam2 (phase), both after the L2-antenna offset correction;
  cycle slips detected on L4 (jump test) -> arcs; phase levelled to code over each arc (elevation weighted);
  satellite DCB from the CODE Bias-SINEX (OSB) or, as a fallback, from the broadcast TGD/BGD;
  receiver DCB + local VTEC model (a0 + a1 dlat + a2 dlon + a3 dt, thin shell) by weighted least
  squares (method A, self-consistent) or by fitting to the IGS/CODE GIM at the IPPs (method B);
  comparison with the GIM (IONEX, bilinear in space, rotated-frame linear in time); ROT / ROTI.

usage:
  python3 -I tools/iono_tec.py --all                    # the 4 reference sessions (22/10, 25/10, 26/10 x2)
  python3 -I tools/iono_tec.py --obs R.obs --nav R.nav --ionex GIM.INX.gz [--osb X.BIA.gz] --tag NAME
Outputs in data/iono/: <tag>_tec.csv, <tag>_*.png, summary.csv.  No absolute receiver coordinate is
written anywhere (IPP positions are stored as offsets from the receiver).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import gzip
import math
import os
import re
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, field

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)          # python -I does not put the script directory on sys.path
import l2_ddfrac as GEO           # satpos / geom / LAM / C reused as is   # noqa: E402

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data", "iono")
PROD = os.path.join(OUT, "products")
RNX = os.path.join(OUT, "rinex")

C = GEO.C
RE = 6371.0e3
GPS_UTC = 18.0                                     # GPST - UTC (s), valid 2017-2026
F = {"G": (1575.42e6, 1227.60e6), "E": (1575.42e6, 1207.14e6)}
PAIRS = {"G": [("C1C", "C2S", "L1C", "L2S")],
         "E": [("C1B", "C7I", "L1B", "L7I"), ("C1B", "C7Q", "L1B", "L7Q")]}
# L2 (J4) antenna position minus L1 (J1) antenna position, ENU (m)
OFFSET_ENU = (0.025, 0.097, -0.030)
MAPPINGS = {"slm350": dict(hipp=350e3, H=350e3, alpha=1.0),
            "slm450": dict(hipp=450e3, H=450e3, alpha=1.0),
            "mslm": dict(hipp=450e3, H=506.7e3, alpha=0.9782)}      # CODE-like modified SLM


def k_tecu_per_m(f1: float, f2: float) -> float:
    """TECU per metre of (P2 - P1): STEC = (P2-P1) * f1^2 f2^2 / (40.3e16 (f1^2 - f2^2))"""
    return f1 * f1 * f2 * f2 / (40.3e16 * (f1 * f1 - f2 * f2))


# --------------------------------------------------------------------------------------- readers
def read_obs(fn: str):
    """RINEX 3 obs -> (approx position, date, {t_sod: {sat: {code: value}}}); GPS and Galileo only."""
    ty: dict[str, list[str]] = {}
    pos = None
    cur = ""
    hdr = True
    data: dict[float, dict] = {}
    date = None
    t = None
    with open(fn, encoding="latin-1") as fh:
        for l in fh:
            if hdr:
                if "SYS / # / OBS TYPES" in l:
                    if l[0] != " ":
                        cur = l[0]
                        ty[cur] = l[7:60].split()
                    else:
                        ty[cur] += l[7:60].split()
                elif "APPROX POSITION XYZ" in l:
                    pos = tuple(map(float, l[:42].split()))
                elif "END OF HEADER" in l:
                    hdr = False
                continue
            if l[0] == ">":
                p = l[1:].split()
                if date is None:
                    date = dt.date(int(p[0]), int(p[1]), int(p[2]))
                t = int(p[3]) * 3600 + int(p[4]) * 60 + float(p[5])
                data[t] = {}
                continue
            if t is None or l[0] not in "GE":
                continue
            v = {}
            for i, name in enumerate(ty[l[0]]):
                f = l[3 + 16 * i: 3 + 16 * i + 14]
                if f.strip():
                    v[name] = float(f)
            data[t][l[:3]] = v
    return pos, date, data


def read_nav(fn: str):
    """RINEX 3 nav (GPS + Galileo) -> {sat: [eph dict]} with TGD (GPS) / BGD E5b-E1 (Galileo)."""
    eph: dict[str, list] = {}
    recs: list[list[str]] = []
    hdr = True
    with open(fn, encoding="latin-1") as fh:
        for l in fh:
            if hdr:
                hdr = "END OF HEADER" not in l
                continue
            if l[0] != " ":
                recs.append([l])
            elif recs:
                recs[-1].append(l)

    def num(s: str) -> float:
        s = s.strip().replace("D", "E")
        return float(s) if s else 0.0

    for r in recs:
        if r[0][0] not in "GE" or len(r) < 8:
            continue
        h = r[0]
        v = [num(h[23 + 19 * k: 42 + 19 * k]) for k in range(3)]
        for x in r[1:8]:
            v += [num(x[4 + 19 * k: 23 + 19 * k]) for k in range(4)]
        hh, mm, ss = int(h[15:17]), int(h[18:20]), int(h[21:23])
        eph.setdefault(h[:3], []).append(dict(
            af0=v[0], af1=v[1], af2=v[2], crs=v[4], dn=v[5], m0=v[6], cuc=v[7], e=v[8], cus=v[9], sqa=v[10],
            toe=v[11], cic=v[12], om0=v[13], cis=v[14], i0=v[15], crc=v[16], w=v[17], omd=v[18], idot=v[19],
            toc_sod=hh * 3600 + mm * 60 + ss,
            tgd=v[25] if h[0] == "G" else v[26]))          # G: TGD ; E: BGD(E5b,E1)
    return eph


def pick_eph(eph, sat, sow):
    L = eph.get(sat)
    if not L:
        return None
    return min(L, key=lambda e: abs((sow - e["toe"] + 302400) % 604800 - 302400))


OBS_RE = re.compile(r"^[CL]\d[A-Z]$")


def read_osb(fn: str):
    """CODE/GFZ Bias-SINEX -> {prn: {code: ns}} (satellite OSB lines only)."""
    out: dict[str, dict[str, float]] = {}
    op = gzip.open if fn.endswith(".gz") else open
    with op(fn, "rt", encoding="latin-1") as fh:
        for l in fh:
            if not l.startswith(" OSB"):
                continue
            t = l.split()
            if len(t) < 9 or len(t[2]) != 3 or t[2][0] not in "GE" or not OBS_RE.match(t[3]):
                continue
            i = next((k for k, x in enumerate(t) if x in ("ns", "cyc", "m")), None)
            if i is None or t[i] == "cyc" or OBS_RE.match(t[4]):
                continue
            val = float(t[i + 1])
            if t[i] == "m":
                val = val / C * 1e9
            out.setdefault(t[2], {}).setdefault(t[3], val)
    return out


class Ionex:
    """IONEX TEC maps; vtec(t_abs, lat, lon) with bilinear space and rotated-frame linear time interp."""

    def __init__(self, fn: str):
        op = gzip.open if fn.endswith(".gz") else open
        exp = -1
        times: list[float] = []
        maps: list[np.ndarray] = []
        lat0 = dlat = lon0 = dlon = None
        nlat = nlon = 0
        in_map = False
        cur_rows: list[list[float]] = []
        row_vals: list[float] = []
        self.hgt = 450.0
        self.name = os.path.basename(fn).split("_")[0]
        with op(fn, "rt", encoding="latin-1") as fh:
            for l in fh:
                lab = l[60:].strip()
                if in_map and not re.search(r"[A-Z]", lab):
                    lab = ""                              # data line: the 80 columns are all digits
                if lab == "EXPONENT":
                    exp = int(l[:6])
                elif lab == "HGT1 / HGT2 / DHGT":
                    self.hgt = float(l[2:8])
                elif lab == "LAT1 / LAT2 / DLAT":
                    lat0, lat1, dlat = float(l[2:8]), float(l[8:14]), float(l[14:20])
                    nlat = int(round(abs((lat1 - lat0) / dlat))) + 1
                elif lab == "LON1 / LON2 / DLON":
                    lon0, lon1, dlon = float(l[2:8]), float(l[8:14]), float(l[14:20])
                    nlon = int(round((lon1 - lon0) / dlon)) + 1
                elif lab == "START OF TEC MAP":
                    in_map = True
                    cur_rows = []
                elif lab == "END OF TEC MAP":
                    in_map = False
                    maps.append(np.array(cur_rows, float))
                elif in_map and lab == "EPOCH OF CURRENT MAP":
                    p = l[:36].split()
                    d = dt.datetime(*map(int, p[:6]), tzinfo=dt.timezone.utc)
                    times.append(d.timestamp())
                elif in_map and lab == "LAT/LON1/LON2/DLON/H":
                    row_vals = []
                elif in_map and lab == "":
                    row_vals += [float(l[5 * i: 5 * i + 5]) for i in range(len(l.rstrip("\n")) // 5) if l[5 * i: 5 * i + 5].strip()]
                    if len(row_vals) >= nlon:
                        cur_rows.append([np.nan if x == 9999 else x * 10.0 ** exp for x in row_vals[:nlon]])
                        row_vals = []
        self.t = np.array(times)
        self.m = np.array(maps)                           # (nt, nlat, nlon)
        self.lat0, self.dlat, self.lon0, self.dlon = lat0, abs(dlat), lon0, dlon
        self.nlat, self.nlon = nlat, nlon

    def _spatial(self, k: np.ndarray, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
        y = np.clip((self.lat0 - lat) / self.dlat, 0, self.nlat - 1 - 1e-9)
        x = ((lon - self.lon0) % 360.0) / self.dlon
        i = np.floor(y).astype(int)
        j = np.floor(x).astype(int)
        fy, fx = y - i, x - j
        m = self.m
        j1 = j + 1
        return ((1 - fy) * ((1 - fx) * m[k, i, j] + fx * m[k, i, j1]) +
                fy * ((1 - fx) * m[k, i + 1, j] + fx * m[k, i + 1, j1]))

    def vtec(self, t, lat, lon) -> np.ndarray:
        t, lat, lon = np.broadcast_arrays(np.asarray(t, float), np.asarray(lat, float), np.asarray(lon, float))
        i0 = np.clip(np.searchsorted(self.t, t, side="right") - 1, 0, len(self.t) - 2)
        t0, t1 = self.t[i0], self.t[i0 + 1]
        w = np.clip((t - t0) / (t1 - t0), 0, 1)
        v0 = self._spatial(i0, lat, lon + 15.0 * (t - t0) / 3600.0)
        v1 = self._spatial(i0 + 1, lat, lon + 15.0 * (t - t1) / 3600.0)
        return (1 - w) * v0 + w * v1


# --------------------------------------------------------------------------------------- geometry
def ecef2geod(x, y, z):
    a, f = 6378137.0, 1 / 298.257223563
    e2 = f * (2 - f)
    lon = math.atan2(y, x)
    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1 - e2))
    for _ in range(6):
        n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        lat = math.atan2(z + e2 * n * math.sin(lat), p)
    return lat, lon


def enu_rot(lat: float, lon: float) -> np.ndarray:
    sl, cl, so, co = math.sin(lat), math.cos(lat), math.sin(lon), math.cos(lon)
    return np.array([[-so, co, 0], [-sl * co, -sl * so, cl], [cl * co, cl * so, sl]])


def ipp(lat_c: np.ndarray, lon: np.ndarray, az: np.ndarray, el: np.ndarray, h: float):
    psi = math.pi / 2 - el - np.arcsin(RE / (RE + h) * np.cos(el))
    lat_i = np.arcsin(np.sin(lat_c) * np.cos(psi) + np.cos(lat_c) * np.sin(psi) * np.cos(az))
    lon_i = lon + np.arcsin(np.clip(np.sin(psi) * np.sin(az) / np.cos(lat_i), -1, 1))
    return lat_i, lon_i


def mapping(el: np.ndarray, H: float, alpha: float) -> np.ndarray:
    return 1.0 / np.cos(np.arcsin(RE / (RE + H) * np.sin(alpha * (math.pi / 2 - el))))


# --------------------------------------------------------------------------------------- arcs
def split_arcs(t: np.ndarray, L4: np.ndarray, thr: float = 0.05, max_gap: float = 30.0):
    """Return (list of index arrays = arcs, n_slips, n_outliers).  A slip is a jump of L4 larger than
    thr (+3 mm/s of gap) w.r.t. the local linear prediction that is NOT followed by a return to the
    old trend (a lone epoch that comes back is an outlier and is dropped)."""
    n = len(t)
    arcs: list[list[int]] = []
    cur: list[int] = []
    slips = outl = 0
    k = 0
    while k < n:
        if not cur:
            cur = [k]
            k += 1
            continue
        last = cur[-1]
        dtk = t[k] - t[last]
        if dtk > max_gap:
            arcs.append(cur)
            cur = [k]
            k += 1
            continue
        hist = cur[-6:]
        slope = float(np.median(np.diff(L4[hist]) / np.diff(t[hist]))) if len(hist) >= 3 else 0.0
        pred = L4[last] + slope * dtk
        if abs(L4[k] - pred) > thr + 0.003 * dtk:
            back = False
            for j in range(k + 1, min(n, k + 4)):
                if abs(L4[j] - (L4[last] + slope * (t[j] - t[last]))) <= thr + 0.003 * (t[j] - t[last]):
                    back = True
                    break
            if back:
                outl += 1
                k += 1
                continue
            slips += 1
            arcs.append(cur)
            cur = [k]
            k += 1
            continue
        cur.append(k)
        k += 1
    if cur:
        arcs.append(cur)
    return [np.array(a) for a in arcs], slips, outl


def robust_wmean(x: np.ndarray, w: np.ndarray, clip: float = 3.0, it: int = 4):
    """weighted mean with MAD-based outlier rejection; returns (mean, n_used, sd of used)"""
    ok = np.ones(len(x), bool)
    for _ in range(it):
        m = np.sum(w[ok] * x[ok]) / np.sum(w[ok])
        r = x - m
        s = 1.4826 * np.median(np.abs(r[ok] - np.median(r[ok]))) + 1e-9
        new = np.abs(r) < clip * s
        if new.sum() < 10 or (new == ok).all():
            break
        ok = new
    m = np.sum(w[ok] * x[ok]) / np.sum(w[ok])
    return m, int(ok.sum()), float(np.std(x[ok]))


# --------------------------------------------------------------------------------------- session
@dataclass
class Session:
    tag: str
    obs: str
    nav: str
    ionex: list[str]                       # first = reference GIM, others = cross-check
    osb: str | None = None
    rtcm3: str | None = None
    label: str = ""
    extra: dict = field(default_factory=dict)


def gps_week_dir(d: dt.date) -> int:
    return (d - dt.date(1980, 1, 6)).days // 7


def ensure_rinex(s: Session) -> None:
    if os.path.exists(s.obs) and os.path.exists(s.nav):
        return
    if not s.rtcm3 or not os.path.exists(s.rtcm3):
        raise FileNotFoundError(f"RINEX missing and no RTCM3 to convert: {s.obs}")
    m = re.search(r"(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)", s.rtcm3)
    tr = f"{m[1]}/{m[2]}/{m[3]}", f"{m[4]}:{m[5]}:{m[6]}"
    os.makedirs(os.path.dirname(s.obs), exist_ok=True)
    subprocess.run(["convbin", "-r", "rtcm3", "-tr", *tr, "-v", "3.04", "-o", s.obs, "-n", s.nav, s.rtcm3],
                   check=True, capture_output=True)


def get_product(name: str, url: str, quiet: bool = False) -> str | None:
    """local copy in data/iono/products, else download from the open ESA GSSC mirror"""
    fn = os.path.join(PROD, name)
    if os.path.exists(fn):
        return fn
    try:
        os.makedirs(PROD, exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as r, open(fn, "wb") as o:
            o.write(r.read())
        return fn
    except OSError as e:
        if not quiet:
            print(f"  [warn] product {name} unavailable ({e})")
        return None


def build_rows(s: Session, offset, elmin: float, min_arc_s: float, slip_thr: float, log):
    """Parse, compute geometry, split arcs and level them.  Returns dict of numpy arrays (one row/epoch)
    plus per-arc and per-satellite info."""
    pos, date, obs = read_obs(s.obs)
    eph = read_nav(s.nav)
    if pos is None or abs(math.sqrt(sum(p * p for p in pos)) - 6.37e6) > 5e4:
        raise ValueError("RINEX header has no usable APPROX POSITION (use --xyz)")
    rx = pos
    lat, lon = ecef2geod(*rx)
    lat_c = math.atan2(rx[2], math.hypot(rx[0], rx[1]))
    R = enu_rot(lat, lon)
    b_enu = np.array(offset)
    sow0 = ((date.weekday() + 1) % 7) * 86400.0
    day0 = dt.datetime(date.year, date.month, date.day, tzinfo=dt.timezone.utc).timestamp()
    osb = read_osb(s.osb) if s.osb else {}

    # ---- epoch loop: geometry + observables
    rec: dict[tuple, list] = {}
    for t in sorted(obs):
        for sat, o in obs[t].items():
            sy = sat[0]
            e = None
            for (c1, c2, l1, l2) in PAIRS[sy]:
                if not all(k in o for k in (c1, c2, l1, l2)):
                    continue
                if e is None:
                    e = pick_eph(eph, sat, sow0 + t)
                    if e is None:
                        break
                    rho, _, sp = GEO.geom(e, sow0, rx, t)
                    d = R @ (np.array(sp) - np.array(rx))
                    los = d / np.linalg.norm(d)
                    el = math.asin(los[2])
                    az = math.atan2(los[0], los[1]) % (2 * math.pi)
                if el < math.radians(elmin):
                    break
                f1, f2 = F[sy]
                l1m, l2m = C / f1, C / f2
                ub = float(los @ b_enu)                       # L2 antenna is nearer to the satellite by u.b
                P1, P2 = o[c1], o[c2] + ub
                L1, L2 = o[l1] * l1m, o[l2] * l2m + ub
                rec.setdefault((sat, c2), []).append((t, el, az, P2 - P1, L1 - L2, ub))

    # ---- arcs, levelling
    k_of = {sy: k_tecu_per_m(*F[sy]) for sy in F}
    rows = dict(sat=[], grp=[], arc=[], t=[], el=[], az=[], p4=[], l4lev=[], ub=[], sig_m=[])
    arcinfo = []
    nslip = noutl = 0
    for (sat, c2), L in sorted(rec.items()):
        a = np.array(L)
        order = np.argsort(a[:, 0])
        a = a[order]
        arcs, ns, no = split_arcs(a[:, 0], a[:, 4], slip_thr)
        nslip += ns
        noutl += no
        for ia, idx in enumerate(arcs):
            if len(idx) < 30 or a[idx[-1], 0] - a[idx[0], 0] < min_arc_s:
                arcinfo.append(dict(sat=sat, c2=c2, n=len(idx), kept=False))
                continue
            sub = a[idx]
            w = np.sin(sub[:, 1]) ** 2
            off, nu, sd = robust_wmean(sub[:, 3] - sub[:, 4], w)
            arcinfo.append(dict(sat=sat, c2=c2, n=len(idx), kept=True, span=sub[-1, 0] - sub[0, 0], nused=nu,
                                sd_p4=sd, lev_sigma=sd / math.sqrt(max(nu, 1)) * 1.0,
                                el_min=math.degrees(sub[:, 1].min()), el_max=math.degrees(sub[:, 1].max()),
                                ub_min=sub[:, 5].min(), ub_max=sub[:, 5].max()))
            rows["sat"] += [sat] * len(idx)
            rows["grp"] += [sat[0] + ":" + c2] * len(idx)
            rows["arc"] += [f"{sat}/{c2}/{ia}"] * len(idx)
            rows["t"] += list(sub[:, 0])
            rows["el"] += list(sub[:, 1])
            rows["az"] += list(sub[:, 2])
            rows["p4"] += list(sub[:, 3])
            rows["l4lev"] += list(sub[:, 4] + off)       # phase GF levelled to the code, metres
            rows["ub"] += list(sub[:, 5])
            sig_m = max(arc_sigma(sub[:, 3] - sub[:, 4]), 0.05)
            rows["sig_m"] += [sig_m] * len(idx)
            arcinfo[-1]["lev_sigma"] = sig_m
    R_ = {k: np.array(v) for k, v in rows.items()}
    R_["t_utc"] = day0 + R_["t"] - GPS_UTC
    R_["sy"] = np.array([x[0] for x in R_["sat"]])
    R_["lat_rx"], R_["lon_rx"], R_["lat_c"] = lat, lon, lat_c

    # ---- satellite DCB (m) : OSB, else broadcast TGD / BGD
    dcb: dict[tuple, tuple] = {}
    for (sat, c2) in {(x, g.split(":")[1]) for x, g in zip(R_["sat"], R_["grp"])}:
        sy = sat[0]
        f1, f2 = F[sy]
        gam = (f1 / f2) ** 2
        c1 = PAIRS[sy][0][0]
        o = osb.get(sat, {})
        tow = sow0 + float(np.mean(R_["t"][R_["sat"] == sat]))
        e = pick_eph(eph, sat, tow)
        tgd = (gam - 1) * e["tgd"] * C if e else None
        ow = (o["C2W"] - o["C1W"]) * 1e-9 * C if (sy == "G" and "C1W" in o and "C2W" in o) else None
        if c1 in o and c2 in o:
            dcb[(sat, c2)] = ((o[c2] - o[c1]) * 1e-9 * C, "OSB", tgd, ow)
        elif tgd is not None:
            dcb[(sat, c2)] = (tgd, "BRDC", tgd, ow)
        else:
            dcb[(sat, c2)] = (0.0, "none", None, ow)
    R_["dcb_m"] = np.array([dcb[(x, g.split(":")[1])][0] for x, g in zip(R_["sat"], R_["grp"])])
    R_["dcb_src"] = np.array([dcb[(x, g.split(":")[1])][1] for x, g in zip(R_["sat"], R_["grp"])])
    k = np.array([k_of[x] for x in R_["sy"]])
    R_["k"] = k
    R_["sig_tecu"] = R_["sig_m"] * k
    R_["stec_p"] = (R_["p4"] - R_["dcb_m"]) * k                  # biased by receiver DCB only
    R_["stec_l"] = (R_["l4lev"] - R_["dcb_m"]) * k
    log(f"  {len(obs)} epochs, {len(rec)} sat/signals, {len(set(R_['arc']))} arcs kept "
        f"({sum(1 for x in arcinfo if not x['kept'])} dropped <5 min), slips {nslip}, outliers {noutl}")
    return R_, arcinfo, dcb, dict(nslip=nslip, noutl=noutl, date=date, day0=day0)


# --------------------------------------------------------------------------------------- estimation
def geometry_for_map(R_, mp: dict):
    lat_i, lon_i = ipp(R_["lat_c"], R_["lon_rx"], R_["az"], R_["el"], mp["hipp"])
    M = mapping(R_["el"], mp["H"], mp["alpha"])
    return np.degrees(lat_i), np.degrees(lon_i), M


# Group delay of the MAX2771 IF filter (low-pass mode) relative to the 4.2 MHz filter with the signal
# at the centre, measured on 2026-10-27 with tools/ch_delay.py (conf L1/L1, CH2 filter and LO changed,
# 3-5 satellites tracked, scatter ~5 ns): (FBW code, signal offset from the LO in MHz) -> ns.
# The receiver DCB of a conf is delay(CH2 filter, L2 offset) - delay(CH1 filter, L1 offset).
FILTER_DELAY_NS = {(2, 0.0): 0.0, (1, 0.0): -74.0,
                   (7, 0.0): -100.3, (7, 7.14): -95.5, (7, -7.14): -94.5,
                   (3, 0.0): -116.2, (3, 7.14): -111.8, (3, 10.26): -99.1, (3, -10.26): -116.4}


def filter_delay_ns(fbw: int, off_mhz: float) -> float:
    """delay of one channel: nearest measured signal offset for this filter"""
    keys = [k for k in FILTER_DELAY_NS if k[0] == fbw]
    return FILTER_DELAY_NS[min(keys, key=lambda k: abs(k[1] - off_mhz))]

SIG_ROW = 0.2          # TECU: phase-shape noise + unmodelled structure of one epoch (method A)
PRIOR_GRAD = 1.0       # TECU/deg: prior sigma of the horizontal VTEC gradients (method A)
SIG_GIM = 2.5          # TECU: typical accuracy of a GIM, added to the arc levelling error (method B)


def arc_sigma(res: np.ndarray) -> float:
    """standard error (same unit as res) of the mean of an autocorrelated series: sd * sqrt(tau/N),
    tau = 1 + 2 sum(rho_k) up to the first non-positive autocorrelation.  The DLL code noise of this SDR
    is strongly correlated (rho(1 s) ~ 0.95), so the naive sd/sqrt(N) is 3-5 times too optimistic."""
    r = res - res.mean()
    n = len(r)
    v = float(r.var()) + 1e-12
    tau = 1.0
    for k in range(1, min(n // 3, 400)):
        rho = float(np.mean(r[:-k] * r[k:])) / v
        if rho <= 0:
            break
        tau += 2 * rho
    return math.sqrt(v * tau / n)


def _design(R_, rows, lat_i, lon_i, M, tmean, with_time):
    dlat = lat_i[rows] - math.degrees(R_["lat_c"])
    dlon = (lon_i[rows] - math.degrees(R_["lon_rx"])) * math.cos(R_["lat_c"])
    cols = [M[rows], M[rows] * dlat, M[rows] * dlon]
    if with_time:
        cols.append(M[rows] * (R_["t_utc"][rows] - tmean) / 3600.0)
    return np.column_stack(cols)


def fit_receiver(R_, use, lat_i, lon_i, M, gim_v, method: str, tmean: float, with_time: bool = False,
                 stride: int = 5):
    """Receiver DCB per group (TECU) from the levelled phase STEC S.
    method 'A' (self-consistent, no GIM): S = M (a0 + a1 dlat + a2 dlon [+ a3 dt]) + Br[group] + d[arc],
        d[arc] ~ N(0, sigma_lev^2) = arc levelling error (ridge pseudo-observations).  Br and a0 are only
        separated by the elevation (mapping) dependence of the phase shape.
    method 'B' (GIM-aided): Br[group] = weighted mean over arcs of mean(S - M V_gim)."""
    idx = np.where(use)[0]
    rows = idx[(np.arange(len(idx)) % stride) == 0]
    grps = sorted(set(R_["grp"][idx]))
    arcs = sorted(set(R_["arc"][idx]))
    S = R_["stec_l"]
    if method == "B":
        Br, sig = {}, {}
        for g in grps:
            num = den = 0.0
            for a in arcs:
                q = idx[(R_["arc"][idx] == a) & (R_["grp"][idx] == g)]
                if len(q) == 0:
                    continue
                w = 1.0 / (R_["sig_tecu"][q[0]] ** 2 + SIG_GIM ** 2)
                num += w * float(np.mean(S[q] - M[q] * gim_v[q]))
                den += w
            Br[g], sig[g] = num / den, math.sqrt(1.0 / den)
        return dict(Br=Br, sig=sig, a=np.zeros(3 + with_time), a_sig=np.full(3 + with_time, np.nan))
    X = _design(R_, rows, lat_i, lon_i, M, tmean, with_time)
    npar = X.shape[1]
    ga = np.array([[1.0 if R_["grp"][i] == g else 0.0 for g in grps] for i in rows])
    da = np.array([[1.0 if R_["arc"][i] == a else 0.0 for a in arcs] for i in rows])
    A = np.hstack([X, ga, da]) / SIG_ROW
    y = S[rows] / SIG_ROW
    P = np.zeros((len(arcs), A.shape[1]))
    sg = np.array([R_["sig_tecu"][np.where(R_["arc"] == a)[0][0]] for a in arcs])
    for k in range(len(arcs)):
        P[k, npar + len(grps) + k] = 1.0 / sg[k]
    Q = np.zeros((npar - 1, A.shape[1]))             # weak priors: gradients a1,a2 ~ N(0, 1 TECU/deg), a3 ~ N(0, 5 TECU/h)
    for k in range(1, npar):
        Q[k - 1, k] = 1.0 / (5.0 if (k == 3) else PRIOR_GRAD)
    AA = np.vstack([A, P, Q])
    yy = np.concatenate([y, np.zeros(len(arcs) + npar - 1)])
    sol, *_ = np.linalg.lstsq(AA, yy, rcond=None)
    try:
        cov = np.linalg.pinv(AA.T @ AA)
        sd = np.sqrt(np.clip(np.diag(cov), 0, None))
    except np.linalg.LinAlgError:
        sd = np.full(AA.shape[1], np.nan)
    Br = {g: sol[npar + i] for i, g in enumerate(grps)}
    sig = {g: sd[npar + i] for i, g in enumerate(grps)}
    return dict(Br=Br, sig=sig, a=sol[:npar], a_sig=sd[:npar])


def _stats(R_, V, gim):
    d = V - gim
    arcs = sorted(set(R_["arc"]))
    am = np.array([np.mean(d[R_["arc"] == a]) for a in arcs])
    return dict(bias=float(np.mean(d)), rms=float(np.sqrt(np.mean(d ** 2))), sd=float(np.std(d)),
                arc_bias=float(np.mean(am)), arc_rms=float(np.sqrt(np.mean(am ** 2))), arc_sd=float(np.std(am)),
                arc_means=am)


def shape_rms(R_, M, gim):
    """leveling-free consistency: rms (over rows) of S - M V_gim after removing each arc mean"""
    e = []
    for a in sorted(set(R_["arc"])):
        q = R_["arc"] == a
        d = R_["stec_l"][q] - M[q] * gim[q]
        e.append(d - d.mean())
    return float(np.sqrt(np.mean(np.concatenate(e) ** 2)))


def estimate(R_, ref: Ionex, with_time: bool = False):
    """Methods A and B for the three mappings.  Uncertainties of Br: formal (A: LSQ covariance,
    B: arc levelling errors + GIM) and leave-one-arc-out jackknife."""
    res = {}
    tmean = float(np.mean(R_["t_utc"]))
    arcs = sorted(set(R_["arc"]))
    allrows = np.ones(len(R_["t"]), bool)
    for name, mp in MAPPINGS.items():
        lat_i, lon_i, M = geometry_for_map(R_, mp)
        gim_v = ref.vtec(R_["t_utc"], lat_i, lon_i)
        out = {}
        for meth in ("A", "B"):
            f = fit_receiver(R_, allrows, lat_i, lon_i, M, gim_v, meth, tmean, with_time)
            jk = {g: [] for g in f["Br"]}
            if len(arcs) >= 4:
                for a in arcs:
                    use = R_["arc"] != a
                    if len(set(R_["grp"][use])) < len(f["Br"]):
                        continue
                    f2 = fit_receiver(R_, use, lat_i, lon_i, M, gim_v, meth, tmean, with_time)
                    for g in jk:
                        jk[g].append(f2["Br"][g])
            jsig = {g: (math.sqrt((len(v) - 1) / len(v) * float(np.sum((np.array(v) - np.mean(v)) ** 2))) if len(v) > 2 else float("nan"))
                    for g, v in jk.items()}
            Bvec = np.array([f["Br"][g] for g in R_["grp"]])
            V = (R_["stec_l"] - Bvec) / M
            Vp = (R_["stec_p"] - Bvec) / M
            st = _stats(R_, V, gim_v)
            st["rms_p"] = float(np.sqrt(np.mean((Vp - gim_v) ** 2)))
            out[meth] = dict(Br=f["Br"], Br_sig=f["sig"], Br_jk=jsig, a=f["a"], a_sig=f["a_sig"], V=V, Vp=Vp, **st)
        res[name] = dict(lat_i=lat_i, lon_i=lon_i, M=M, gim=gim_v, shape=shape_rms(R_, M, gim_v), **out)
    return res


def rot_roti(R_, lag: float = 30.0, win: float = 300.0):
    """ROT (TECU/min) from the levelled-phase STEC differenced over `lag` seconds; ROTI = std of ROT
    over `win` seconds.  Per arc.  (1 Hz data: this is NOT S4 / sigma-phi, which need 50 Hz.)"""
    rot = np.full(len(R_["t"]), np.nan)
    roti = np.full(len(R_["t"]), np.nan)
    S = R_["stec_l"]
    for ar in set(R_["arc"]):
        idx = np.where(R_["arc"] == ar)[0]
        t = R_["t"][idx]
        s = S[idx]
        j = np.searchsorted(t, t - lag)
        ok = (np.abs(t - t[np.clip(j, 0, len(t) - 1)] - lag) < 1.0)
        r = np.full(len(idx), np.nan)
        r[ok] = (s[ok] - s[j[ok]]) / (lag / 60.0)
        rot[idx] = r
        for q in range(len(idx)):
            m = (t > t[q] - win) & (t <= t[q]) & ~np.isnan(r)
            if m.sum() >= 0.8 * win / 1.0 * 0.5:
                roti[idx[q]] = np.std(r[m])
    return rot, roti


# --------------------------------------------------------------------------------------- plots / output
def plot_all(s: Session, R_, est, mp_name, info, outdir, ref: Ionex):
    tag = s.tag
    sats = sorted(set(R_["sat"]))
    cmap = plt.get_cmap("tab20")
    col = {x: cmap(i % 20) for i, x in enumerate(sats)}
    th = (R_["t_utc"] - R_["t_utc"].min()) / 60.0
    r = est[mp_name]
    A = r["A"]

    # 1 STEC
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), sharex=True)
    for x in sats:
        q = R_["sat"] == x
        ax[0].plot(th[q], R_["stec_p"][q], ".", ms=1, color=col[x], alpha=0.35)
        ax[0].plot(th[q], R_["stec_l"][q], "-", lw=1.1, color=col[x], label=x)
        ax[1].plot(th[q], R_["stec_l"][q] - A["Br"][R_["grp"][q][0]], "-", lw=1.1, color=col[x], label=x)
    ax[0].set_title("STEC biaisé (code points / phase calée trait), DCB sat. corrigé")
    ax[1].set_title("STEC phase calée, DCB récepteur (méthode A) retiré")
    for a_ in ax:
        a_.set_xlabel("minutes depuis le début"); a_.set_ylabel("TECU"); a_.grid(alpha=0.3)
    ax[1].legend(ncol=2, fontsize=7)
    fig.suptitle(f"{tag} : STEC par satellite"); fig.tight_layout(); fig.savefig(f"{outdir}/{tag}_stec.png", dpi=130); plt.close(fig)

    # 2 VTEC vs GIM
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), sharey=True)
    for x in sats:
        q = R_["sat"] == x
        ax[0].plot(th[q], A["V"][q], "-", lw=1.1, color=col[x], label=x)
        ax[0].plot(th[q], r["gim"][q], ":", lw=1.1, color=col[x])
        ax[1].plot(th[q], r["B"]["V"][q], "-", lw=1.1, color=col[x])
        ax[1].plot(th[q], r["gim"][q], ":", lw=1.1, color=col[x])
    ax[0].set_title(f"méthode A (auto-cohérente) : biais {A['bias']:+.2f}, RMS {A['rms']:.2f} TECU")
    ax[1].set_title(f"méthode B (DCB ajusté sur GIM) : RMS {r['B']['rms']:.2f} TECU")
    for a_ in ax:
        a_.set_xlabel("minutes depuis le début"); a_.grid(alpha=0.3)
    ax[0].set_ylabel("VTEC (TECU)"); ax[0].legend(ncol=2, fontsize=7)
    fig.suptitle(f"{tag} : VTEC au point de percée ({mp_name}); trait plein = mesure, pointillé = {ref.name} GIM")
    fig.tight_layout(); fig.savefig(f"{outdir}/{tag}_vtec_gim.png", dpi=130); plt.close(fig)

    # 3 sky + IPP (offsets only)
    fig = plt.figure(figsize=(11, 4.8))
    a1 = fig.add_subplot(1, 2, 1, projection="polar")
    a1.set_theta_zero_location("N"); a1.set_theta_direction(-1); a1.set_rlim(90, 0)
    a2 = fig.add_subplot(1, 2, 2)
    for x in sats:
        q = R_["sat"] == x
        a1.plot(R_["az"][q], np.degrees(R_["el"][q]), ".", ms=2, color=col[x])
        a1.annotate(x, (R_["az"][q][0], np.degrees(R_["el"][q][0])), fontsize=7)
        dlat = r["lat_i"][q] - math.degrees(R_["lat_c"])
        dlon = (r["lon_i"][q] - math.degrees(R_["lon_rx"])) * math.cos(R_["lat_c"])
        a2.plot(dlon, dlat, ".", ms=2, color=col[x])
        a2.annotate(x, (dlon[0], dlat[0]), fontsize=7)
    a2.plot(0, 0, "k^", ms=8)
    a2.set_xlabel("Δ est du récepteur (° , × cos lat)"); a2.set_ylabel("Δ nord (°)"); a2.grid(alpha=0.3)
    a2.set_aspect("equal"); a1.set_title("ciel (azimut, élévation)"); a2.set_title(f"points de percée {mp_name} (décalages)")
    fig.tight_layout(); fig.savefig(f"{outdir}/{tag}_sky_ipp.png", dpi=130); plt.close(fig)

    # 4 GIM comparison
    B = r["B"]
    fig, ax = plt.subplots(1, 3, figsize=(14, 4.2))
    ax[0].plot(r["gim"], A["V"], ".", ms=1.5, color="0.7", label="méthode A (sans GIM)")
    for x in sats:
        q = R_["sat"] == x
        ax[0].plot(r["gim"][q], B["V"][q], ".", ms=2, color=col[x], label=x)
    lim = [min(np.nanmin(r["gim"]), np.nanmin(B["V"])), max(np.nanmax(r["gim"]), np.nanmax(B["V"]))]
    ax[0].plot(lim, lim, "k-", lw=0.8)
    ax[0].set_xlabel(f"VTEC {ref.name} GIM (TECU)"); ax[0].set_ylabel("VTEC mesuré (TECU)"); ax[0].grid(alpha=0.3)
    ax[0].legend(ncol=2, fontsize=6)
    dA, dB = A["V"] - r["gim"], B["V"] - r["gim"]
    bins = np.linspace(min(dA.min(), dB.min()), max(dA.max(), dB.max()), 40)
    ax[1].hist(dA, bins=bins, color="0.7", label=f"A : biais {A['bias']:+.1f}, σ {A['sd']:.1f}")
    ax[1].hist(dB, bins=bins, color="#3b6ea5", alpha=0.7, label=f"B : biais {B['bias']:+.1f}, σ {B['sd']:.1f}")
    ax[1].legend(fontsize=7); ax[1].set_xlabel("VTEC mesuré − GIM (TECU)")
    for x in sats:
        q = R_["sat"] == x
        ax[2].plot(np.degrees(R_["el"][q]), dB[q], ".", ms=2, color=col[x])
    ax[2].axhline(0, color="k", lw=0.6); ax[2].set_xlabel("élévation (°)"); ax[2].set_ylabel("écart méthode B (TECU)"); ax[2].grid(alpha=0.3)
    fig.suptitle(f"{tag} : comparaison au GIM ({mp_name}); l'écart par satellite est dominé par l'erreur de calage code"); fig.tight_layout()
    fig.savefig(f"{outdir}/{tag}_gim_scatter.png", dpi=130); plt.close(fig)

    # 5 ROT / ROTI
    fig, ax = plt.subplots(2, 1, figsize=(10, 5.5), sharex=True)
    for x in sats:
        q = R_["sat"] == x
        ax[0].plot(th[q], info["rot"][q], "-", lw=0.7, color=col[x], label=x)
        ax[1].plot(th[q], info["roti"][q], "-", lw=1.0, color=col[x])
    ax[0].set_ylabel("ROT (TECU/min, Δ30 s)"); ax[1].set_ylabel("ROTI (TECU/min, 5 min)")
    ax[1].set_xlabel("minutes depuis le début"); ax[0].legend(ncol=4, fontsize=7)
    for a_ in ax:
        a_.grid(alpha=0.3)
    fig.suptitle(f"{tag} : ROT / ROTI à 1 Hz (proxy d'irrégularités, pas S4/σφ)"); fig.tight_layout()
    fig.savefig(f"{outdir}/{tag}_roti.png", dpi=130); plt.close(fig)


def write_csv(s: Session, R_, est, mp_name, info, outdir):
    r = est[mp_name]
    A, B = r["A"], r["B"]
    fn = f"{outdir}/{s.tag}_tec.csv"
    with open(fn, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t_utc_sod", "sat", "signal", "arc", "el_deg", "az_deg", "ipp_dlat_deg", "ipp_dlon_deg",
                    "l2_offset_corr_m", "stec_phase_levelled_tecu", "stec_code_tecu", "mapping",
                    "vtec_A_tecu", "vtec_B_tecu", "vtec_gim_tecu", "rot_tecu_min", "roti_tecu_min"])
        sod = R_["t_utc"] % 86400
        for i in range(len(sod)):
            w.writerow([f"{sod[i]:.1f}", R_["sat"][i], R_["grp"][i].split(":")[1], R_["arc"][i],
                        f"{math.degrees(R_['el'][i]):.2f}", f"{math.degrees(R_['az'][i]):.2f}",
                        f"{r['lat_i'][i] - math.degrees(R_['lat_c']):.3f}",
                        f"{r['lon_i'][i] - math.degrees(R_['lon_rx']):.3f}", f"{R_['ub'][i]:.4f}",
                        f"{R_['stec_l'][i]:.3f}", f"{R_['stec_p'][i]:.3f}", f"{r['M'][i]:.3f}",
                        f"{A['V'][i]:.3f}", f"{B['V'][i]:.3f}", f"{r['gim'][i]:.3f}",
                        "" if np.isnan(info["rot"][i]) else f"{info['rot'][i]:.3f}",
                        "" if np.isnan(info["roti"][i]) else f"{info['roti'][i]:.3f}"])
    return fn


def run_session(s: Session, args, log=print) -> dict:
    log(f"== {s.tag} {s.label}")
    ensure_rinex(s)
    ref = Ionex(s.ionex[0])
    R_, arcinfo, dcb, meta = build_rows(s, OFFSET_ENU, args.elmin, args.min_arc, args.slip_thr, log)
    if len(R_["t"]) < 100:
        raise RuntimeError("not enough usable data")
    mp = args.map
    est = estimate(R_, ref, with_time=args.time_term)
    A, B = est[mp]["A"], est[mp]["B"]
    # antenna-offset test: leveling-free shape rms with the correction, without it, and with the wrong sign
    shape = {"avec": est[mp]["shape"]}
    for nm, off in (("sans", (0.0, 0.0, 0.0)), ("signe_inverse", tuple(-x for x in OFFSET_ENU))):
        Rx, _, _, _ = build_rows(s, off, args.elmin, args.min_arc, args.slip_thr, lambda *_: None)
        lat_i, lon_i, M = geometry_for_map(Rx, MAPPINGS[mp])
        shape[nm] = shape_rms(Rx, M, ref.vtec(Rx["t_utc"], lat_i, lon_i))
    # method C: receiver DCB predicted from the IF filters of the conf (no fit at all, independent of
    # the GIM): P2 - P1 bias = delay(filter CH2) - delay(filter CH1)
    fbw = s.extra.get("fbw")
    if fbw:
        dly = filter_delay_ns(*fbw[1]) - filter_delay_ns(*fbw[0])
        BrC = {g: dly / (1.0 / k_tecu_per_m(*F[g[0]]) / C * 1e9) for g in A["Br"]}
        VC = (R_["stec_l"] - np.array([BrC[g] for g in R_["grp"]])) / est[mp]["M"]
        est[mp]["C"] = dict(Br=BrC, V=VC, dly_ns=dly, **_stats(R_, VC, est[mp]["gim"]))
        log(f"  méthode C (CH1 {fbw[0]}, CH2 {fbw[1]} -> {dly:+.1f} ns) : "
            f"biais VTEC {est[mp]['C']['bias']:+.2f} TECU, rms {est[mp]['C']['rms']:.2f} TECU")
    rot, roti = rot_roti(R_)
    info = dict(rot=rot, roti=roti)
    os.makedirs(args.out, exist_ok=True)
    plot_all(s, R_, est, mp, info, args.out, ref)
    write_csv(s, R_, est, mp, info, args.out)

    # other GIMs (cross-check of the reference itself) at the same IPPs
    gim_other = {}
    for fn in s.ionex[1:]:
        try:
            g = Ionex(fn)
            d = g.vtec(R_["t_utc"], est[mp]["lat_i"], est[mp]["lon_i"]) - est[mp]["gim"]
            gim_other[g.name + os.path.basename(fn)[3:9]] = (float(np.mean(d)), float(np.std(d)))
        except (OSError, ValueError, IndexError) as e:
            log(f"  [warn] {fn}: {e}")

    grps = sorted(A["Br"])
    sats = sorted(set(R_["sat"]))
    gm = est[mp]["gim"]
    summ = dict(tag=s.tag, date=str(meta["date"]), utc_mid_h=float(np.mean(R_["t_utc"]) % 86400) / 3600.0,
                dur_min=(R_["t"].max() - R_["t"].min()) / 60.0, n_sat=len(sats), n_arcs=len(set(R_["arc"])),
                n_rows=len(R_["t"]), slips=meta["nslip"], outliers=meta["noutl"], mapping=mp, gim=ref.name,
                gim_vtec_mean=float(np.mean(gm)), vtec_A_mean=float(np.mean(A["V"])),
                vtec_B_mean=float(np.mean(B["V"])), rot_p95=float(np.nanpercentile(np.abs(rot), 95)),
                roti_med=float(np.nanmedian(roti)), roti_max=float(np.nanmax(roti)))
    for g in grps:
        ns = 1.0 / k_tecu_per_m(*F[g[0]]) / C * 1e9                    # ns per TECU
        for meth, X in (("A", A), ("B", B)):
            summ[f"Br_{meth}_{g}_tecu"] = X["Br"][g]
            summ[f"Br_{meth}_{g}_ns"] = X["Br"][g] * ns
            summ[f"Br_{meth}_{g}_sig_ns"] = X["Br_sig"][g] * ns
            summ[f"Br_{meth}_{g}_jk_ns"] = X["Br_jk"][g] * ns
    for meth, X in (("A", A), ("B", B)):
        for k in ("bias", "rms", "sd", "arc_bias", "arc_rms", "arc_sd"):
            summ[f"{k}_{meth}"] = X[k]
    summ["a_A"] = [float(x) for x in A["a"]]
    summ["a_A_sig"] = [float(x) for x in A["a_sig"]]
    summ["sens"] = {n: dict(A_bias=est[n]["A"]["bias"], A_rms=est[n]["A"]["rms"], A_Br=est[n]["A"]["Br"],
                            B_Br=est[n]["B"]["Br"], B_rms=est[n]["B"]["rms"], shape=est[n]["shape"],
                            A_a0=float(est[n]["A"]["a"][0])) for n in est}
    summ["shape"] = shape
    summ["ub_range_cm"] = (float(R_["ub"].min() * 100), float(R_["ub"].max() * 100))
    summ["gim_other"] = gim_other
    persat = []
    for x in sats:
        q = R_["sat"] == x
        dd = A["V"][q] - gm[q]
        persat.append(dict(sat=x, n=int(q.sum()), src=str(R_["dcb_src"][q][0]), dcb_ns=float(R_["dcb_m"][q][0] / C * 1e9),
                           el=(math.degrees(R_["el"][q].min()), math.degrees(R_["el"][q].max())),
                           sig_lev=float(R_["sig_tecu"][q][0]),
                           bias_A=float(np.mean(dd)), bias_B=float(np.mean(B["V"][q] - gm[q])),
                           vtec_A=float(np.mean(A["V"][q])), gim=float(np.mean(gm[q]))))
    summ["persat"] = persat
    # (C1C-C2S DCB used, broadcast TGD-based C1W-C2W DCB, source, CODE OSB C1W-C2W DCB), all in ns
    summ["dcb_check"] = {k[0]: (v[0] / C * 1e9, (v[2] / C * 1e9 if v[2] is not None else None), v[1],
                                (v[3] / C * 1e9 if v[3] is not None else None)) for k, v in dcb.items()}
    summ["arcs"] = arcinfo
    log("  Br (ns) " + " ".join(f"{g}: A {summ[f'Br_A_{g}_ns']:+.1f}+-{summ[f'Br_A_{g}_jk_ns']:.1f} / B {summ[f'Br_B_{g}_ns']:+.1f}"
                                 f"+-{summ[f'Br_B_{g}_jk_ns']:.1f}" for g in grps))
    log(f"  [{mp}] A: bias {A['bias']:+.2f} rms {A['rms']:.2f} (arc-level rms {A['arc_rms']:.2f}) | "
        f"B: bias {B['bias']:+.2f} rms {B['rms']:.2f} (arc-level rms {B['arc_rms']:.2f}) | "
        f"shape rms avec/sans/inverse: {shape['avec']:.3f}/{shape['sans']:.3f}/{shape['signe_inverse']:.3f} TECU")
    return summ


def write_summary(all_s: list[dict], outdir: str):
    fn = f"{outdir}/summary.csv"
    keys = ["tag", "date", "utc_mid_h", "dur_min", "n_sat", "n_arcs", "n_rows", "slips", "outliers", "mapping", "gim",
            "gim_vtec_mean", "vtec_A_mean", "vtec_B_mean", "bias_A", "rms_A", "sd_A", "arc_bias_A", "arc_rms_A",
            "bias_B", "rms_B", "sd_B", "arc_bias_B", "arc_rms_B", "rot_p95", "roti_med", "roti_max"]
    brk = sorted({k for s in all_s for k in s if k.startswith("Br_")})
    with open(fn, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(keys + brk)
        for s in all_s:
            w.writerow([(f"{s[k]:.3f}" if isinstance(s.get(k), float) else s.get(k, "")) for k in keys + brk])
    return fn


def default_sessions() -> list[Session]:
    home = os.path.expanduser("~/EliseSDR")

    def prod(day: dt.date):
        doy = day.timetuple().tm_yday
        wk = gps_week_dir(day)
        ys = f"{day.year}{doy:03d}"
        cands = [f"COD0OPSRAP_{ys}0000_01D_01H_GIM.INX.gz", f"IGS0OPSRAP_{ys}0000_01D_02H_GIM.INX.gz",
                 f"ESA0OPSFIN_{ys}0000_01D_02H_GIM.INX.gz", f"JPL0OPSFIN_{ys}0000_01D_02H_GIM.INX.gz",
                 f"JPL0OPSRAP_{ys}0000_01D_02H_GIM.INX.gz", f"ESA0OPSRAP_{ys}0000_01D_01H_GIM.INX.gz"]
        ion = []
        for c in cands:
            f = get_product(c, f"ftp://gssc.esa.int/gnss/products/ionex/{day.year}/{doy:03d}/{c}", quiet=bool(ion))
            if f:
                ion.append(f)
        o = f"COD0OPSRAP_{ys}0000_01D_01D_OSB.BIA.gz"
        osb = get_product(o, f"ftp://gssc.esa.int/gnss/products/{wk}/{o}")
        return ion, osb

    out = []
    for tag, label, obs, nav, rt, day, fbw in [
        ("s20261022", "22/10 L1C+L2S (rover.obs), 22 min",
         f"{ROOT}/data/l2_fit_1022/rover.obs", f"{ROOT}/data/l2_fit_1022/rover.nav", None, dt.date(2026, 10, 22), ((2, 0.0), (2, 0.0))),
        ("s20261025", "25/10 L1C+L2S (rover_full.obs), 22 min",
         f"{ROOT}/data/rtk_valid_1025/rover_full.obs", f"{ROOT}/data/rtk_valid_1025/rover_full.nav", None, dt.date(2026, 10, 25), ((2, 0.0), (2, 0.0))),
        ("s20261026a", "26/10 10:03 L1B1 conf., 15 min",
         f"{RNX}/elisesdr_20261026_110304.obs", f"{RNX}/elisesdr_20261026_110304.nav", f"{home}/elisesdr_20261026_110304.rtcm3", dt.date(2026, 10, 26), ((7, 7.14), (2, 0.0))),
        ("s20261026b", "26/10 10:28 L1+L2+E5b, 25 min",
         f"{RNX}/elisesdr_20261026_112709.obs", f"{RNX}/elisesdr_20261026_112709.nav", f"{home}/elisesdr_20261026_112709.rtcm3", dt.date(2026, 10, 26), ((3, 7.14), (3, 10.26))),
    ]:
        ion, osb = prod(day)
        out.append(Session(tag, obs, nav, ion, osb, rt, label, extra=dict(fbw=fbw)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="run the 4 reference sessions")
    ap.add_argument("--obs"); ap.add_argument("--nav"); ap.add_argument("--tag", default="session")
    ap.add_argument("--ionex", nargs="+"); ap.add_argument("--osb")
    ap.add_argument("--map", default="slm450", choices=list(MAPPINGS), help="mapping used for the main outputs")
    ap.add_argument("--elmin", type=float, default=15.0)
    ap.add_argument("--min-arc", type=float, default=300.0, help="minimum arc length (s)")
    ap.add_argument("--slip-thr", type=float, default=0.05, help="L4 jump threshold (m)")
    ap.add_argument("--time-term", action="store_true", help="add a slow time term a3*dt to the VTEC model")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    if args.all:
        sess = default_sessions()
    elif args.obs and args.nav and args.ionex:
        sess = [Session(args.tag, args.obs, args.nav, args.ionex, args.osb)]
    else:
        ap.error("give --all or --obs/--nav/--ionex")
    summ = []
    for s in sess:
        try:
            summ.append(run_session(s, args))
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as e:
            print(f"  [error] {s.tag}: {e}")
    if summ:
        print("summary:", write_summary(summ, args.out))
        import json
        with open(f"{args.out}/summary_full.json", "w") as fh:
            json.dump(summ, fh, indent=1, default=lambda o: float(o) if isinstance(o, (np.floating, np.integer)) else str(o))
    return 0 if summ else 1


if __name__ == "__main__":
    sys.exit(main())
