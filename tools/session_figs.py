"""Figures et statistiques d'une session EliseSDR (RTK + position simple), pour le rapport.

Entrées (dans DOSSIER) : rover.rtcm3 (copie du .rtcm3 de l'appli), base.rtcm3 (tools/enregistre_base.sh),
l'appli .log et ses .pos RTK (donnés par --log et --pos). La référence est soit un fichier "x y z" (--ref),
soit calculée ici (--ref auto) par rnx2rtkp en statique L1 GPS+GAL+BDS fix-and-hold sur la fenêtre de la base :
elle n'est valable que si l'antenne n'a pas bougé. Seuls des écarts à la référence sont tracés (pas de coordonnées).

usage:
  python3 -I tools/session_figs.py DOSSIER --log APP.log --pos APP.pos [APP2.pos ...] [--ref auto|FICHIER]
Sorties dans DOSSIER/figures/ : fig1_rtk_statut.png, fig2_rtk_erreur.png, fig3_spp_erreur.png,
fig4_skyplot.png, fig5_cn0.png, fig6_nsat.png, fig7_bruit_code.png, resume.md
"""
import sys, os, math, argparse, subprocess, shutil, datetime, collections
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from l2_ddfrac import parse_obs, C

A, F = 6378137.0, 1 / 298.257223563
E2 = F * (2 - F)
F1, F2 = 1575.42e6, 1227.60e6
K2 = 2.0 / ((F1 / F2) ** 2 - 1.0)
SYSCOL = {"G": "tab:blue", "E": "tab:green", "C": "tab:red", "R": "tab:purple", "J": "tab:orange"}
SYSNAME = {"G": "GPS", "E": "Galileo", "C": "BeiDou", "R": "GLONASS", "J": "QZSS"}


def ecef(lat, lon, h):
    p, l = math.radians(lat), math.radians(lon)
    n = A / math.sqrt(1 - E2 * math.sin(p) ** 2)
    return np.array([(n + h) * math.cos(p) * math.cos(l), (n + h) * math.cos(p) * math.sin(l),
                     (n * (1 - E2) + h) * math.sin(p)])


def enu_of(ref):
    lat, lon = math.atan2(ref[2], math.hypot(ref[0], ref[1])), math.atan2(ref[1], ref[0])
    R = np.array([[-math.sin(lon), math.cos(lon), 0],
                  [-math.sin(lat) * math.cos(lon), -math.sin(lat) * math.sin(lon), math.cos(lat)],
                  [math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)]])
    return lambda x: R @ (np.asarray(x) - ref)


def tsec(hms):
    h, m, s = hms.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def run(cmd, cwd):
    subprocess.run(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def to_rinex(d, name, tr):
    run(["convbin", "-os", "-od", "-v", "3.04", "-tr", tr, "-r", "rtcm3", "-o", name + ".obs", "-n", name + ".nav",
         name + ".rtcm3"], d)


def first_epoch(obs):
    for l in open(obs):
        if l.startswith(">"):
            p = l.split()
            return f"{p[1]}/{p[2]}/{p[3]} {p[4]}:{p[5]}:{float(p[6]):02.0f}"
    return None


def reference(d, mode):
    if mode != "auto":
        return np.array([float(v) for v in open(mode).read().split()[:3]]), f"fichier {mode}"
    for f in ("ref_statique_L1.conf", "elise.atx"):
        shutil.copy(os.path.join(HERE, "ref_conf", f), d)
    run(["rnx2rtkp", "-k", "ref_statique_L1.conf", "-o", "ref.pos", "rover.obs", "base.obs", "rover.nav", "base.nav"], d)
    rows = [l.split() for l in open(os.path.join(d, "ref.pos")) if not l.startswith("%")]
    fx = [r for r in rows if r[5] == "1"]
    if len(fx) < 30:
        sys.exit(f"référence auto impossible : {len(fx)} fix statiques seulement (antenne mobile ou session courte)")
    tail = fx[len(fx) // 3:]
    xyz = np.array([np.median([float(r[i]) for r in tail]) for i in (2, 3, 4)])
    disp = np.median([np.linalg.norm(np.array([float(r[i]) for i in (2, 3, 4)]) - xyz) for r in fx])
    with open(os.path.join(d, "pos_xyz.txt"), "w") as f:
        f.write("%.4f %.4f %.4f\n" % tuple(xyz))
    return xyz, f"rnx2rtkp statique L1, {len(fx)} fix / {len(rows)}, dispersion médiane {disp * 100:.1f} cm"


def read_pos(files, enu):
    out = []
    for fn in files:
        rows = [l.split() for l in open(fn) if not l.startswith("%")]
        t0 = tsec(rows[0][1]) if rows else 0
        first_fix = next((tsec(r[1]) - t0 for r in rows if r[5] == "1"), None)
        recs = [(tsec(r[1]), int(r[5]), int(r[6]), float(r[-1]),
                 enu(ecef(float(r[2]), float(r[3]), float(r[4])))) for r in rows]
        out.append((os.path.basename(fn), recs, first_fix))
    return out


def read_log(fn, enu):
    pos, sat = [], collections.defaultdict(list)
    for l in open(fn):
        if l.startswith("$POS"):
            p = l.split(",")
            pos.append((tsec(f"{p[5]}:{p[6]}:{p[7]}"), enu(ecef(float(p[8]), float(p[9]), float(p[10])))))
        elif l.startswith("$SAT"):
            p = l.split(",")
            sat[p[8]].append((tsec(f"{p[5]}:{p[6]}:{p[7]}"), int(p[10]), float(p[11]), float(p[12]), float(p[13])))
    return pos, sat


def code_noise(obs):
    _, R = parse_obs(obs)
    ser = collections.defaultdict(list)
    for t in sorted(R):
        for s, o in R[t].items():
            P1, L1, L2 = o.get("C1C"), o.get("L1C"), o.get("L2S") or o.get("L2X")
            if P1 and L1 and L2:
                ser[s].append((t, P1 - (1 + K2) * L1 * C / F1 + K2 * L2 * C / F2))
    res = {}
    for s, v in ser.items():
        t = np.array([x[0] for x in v]); m = np.array([x[1] for x in v])
        cut = np.where((np.diff(t) > 5) | (np.abs(np.diff(m)) > 10))[0] + 1
        fast, slow = [], []
        for a, b in zip(np.r_[0, cut], np.r_[cut, len(t)]):
            if b - a < 120:
                continue
            x = m[a:b] - m[a:b].mean()
            fast.append(np.std(np.diff(x)) / math.sqrt(2))
            slow.append(np.std(np.convolve(x, np.ones(60) / 60, mode="valid")))
        if fast:
            res[s] = (float(np.mean(fast)), float(np.mean(slow)))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir"); ap.add_argument("--log", required=True); ap.add_argument("--pos", nargs="+", required=True)
    ap.add_argument("--ref", default="auto")
    a = ap.parse_args()
    d = os.path.abspath(a.dir); fig = os.path.join(d, "figures"); os.makedirs(fig, exist_ok=True)
    for n in ("rover", "base"):
        if not os.path.exists(os.path.join(d, n + ".obs")):
            tmp = os.path.join(d, n + ".rtcm3")
            # approximate start time for RTCM week resolution: file modification day
            day = datetime.datetime.utcfromtimestamp(os.path.getmtime(tmp)).strftime("%Y/%m/%d 00:00:00")
            to_rinex(d, n, day)
    ref, refdesc = reference(d, a.ref)
    enu = enu_of(ref)
    sessions = read_pos(a.pos, enu)
    spp, sat = read_log(a.log, enu)
    lines = [f"# Résumé de session ({os.path.basename(d)})", "", f"Référence : {refdesc}", ""]

    # fig1 statut + fig2 erreur RTK
    f1, ax1 = plt.subplots(3, 1, figsize=(10, 7), sharex=True)
    f2, ax2 = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    lines += ["| fichier RTK | époques | fix | faux > 5 cm | faux > 10 cm | erreur médiane fix | 1er fix |",
              "|---|---|---|---|---|---|---|"]
    t0 = min(r[1][0][0] for r in sessions if r[1])
    for name, recs, ff in sessions:
        if not recs:
            continue
        t = np.array([r[0] for r in recs]) - t0; q = np.array([r[1] for r in recs])
        e = np.array([r[4] for r in recs]); err = np.linalg.norm(e, axis=1); fx = q == 1
        ax1[0].scatter(t, q, s=4); ax1[1].plot(t, [r[3] for r in recs], lw=.8); ax1[2].plot(t, [r[2] for r in recs], lw=.8)
        for i, c in enumerate("ENU"):
            ax2[0].plot(t[~fx], e[~fx, i], ".", ms=2, color=["#f4a582", "#92c5de", "#c2a5cf"][i])
            ax2[0].plot(t[fx], e[fx, i], ".", ms=2, color=["#b2182b", "#2166ac", "#762a83"][i], label=c if name == sessions[0][0] else None)
            ax2[1].plot(t[fx], e[fx, i] * 100, ".", ms=2, color=["#b2182b", "#2166ac", "#762a83"][i])
        ef = err[fx]
        lines.append(f"| {name} | {len(recs)} | {fx.sum()} ({100 * fx.mean():.0f} %) | {(ef > .05).sum()} | {(ef > .10).sum()} | "
                     f"{(np.median(ef) * 100 if len(ef) else float('nan')):.1f} cm | {f'{ff:.0f} s' if ff is not None else '-'} |")
    ax1[0].set_yticks([1, 2, 5]); ax1[0].set_yticklabels(["fix", "float", "simple"]); ax1[0].set_ylabel("statut")
    ax1[1].axhline(3, color="k", ls="--", lw=.8); ax1[1].set_ylabel("ratio"); ax1[1].set_ylim(0, 20)
    ax1[2].set_ylabel("satellites"); ax1[2].set_xlabel("temps depuis le début (s)")
    f1.suptitle("RTK : statut, ratio, satellites"); f1.tight_layout(); f1.savefig(os.path.join(fig, "fig1_rtk_statut.png"), dpi=150)
    ax2[0].set_ylabel("écart (m)"); ax2[0].set_ylim(-1, 1); ax2[0].legend(markerscale=4)
    ax2[0].set_title("Écart à la référence (foncé = fix, clair = float)")
    ax2[1].set_ylabel("écart fix (cm)"); ax2[1].set_ylim(-10, 10); ax2[1].axhline(5, color="k", ls=":"); ax2[1].axhline(-5, color="k", ls=":")
    ax2[1].set_xlabel("temps depuis le début (s)"); f2.tight_layout(); f2.savefig(os.path.join(fig, "fig2_rtk_erreur.png"), dpi=150)

    # fig3 SPP
    if spp:
        tp = np.array([p[0] for p in spp]) - spp[0][0]; ep = np.array([p[1] for p in spp])
        h = np.hypot(ep[:, 0], ep[:, 1]); keep = tp > 120
        f3, ax3 = plt.subplots(figsize=(10, 4))
        for i, c in enumerate("ENU"):
            ax3.plot(tp, ep[:, i], lw=.7, label=c)
        ax3.set_ylim(-15, 15); ax3.set_ylabel("écart (m)"); ax3.set_xlabel("temps (s)"); ax3.legend()
        ax3.set_title("Position simple (sans RTK) : écart à la référence"); f3.tight_layout(); f3.savefig(os.path.join(fig, "fig3_spp_erreur.png"), dpi=150)
        hk, uk = h[keep], ep[keep, 2]
        jump = np.sqrt(np.mean(np.diff(ep[keep, 0]) ** 2)) if keep.sum() > 2 else float("nan")
        lines += ["", f"Position simple (après 120 s) : H RMS {np.sqrt(np.mean(hk ** 2)):.2f} m, H 95 % {np.percentile(hk, 95):.2f} m, "
                  f"V RMS {np.sqrt(np.mean(uk ** 2)):.2f} m, saut époque-époque (E) {jump:.2f} m"]

    # fig4 skyplot, fig5 C/N0, fig6 nb sats
    f4 = plt.figure(figsize=(6, 6)); ax4 = f4.add_subplot(projection="polar")
    ax4.set_theta_zero_location("N"); ax4.set_theta_direction(-1); ax4.set_rlim(90, 0)
    f5, ax5 = plt.subplots(figsize=(10, 4)); cnt = collections.Counter()
    tmin = min(v[0][0] for v in sat.values()) if sat else 0
    for s, v in sorted(sat.items()):
        az = np.radians([x[3] for x in v]); el = [x[4] for x in v]; cn = [x[2] for x in v]
        sc = ax4.scatter(az, el, c=cn, cmap="viridis", vmin=30, vmax=50, s=3)
        ax4.annotate(s, (az[-1], el[-1]), fontsize=7)
        ax5.plot([x[0] - tmin for x in v], cn, lw=.7, color=SYSCOL.get(s[0], "gray"))
        for x in v:
            if x[1]:
                cnt[(int(x[0]), s[0])] += 1
    if sat:
        f4.colorbar(sc, ax=ax4, label="C/N0 (dB-Hz)", shrink=.7)
    ax4.set_title("Ciel vu par l'antenne (élévation, azimut)"); f4.tight_layout(); f4.savefig(os.path.join(fig, "fig4_skyplot.png"), dpi=150)
    for k, c in SYSCOL.items():
        ax5.plot([], [], color=c, label=SYSNAME[k])
    ax5.set_ylabel("C/N0 (dB-Hz)"); ax5.set_xlabel("temps (s)"); ax5.legend(ncol=5, fontsize=8); ax5.set_title("C/N0 par satellite")
    f5.tight_layout(); f5.savefig(os.path.join(fig, "fig5_cn0.png"), dpi=150)
    f6, ax6 = plt.subplots(figsize=(10, 3.5))
    ts = sorted({k[0] for k in cnt})
    bottom = np.zeros(len(ts))
    for k in SYSCOL:
        y = np.array([cnt[(t, k)] for t in ts])
        if y.any():
            ax6.fill_between(np.array(ts) - tmin, bottom, bottom + y, step="mid", color=SYSCOL[k], alpha=.7, label=SYSNAME[k])
            bottom = bottom + y
    ax6.set_ylabel("satellites utilisés"); ax6.set_xlabel("temps (s)"); ax6.legend(fontsize=8, ncol=5)
    f6.tight_layout(); f6.savefig(os.path.join(fig, "fig6_nsat.png"), dpi=150)

    # fig7 code noise
    cnz = code_noise(os.path.join(d, "rover.obs"))
    if cnz:
        ss = sorted(cnz); x = np.arange(len(ss))
        f7, ax7 = plt.subplots(figsize=(8, 3.5))
        ax7.bar(x - .2, [cnz[s][0] for s in ss], .4, label="bruit rapide (récepteur)")
        ax7.bar(x + .2, [cnz[s][1] for s in ss], .4, label="partie lente (moyenne 60 s)")
        ax7.set_xticks(x); ax7.set_xticklabels(ss); ax7.set_ylabel("m"); ax7.legend(); ax7.set_title("Bruit du code GPS L1 (MP1)")
        f7.tight_layout(); f7.savefig(os.path.join(fig, "fig7_bruit_code.png"), dpi=150)
        lines += ["", "Bruit de code L1 (MP1), rapide / lent (m) : " + ", ".join(f"{s} {cnz[s][0]:.2f}/{cnz[s][1]:.2f}" for s in ss)]
    open(os.path.join(fig, "resume.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines)); print(f"\nfigures : {fig}")


if __name__ == "__main__":
    main()
