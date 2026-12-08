"""Split the GPS code multipath/noise of one session into fast noise and slow multipath, per satellite.

MP1 = P1 - (1 + 2/(a-1)) L1 + (2/(a-1)) L2 (metres, a = (f1/f2)^2) removes geometry, clocks, troposphere
and first-order ionosphere; what is left is P1 code multipath + code noise + a constant per arc.
Per continuous arc (split at gaps > 5 s or MP1 jumps > 10 m = phase slip), the mean is removed and:
  fast = std(diff(MP1)) / sqrt(2)          white receiver noise (DLL thermal noise)
  slow = std(60 s moving average of MP1)    multipath from distant reflectors (minutes period)
Receiver noise: fast >> slow, similar for every satellite at equal C/N0.
Distant multipath: slow >> fast, depends on the satellite direction (azimuth/elevation).

usage: python3 -I tools/mp_split.py rover.obs rover.nav [ELMIN]
"""
import sys, math, datetime
import numpy as np
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from l2_ddfrac import parse_obs, parse_nav, satpos, elev, C

F1, F2 = 1575.42e6, 1227.60e6
K2 = 2.0 / ((F1 / F2) ** 2 - 1.0)


def main():
    obs_fn, nav_fn = sys.argv[1:3]
    elmin = float(sys.argv[3]) if len(sys.argv) > 3 else 10.0
    rr, R = parse_obs(obs_fn)
    nav = parse_nav(nav_fn)
    day = datetime.date(*map(int, [l for l in open(obs_fn) if l.startswith(">")][0].split()[1:4]))
    sow0 = ((day.weekday() + 1) % 7) * 86400.0
    series = {}
    for t in sorted(R):
        for sat, o in R[t].items():
            if not sat.startswith("G"):
                continue
            P1, L1, L2, S1 = o.get("C1C"), o.get("L1C"), o.get("L2S") or o.get("L2X"), o.get("S1C")
            if not (P1 and L1 and L2):
                continue
            lam1, lam2 = C / F1, C / F2
            mp = P1 - (1 + K2) * L1 * lam1 + K2 * L2 * lam2
            series.setdefault(sat, []).append((t, mp, S1 or 0.0))
    print(f"{'sat':4s} {'n':>5s} {'C/N0':>5s} {'az':>5s} {'el':>4s} {'fast(m)':>8s} {'slow(m)':>8s} {'total(m)':>8s}")
    rows = []
    for sat, s in sorted(series.items()):
        t = np.array([x[0] for x in s]); m = np.array([x[1] for x in s]); cn = np.array([x[2] for x in s])
        cut = np.where((np.diff(t) > 5) | (np.abs(np.diff(m)) > 10))[0] + 1
        fast, slow, tot, n = [], [], [], 0
        for a, b in zip(np.r_[0, cut], np.r_[cut, len(t)]):
            if b - a < 120:
                continue
            x = m[a:b] - np.mean(m[a:b])
            fast.append(np.std(np.diff(x)) / math.sqrt(2))
            k = np.ones(60) / 60
            slow.append(np.std(np.convolve(x, k, mode="valid")))
            tot.append(np.std(x)); n += b - a
        if not n:
            continue
        az = el = float("nan")
        if rr and nav.get(sat):
            tm = t[len(t) // 2]
            e = min(nav[sat], key=lambda x: abs((sow0 + tm - x["toe"] + 302400) % 604800 - 302400))
            sp, _ = satpos(e, tm, sow0)
            el = elev(rr, sp)
            lat = math.atan2(rr[2], math.hypot(rr[0], rr[1])); lon = math.atan2(rr[1], rr[0])
            d = [sp[k] - rr[k] for k in range(3)]
            de = -math.sin(lon) * d[0] + math.cos(lon) * d[1]
            dn = -math.sin(lat) * math.cos(lon) * d[0] - math.sin(lat) * math.sin(lon) * d[1] + math.cos(lat) * d[2]
            az = math.degrees(math.atan2(de, dn)) % 360
        rows.append((sat, n, float(np.mean(cn[cn > 0])) if np.any(cn > 0) else 0.0, az, el,
                     float(np.mean(fast)), float(np.mean(slow)), float(np.mean(tot))))
    for r in rows:
        if not math.isnan(r[4]) and r[4] < elmin:
            continue
        print(f"{r[0]:4s} {r[1]:5d} {r[2]:5.1f} {r[3]:5.0f} {r[4]:4.0f} {r[5]:8.2f} {r[6]:8.2f} {r[7]:8.2f}")


if __name__ == "__main__":
    main()
