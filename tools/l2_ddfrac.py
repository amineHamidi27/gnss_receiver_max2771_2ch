"""Fractional part of the GPS carrier double differences between two receivers, per satellite.

Measures the per-satellite L2 phase offsets of the rover (see the L2 phase table in the app).
L1 is printed as a check: with right positions it must be ~0.

usage:
  python3 -I tools/l2_ddfrac.py rover.obs base.obs nav "x y z"|hdr REF [L2CODE [NMIN]]
    rover position: ECEF (m) or "hdr" to use the APPROX POSITION of the rover RINEX header
    REF: reference satellite (e.g. G29); L2CODE: rover L2 phase code (default L2S, L2X for a base)
The base position is read from the base RINEX header (RTCM 1005/1006 written by convbin).
Prints, per satellite, the circular mean of (DD phase - DD geometry / lambda) mod 1, its spread
and the value of each continuous arc. Satellites below 15 deg are ignored.
"""
import sys, math, cmath, collections

C = 299792458.0; MU = 3.986005e14; OMGE = 7.2921151467e-5
LAM = {1: C / 1575.42e6, 2: C / 1227.60e6}


def parse_obs(fn):
    hdr = True; ty = {}; pos = None; data = {}; t = None; cur = None
    for l in open(fn):
        if hdr:
            if "SYS / # / OBS TYPES" in l:
                if l[0] != " ": cur = l[0]; ty[cur] = l[7:60].split()
                else: ty[cur] += l[7:60].split()
            elif "APPROX POSITION XYZ" in l: pos = tuple(map(float, l[:42].split()))
            elif "END OF HEADER" in l: hdr = False
            continue
        if l[0] == ">":
            p = l[1:].split()
            t = int(p[3]) * 3600 + int(p[4]) * 60 + float(p[5])
            data[t] = {}
            continue
        if l[0] != "G" or t is None: continue
        v = {}
        for i, name in enumerate(ty["G"]):
            f = l[3 + 16 * i: 3 + 16 * i + 14]
            if f.strip(): v[name] = float(f)
        data[t][l[:3]] = v
    return pos, data


def parse_nav(fn):
    eph = collections.defaultdict(list); hdr = True; lines = []
    num = lambda s: float(s.replace("D", "E"))
    for l in open(fn):
        if hdr:
            if "END OF HEADER" in l: hdr = False
            continue
        if l[0] in "GRECJIS": lines = [l]
        else: lines.append(l)
        if lines and lines[0][0] == "G" and len(lines) == 8:
            h = lines[0]; vals = [num(h[23 + 19 * k: 42 + 19 * k]) for k in range(3)]
            for x in lines[1:]:
                vals += [num(x[4 + 19 * k: 23 + 19 * k]) for k in range(4) if x[4 + 19 * k: 23 + 19 * k].strip()]
            hh, mm, ss = int(h[15:17]), int(h[18:20]), int(h[21:23])
            eph[h[:3]].append(dict(af0=vals[0], af1=vals[1], af2=vals[2], crs=vals[4], dn=vals[5], m0=vals[6],
                                   cuc=vals[7], e=vals[8], cus=vals[9], sqa=vals[10], toe=vals[11], cic=vals[12],
                                   om0=vals[13], cis=vals[14], i0=vals[15], crc=vals[16], w=vals[17], omd=vals[18],
                                   idot=vals[19], toc_sod=hh * 3600 + mm * 60 + ss))
            lines = []
    return eph


def satpos(e, t_sod, sow0):
    """ECEF position and clock of a GPS satellite at GPS second of day t_sod (sow0: GPS seconds of
    week at 00:00 of the day)."""
    tk = (sow0 + t_sod - e["toe"] + 302400) % 604800 - 302400
    A = e["sqa"] ** 2; n = math.sqrt(MU / A ** 3) + e["dn"]; M = e["m0"] + n * tk
    E = M
    for _ in range(10): E = M + e["e"] * math.sin(E)
    nu = math.atan2(math.sqrt(1 - e["e"] ** 2) * math.sin(E), math.cos(E) - e["e"])
    u = nu + e["w"]; r = A * (1 - e["e"] * math.cos(E)); i = e["i0"] + e["idot"] * tk
    u, r, i = (u + e["cus"] * math.sin(2 * u) + e["cuc"] * math.cos(2 * u),
               r + e["crs"] * math.sin(2 * u) + e["crc"] * math.cos(2 * u),
               i + e["cis"] * math.sin(2 * u) + e["cic"] * math.cos(2 * u))
    x, y = r * math.cos(u), r * math.sin(u)
    O = e["om0"] + (e["omd"] - OMGE) * tk - OMGE * e["toe"]
    pos = (x * math.cos(O) - y * math.cos(i) * math.sin(O), x * math.sin(O) + y * math.cos(i) * math.cos(O),
           y * math.sin(i))
    dtc = t_sod - e["toc_sod"]
    dts = e["af0"] + e["af1"] * dtc + e["af2"] * dtc * dtc - 4.442807633e-10 * e["e"] * e["sqa"] * math.sin(E)
    return pos, dts


def geom(e, sow0, rx, trx):
    """range (with Earth rotation), satellite clock and position for a receiver at rx, time trx"""
    tau = 0.07
    for _ in range(3):
        (X, Y, Z), dts = satpos(e, trx - tau, sow0)
        a = OMGE * tau
        sp = (X * math.cos(a) + Y * math.sin(a), -X * math.sin(a) + Y * math.cos(a), Z)
        rho = math.dist(sp, rx); tau = rho / C
    return rho, dts, sp


def elev(rx, sp):
    lat = math.atan2(rx[2], math.hypot(rx[0], rx[1])); lon = math.atan2(rx[1], rx[0])
    d = [sp[k] - rx[k] for k in range(3)]
    u = math.cos(lat) * math.cos(lon) * d[0] + math.cos(lat) * math.sin(lon) * d[1] + math.sin(lat) * d[2]
    return math.degrees(math.asin(u / math.sqrt(sum(x * x for x in d))))


def rx_clock(eph, sow0, obs, rx, t):
    """receiver clock (s) from the L1 pseudoranges (median, iono/tropo ignored: ~10 ns, enough
    for the satellite motion during the clock offset)"""
    d = []
    for s, v in obs.items():
        e = min(eph[s], key=lambda e: abs(e["toc_sod"] - t)) if eph.get(s) else None
        if e and "C1C" in v:
            rho, dts, _ = geom(e, sow0, rx, t)
            d.append((v["C1C"] - rho + C * dts) / C)
    return sorted(d)[len(d) // 2] if len(d) >= 4 else None


def main():
    rov_fn, base_fn, nav_fn, rpos, ref = sys.argv[1:6]
    l2code = sys.argv[6] if len(sys.argv) > 6 else "L2S"
    nmin = int(sys.argv[7]) if len(sys.argv) > 7 else 60   # min epochs per satellite
    bpos, B = parse_obs(base_fn); rpos_h, R = parse_obs(rov_fn); eph = parse_nav(nav_fn)
    rx = rpos_h if rpos == "hdr" else tuple(map(float, rpos.split()))
    # GPS seconds of week at 00:00 of the observation day, from the first epoch date
    import datetime
    for l in open(rov_fn):
        if l.startswith(">"):
            p = l[1:].split(); day = datetime.date(int(p[0]), int(p[1]), int(p[2])); break
    sow0 = ((day.weekday() + 1) % 7) * 86400.0
    keys = {1: ("L1C", "L1C"), 2: (l2code, "L2X")}
    bt = {round(t): t for t in B}       # rover epochs may be tagged a few ms off the base epochs
    res = collections.defaultdict(list)
    for tr, ro in sorted(R.items()):
        tb = bt.get(round(tr))
        if tb is None: continue
        ba = B[tb]
        sats = [s for s in ro if s in ba and eph.get(s)]
        dtr = rx_clock(eph, sow0, {s: ro[s] for s in sats}, rx, tr)
        dtb = rx_clock(eph, sow0, {s: ba[s] for s in sats}, bpos, tb)
        if dtr is None or dtb is None: continue
        geo = {}
        for s in sats:
            e = min(eph[s], key=lambda e: abs(e["toc_sod"] - tr))
            rr, _, sp = geom(e, sow0, rx, tr - dtr)
            rb, _, _ = geom(e, sow0, bpos, tb - dtb)
            if elev(rx, sp) >= 15: geo[s] = rr - rb
        for f, (kr, kb) in keys.items():
            sd = {s: ro[s][kr] - ba[s][kb] - geo[s] / LAM[f] for s in geo if kr in ro[s] and kb in ba[s]}
            if ref not in sd: continue
            for s, v in sd.items():
                if s != ref: res[(f, s)].append((tr, v - sd[ref]))
    print(f"référence {ref}, élévation >= 15°, L2 mobile {l2code} / base L2X")
    for (f, s), L in sorted(res.items()):
        if len(L) < nmin: continue
        arcs = [[L[0]]]                 # an arc ends on a gap or a jump > 0.3 cycle
        for a, b in zip(L, L[1:]):
            if b[0] - a[0] > 2 or abs(b[1] - a[1]) > 0.3: arcs.append([])
            arcs[-1].append(b)
        arcs = [a for a in arcs if len(a) >= min(30, nmin)]
        if not arcs: continue
        z = sum(cmath.exp(2j * math.pi * v) for a in arcs for _, v in a); n = sum(len(a) for a in arcs)
        m = cmath.phase(z) / (2 * math.pi)
        spread = math.sqrt(max(0.0, -2 * math.log(max(abs(z) / n, 1e-9)))) / (2 * math.pi)
        per = " ".join(f"{cmath.phase(sum(cmath.exp(2j * math.pi * v) for _, v in a)) / (2 * math.pi):+.2f}"
                       for a in arcs)
        print(f"L{f} {s}: {m:+.2f} cycle  (dispersion {spread:.2f}, {n} époques, {len(arcs)} arcs: {per})")


if __name__ == "__main__":
    main()
