"""Audit of the carrier-phase cycle slips of the rover, with a known antenna position.

For each GPS satellite and frequency, the double-difference phase residual (rover - base,
geometry removed with the known position) is followed epoch by epoch. A jump between two
consecutive epochs is a cycle slip of the rover or of the base; the script reports its size
(about 0.5 = half-cycle, about 1 = full cycle) and whether the rover flagged it in the RINEX LLI
digit (bit 0: loss of lock, bit 1: half-cycle ambiguity). Unflagged slips break RTK fixes.

usage: python3 -I tools/slip_audit.py rover.obs base.obs nav "x y z" REF [L2CODE]
"""
import sys, math, collections, datetime
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from l2_ddfrac import parse_nav, geom, elev, rx_clock, LAM


def parse_obs_lli(fn):
    """like l2_ddfrac.parse_obs, plus the LLI digit of each phase: data[t][sat][code] = (value, lli)"""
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
            p = l[1:].split(); t = int(p[3]) * 3600 + int(p[4]) * 60 + float(p[5]); data[t] = {}
            continue
        if l[0] != "G" or t is None: continue
        v = {}
        for i, name in enumerate(ty["G"]):
            f = l[3 + 16 * i: 3 + 16 * i + 16]
            if f[:14].strip():
                lli = int(f[14]) if len(f) > 14 and f[14].isdigit() else 0
                v[name] = (float(f[:14]), lli)
        data[t][l[:3]] = v
    return pos, data


def main():
    rov_fn, base_fn, nav_fn, rpos, ref = sys.argv[1:6]
    l2code = sys.argv[6] if len(sys.argv) > 6 else "L2S"
    bpos, B = parse_obs_lli(base_fn); _, R = parse_obs_lli(rov_fn); eph = parse_nav(nav_fn)
    rx = tuple(map(float, rpos.split()))
    for l in open(rov_fn):
        if l.startswith(">"):
            p = l[1:].split(); day = datetime.date(int(p[0]), int(p[1]), int(p[2])); break
    sow0 = ((day.weekday() + 1) % 7) * 86400.0
    bt = {round(t): t for t in B}
    keys = {1: ("L1C", "L1C"), 2: (l2code, "L2X")}
    series = collections.defaultdict(list)       # (f, sat) -> [(t, dd, lli_rov_sat, lli_rov_ref, lli_base)]
    for tr, ro in sorted(R.items()):
        tb = bt.get(round(tr))
        if tb is None: continue
        ba = B[tb]; sats = [s for s in ro if s in ba and eph.get(s)]
        val = lambda o: {k: v[0] for k, v in o.items()}
        dtr = rx_clock(eph, sow0, {s: val(ro[s]) for s in sats}, rx, tr)
        dtb = rx_clock(eph, sow0, {s: val(ba[s]) for s in sats}, bpos, tb)
        if dtr is None or dtb is None: continue
        geo = {}
        for s in sats:
            e = min(eph[s], key=lambda e: abs(e["toc_sod"] - tr))
            rr, _, sp = geom(e, sow0, rx, tr - dtr); rb, _, _ = geom(e, sow0, bpos, tb - dtb)
            if elev(rx, sp) >= 15: geo[s] = (rr - rb, elev(rx, sp))
        for f, (kr, kb) in keys.items():
            ok = [s for s in geo if kr in ro[s] and kb in ba[s]]
            if ref not in ok: continue
            sd = {s: ro[s][kr][0] - ba[s][kb][0] - geo[s][0] / LAM[f] for s in ok}
            for s in ok:
                if s == ref: continue
                series[(f, s)].append((tr, sd[s] - sd[ref], ro[s][kr][1], ro[ref][kr][1],
                                       ba[s][kb][1] | ba[ref][kb][1], geo[s][1]))
    print(f"référence {ref} ; saut = variation > 0,2 cycle entre deux époques consécutives (1 s)")
    tot = collections.Counter()
    for (f, s), L in sorted(series.items()):
        for a, b in zip(L, L[1:]):
            if b[0] - a[0] > 1.5: tot[(f, "trou")] += 1; continue      # gap: re-acquisition, not a slip
            d = b[1] - a[1]
            if abs(d) < 0.2: continue
            frac = abs(d - round(d * 2) / 2)
            kind = "0,5" if abs(abs(d) % 1 - 0.5) < 0.15 else ("entier" if frac < 0.15 else "autre")
            flagged = (b[2] & 3) or (b[3] & 3)
            base = b[4] & 3
            who = "signalé" if flagged else ("base" if base else "NON SIGNALÉ")
            tot[(f, kind, who)] += 1
            hh = int(b[0] // 3600); mm = int(b[0] % 3600 // 60); ss = int(b[0] % 60)
            print(f"L{f} {s} {hh:02d}:{mm:02d}:{ss:02d} saut {d:+.2f} cycle ({kind}) élév {b[5]:.0f}° -> {who}")
    print("\nRésumé :")
    for k, n in sorted(tot.items()): print(" ", " / ".join(f"L{x}" if i == 0 else str(x) for i, x in enumerate(k)), ":", n)


if __name__ == "__main__":
    main()
