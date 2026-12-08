"""Offline PPP (RTKLIB rnx2rtkp) of the dual-frequency rover sessions with CODE rapid products.

usage: python3 -I tools/ppp_offline.py [--only TAG] [--keep-pos]

For each session (obs, nav, reference pos_xyz.txt) it
  1. applies the CODE Bias-SINEX OSB to the GPS code (C1C, C2S) and phase (L1C, L2S) observations so that
     they are consistent with the CODE clocks (which are referenced to the C1W/C2W ionosphere-free pair),
  2. runs rnx2rtkp in ppp-static and ppp-kine (conf files written to a scratch dir, ionosphere-free
     dual-frequency, estimated troposphere, igs20 satellite PCO/PCV + ELISE2ANT receiver PCO),
  3. converts every epoch to an ENU offset w.r.t. pos_xyz.txt and writes ONLY offsets (CSV) + summary.
Absolute coordinates are never printed or written (the raw .pos files stay in the scratch dir and are removed).
The reference file must not be moved: it is read here, only the differences leave the process.
"""
import sys, os, re, math, json, shutil, subprocess, argparse, tempfile
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")
PRODUCTS = os.path.join(D, "ppp", "products")
OUT = os.path.join(D, "ppp")
C = 299792458.0
F = {"1": 1575.42e6, "2": 1227.60e6}

SESSIONS = {
    "s20261022": dict(obs="l2_fit_1022/rover.obs", nav="l2_fit_1022/rover.nav", ref="l2_fit_1022/pos_xyz.txt", doy=295),
    "s20261025": dict(obs="rtk_valid_1025/rover_full.obs", nav="rtk_valid_1025/rover_full.nav",
                      ref="rtk_valid_1025/pos_xyz.txt", doy=298),
}
ATX = os.path.join(PRODUCTS, "igs20_GE_elise.atx")

CONF = """pos1-posmode={mode}
pos1-frequency=l1+2
pos1-soltype=forward
pos1-elmask={el}
pos1-snrmask_r=off
pos1-snrmask_b=off
pos1-ionoopt=dual-freq
pos1-tropopt=est-ztd
pos1-sateph=precise
pos1-posopt1=on
pos1-posopt2=on
pos1-posopt3=on
pos1-posopt4=on
pos1-posopt5=off
pos1-posopt6=off
pos1-exclsats=
pos1-navsys=1
pos1-tidecorr=on
pos2-armode=off
pos2-rejgdop=1000
pos2-rejionno=1000
stats-eratio1={eratio}
stats-eratio2={eratio}
stats-errphase=0.003
stats-errphaseel=0.003
stats-prnaccelh=1
stats-prnaccelv=0.1
stats-prnbias=0.0001
stats-prniono=0.001
stats-prntrop=0.0001
stats-prnpos=0
stats-clkstab=5e-12
out-solformat=xyz
out-outhead=on
out-outopt=off
out-timesys=gpst
out-timeform=hms
out-height=ellipsoidal
ant1-anttype=ELISE2ANT
ant1-antdele=0
ant1-antdeln=0
ant1-antdelu=0
file-satantfile={atx}
file-rcvantfile={atx}
"""


def read_osb(path: str) -> dict:
    osb = {}
    on = False
    for l in open(path, errors="replace"):
        if l.startswith("+BIAS/SOLUTION"): on = True; continue
        if l.startswith("-BIAS/SOLUTION"): break
        if on and l.startswith(" OSB"):
            p = l.split()
            if len(p) >= 8 and p[2][0] == "G" and p[6] == "ns": osb[(p[2], p[3])] = float(p[7])
    return osb


def apply_osb(src: str, dst: str, osb: dict, c2s_shift_m: float = 0.0, use_osb: bool = True) -> dict:
    """rewrite GPS C1C/C2S (m) and L1C/L2S (cycles) minus OSB; returns counters. c2s_shift_m: test offset."""
    hdr = True; types = []; cnt = dict(sat=0, c1=0, c2=0, l1=0, l2=0, miss=0)
    with open(src) as fi, open(dst, "w") as fo:
        for l in fi:
            if hdr:
                if "SYS / # / OBS TYPES" in l and l[0] == "G": types = l[7:60].split()
                if "END OF HEADER" in l: hdr = False
                fo.write(l); continue
            if l[0] != "G" or not types:
                fo.write(l); continue
            prn = l[:3]; s = list(l.rstrip("\n").ljust(3 + 16 * len(types)))
            cnt["sat"] += 1
            for i, name in enumerate(types):
                a = 3 + 16 * i; fld = "".join(s[a:a + 14])
                if not fld.strip(): continue
                v = float(fld); key = {"C1C": "C1C", "C2S": "C2S", "L1C": "L1C", "L2S": "L2S"}.get(name)
                if key is None: continue
                if use_osb:
                    b = osb.get((prn, key))
                    if b is None and key in ("L1C", "L2S"):
                        b = osb.get((prn, key[0] + key[1] + "W"))   # no phase entry for this code
                    if b is None: cnt["miss"] += 1; continue
                    if key[0] == "C": v -= b * 1e-9 * C
                    else: v -= b * 1e-9 * F[key[1]]
                if key == "C2S": v += c2s_shift_m
                cnt[{"C1C": "c1", "C2S": "c2", "L1C": "l1", "L2S": "l2"}[key]] += 1
                s[a:a + 14] = list(f"{v:14.3f}")
            fo.write("".join(s).rstrip() + "\n")
    return cnt


def ecef2enu_mat(x: np.ndarray):
    a = 6378137.0; f = 1 / 298.257223563; e2 = f * (2 - f)
    lon = math.atan2(x[1], x[0]); p = math.hypot(x[0], x[1]); lat = math.atan2(x[2], p * (1 - e2))
    for _ in range(6):
        N = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        lat = math.atan2(x[2] + e2 * N * math.sin(lat), p)
    sl, cl, so, co = math.sin(lat), math.cos(lat), math.sin(lon), math.cos(lon)
    return np.array([[-so, co, 0], [-sl * co, -sl * so, cl], [cl * co, cl * so, sl]])


def read_first_epoch(obs: str) -> float:
    """seconds of day (GPST) of the first observation"""
    for l in open(obs):
        if "TIME OF FIRST OBS" in l:
            p = l.split(); return int(p[3]) * 3600 + int(p[4]) * 60 + float(p[5])
    raise ValueError("no TIME OF FIRST OBS")


def read_pos(path: str, ref: np.ndarray):
    """-> (t_sod, enu offsets (n,3), Q) ; ENU relative to ref, no absolute value kept"""
    R = ecef2enu_mat(ref); t = []; d = []; q = []
    for l in open(path):
        if l.startswith("%") or not l.strip(): continue
        p = l.split()
        h, m, s = p[1].split(":")
        t.append(int(h) * 3600 + int(m) * 60 + float(s))
        d.append(R @ (np.array(p[2:5], float) - ref)); q.append(int(p[5]))
    return np.array(t), np.array(d).reshape(-1, 3), np.array(q)


# ETRS89 is frozen to the Eurasian plate at 1989.0; reference positions obtained from a base given in ETRS89
# (RGP/Centipede) are therefore shifted by the plate motion w.r.t. ITRF2020 (PPP). Approximate Euler pole
# (ETRF2000 vs ITRF2000, Altamimi et al. 2008, mas/yr) used only for the "plate-corrected" diagnostic column.
OMEGA_MASYR = np.array([0.081, 0.490, -0.792])


def plate_shift_enu(ref: np.ndarray, epoch_year: float) -> np.ndarray:
    """ITRF(t) minus ETRS89 plate-motion estimate in ENU (m), to be subtracted from PPP-minus-reference"""
    om = OMEGA_MASYR * 1e-3 / 206264.806 * 1.0   # rad/yr
    v = np.cross(om, ref)                        # m/yr
    return -(ecef2enu_mat(ref) @ (v * (epoch_year - 1989.0)))   # ITRF minus ETRS89 (towards NE)


def run_case(tag: str, mode: str, eratio: int, scratch: str, ses: dict, osb: dict, use_osb=True,
             c2s_shift=0.0, el=15, label=None):
    label = label or f"{mode}_r{eratio}"
    obs = os.path.join(D, ses["obs"]); nav = os.path.join(D, ses["nav"])
    doy = ses["doy"]
    pre = os.path.join(PRODUCTS, f"COD0OPSRAP_2026{doy}0000_01D_")
    sp3, clk = pre + "05M_ORB.SP3", pre + "30S_CLK.CLK"
    wo = os.path.join(scratch, f"{tag}_{label}.obs")
    cnt = apply_osb(obs, wo, osb, c2s_shift, use_osb)
    conf = os.path.join(scratch, f"{tag}_{label}.conf")
    open(conf, "w").write(CONF.format(mode=mode, eratio=eratio, atx=ATX, el=el))
    pos = os.path.join(scratch, f"{tag}_{label}.pos")
    r = subprocess.run(["rnx2rtkp", "-k", conf, "-o", pos, wo, nav, sp3, clk], capture_output=True, text=True, cwd=scratch)
    if not os.path.exists(pos):
        raise RuntimeError(f"rnx2rtkp failed {tag} {label}: {r.stderr[-300:]}")
    ref = np.loadtxt(os.path.join(D, ses["ref"]))
    t, d, q = read_pos(pos, ref)
    t0 = read_first_epoch(obs)
    t = t - t0
    return t, d, q, cnt, ref


def metrics(t, d, shift=None):
    if len(t) == 0: return {m: (None, None) for m in (5, 10, 20, "final")}, np.array([]), np.array([])
    dd = d - (shift if shift is not None else 0)
    h = np.hypot(dd[:, 0], dd[:, 1]); v = np.abs(dd[:, 2])
    out = {}
    for m in (5, 10, 20):
        i = np.searchsorted(t, m * 60)
        if i < len(t) and t[i] - m * 60 < 60:
            out[m] = (float(h[i]), float(v[i]))
        else:
            out[m] = (None, None)
    out["final"] = (float(h[-1]), float(v[-1]), float(t[-1]))
    return out, h, v


def plot(png: str) -> None:
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cases = [("ppp-static", 1000, "#1f77b4", "-", "static, code 3 m (primary)"),
             ("ppp-static", 3000, "#2ca02c", "-", "static, code 9 m"),
             ("ppp-static", 300, "#7f7f7f", "-", "static, code 0.9 m (RTKLIB default)"),
             ("ppp-kine", 1000, "#d62728", "--", "kinematic, code 3 m")]
    fig, ax = plt.subplots(2, 2, figsize=(12, 7), sharex=True)
    for j, tag in enumerate(SESSIONS):
        for mode, er, col, ls, lab in cases:
            a = np.loadtxt(os.path.join(OUT, f"{tag}_{mode}_r{er}_offsets.csv"), delimiter=",", skiprows=1)
            t = a[:, 0] / 60; h = np.hypot(a[:, 1], a[:, 2]); v = np.abs(a[:, 3])
            brk = np.where(np.diff(t) > 5 / 60)[0] + 1       # do not join across gaps (no solution)
            t = np.insert(t, brk, np.nan); h = np.insert(h, brk, np.nan); v = np.insert(v, brk, np.nan)
            ax[0, j].plot(t, h, color=col, ls=ls, lw=1.1, label=lab); ax[1, j].plot(t, v, color=col, ls=ls, lw=1.1)
        for i, nm in enumerate(("Horizontal error (m)", "Vertical error |U| (m)")):
            ax[i, j].set_yscale("log"); ax[i, j].set_ylim(0.05, 300); ax[i, j].grid(alpha=.3, which="both")
            for m in (5, 10, 20): ax[i, j].axvline(m, color="k", lw=.6, ls=":")
            ax[i, j].axhline(1, color="k", lw=.6, alpha=.4); ax[i, j].set_ylabel(nm)
        ax[0, j].set_title(f"{tag[1:5]}-{tag[5:7]}-{tag[7:9]} : float PPP GPS L1/L2, CODE rapid")
        ax[1, j].set_xlabel("time since first observation (min)")
    ax[0, 0].legend(fontsize=8, loc="upper right")
    fig.suptitle("Offline PPP convergence vs pos_xyz.txt (offsets only; gaps = epochs without solution)")
    fig.tight_layout(); fig.savefig(png, dpi=130)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plot", action="store_true", help="only redraw the PNG from the CSVs")
    ap.add_argument("--only"); ap.add_argument("--keep-pos", action="store_true")
    a = ap.parse_args()
    if a.plot:
        plot(os.path.join(OUT, "ppp_convergence.png")); return 0
    scratch = tempfile.mkdtemp(prefix="ppp_")
    res = {}
    try:
        for tag, ses in SESSIONS.items():
            if a.only and a.only != tag: continue
            osb = read_osb(os.path.join(PRODUCTS, f"COD0OPSRAP_2026{ses['doy']}0000_01D_01D_OSB.BIA"))
            for mode in ("ppp-static", "ppp-kine"):
                for er in (300, 1000, 3000):
                    t, d, q, cnt, ref = run_case(tag, mode, er, scratch, ses, osb)
                    yr = 2026.0 + (ses["doy"] - 0.5) / 365.0
                    sh = plate_shift_enu(ref, yr)
                    m_raw, _, _ = metrics(t, d)
                    m_plate, _, _ = metrics(t, d, sh)
                    key = f"{tag}|{mode}|r{er}"
                    res[key] = dict(raw=m_raw, plate=m_plate, plate_shift_en=[float(sh[0]), float(sh[1]), float(sh[2])],
                                    n=len(t), osb=cnt)
                    np.savetxt(os.path.join(OUT, f"{tag}_{mode}_r{er}_offsets.csv"),
                               np.column_stack([t, d, q]), delimiter=",", fmt="%.3f",
                               header="t_s_since_first_obs,dE_m,dN_m,dU_m,Q (offsets to pos_xyz.txt)", comments="")
                    print(key, "n=", len(t), "final H/V raw=", m_raw["final"][:2], flush=True)
            # controls on the better-known static case
            for lab, kw in (("noOSB", dict(use_osb=False)), ("c2sShift30m", dict(c2s_shift=30.0)),
                            ("el10", dict(el=10)), ("el25", dict(el=25))):
                t, d, q, cnt, ref = run_case(tag, "ppp-static", 1000, scratch, ses, osb, label="static_" + lab, **kw)
                m_raw, _, _ = metrics(t, d)
                res[f"{tag}|ctrl-{lab}"] = dict(raw=m_raw, n=len(t))
                np.savetxt(os.path.join(OUT, f"{tag}_ctrl_{lab}_offsets.csv"), np.column_stack([t, d, q]),
                           delimiter=",", fmt="%.3f", header="t_s_since_first_obs,dE_m,dN_m,dU_m,Q", comments="")
                print(tag, lab, "final H/V raw=", m_raw["final"][:2], flush=True)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    json.dump(res, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
    plot(os.path.join(OUT, "ppp_convergence.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
