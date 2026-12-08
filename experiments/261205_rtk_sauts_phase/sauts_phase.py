#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
"""
Sauts de phase porteuse par satellite, sur UN récepteur (rover = notre carte, base = témoin).

Pour chaque signal, v_s(t) = L_s - géométrie_s / lambda (éphémérides diffusées). La dérivée seconde
de v_s retire l'horloge du satellite et l'atmosphère (lents) ; on retire ensuite la médiane sur les
satellites (horloge et LO du récepteur, communs). Ce qui reste au-delà de SEUIL = saut du canal.

    python3 sauts_phase.py <dossier rejeu> [base.obs base.nav]
Sorties : <dossier>/sauts.txt, <dossier>/sauts.png
"""
import os
import sys
import collections
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

C = 299792458.0
OMGE = 7.2921151467e-5
MU = {"G": 3.986005e14, "E": 3.986004418e14}
FREQ = {"1C": 1575.42e6, "1B": 1575.42e6, "1X": 1575.42e6, "2L": 1227.60e6, "2S": 1227.60e6,
        "2X": 1227.60e6, "7X": 1207.14e6}
SEUIL = 0.3                  # cycles, sur la dérivée seconde corrigée
SOW0 = 6 * 86400             # 2026-12-05 est un samedi


def rnx_obs(path):
    hdr, body = open(path).read().split("END OF HEADER")
    types = {}
    for l in hdr.splitlines():
        if "SYS / # / OBS TYPES" in l and l[0] != " ":
            types[l[0]] = l[7:58].split()
    out = collections.defaultdict(dict)          # out[(sys, code)][t][sat] = (P, L, S)
    t = None
    for l in body.splitlines():
        if l.startswith(">"):
            p = l[2:].split()
            t = int(p[3]) * 3600 + int(p[4]) * 60 + float(p[5])
            continue
        if t is None or l[:1] not in types:
            continue
        ty = types[l[0]]
        vals = {}
        for i, k in enumerate(ty):
            s = l[3 + 16 * i:3 + 16 * i + 14].strip()
            vals[k] = float(s) if s else None
        for k in ty:
            if k[0] == "L" and vals.get(k):
                code = k[1:]
                out[(l[0], code)].setdefault(round(t, 3), {})[l[:3]] = (
                    vals.get("C" + code), vals[k], vals.get("S" + code))
    return out


def rnx_nav(path):
    body = open(path).read().split("END OF HEADER")[1].splitlines()
    E = {}
    i = 0
    while i < len(body):
        l = body[i]
        if l[:1] in ("G", "E"):
            rec = [l[23:]] + [x[4:] for x in body[i + 1:i + 8]]
            nums = []
            for r in rec:
                r = r.replace("D", "E")
                for k in range(0, len(r.rstrip()), 19):
                    s = r[k:k + 19].strip()
                    if s:
                        nums.append(float(s))
            E.setdefault(l[:3], []).append(nums)
            i += 8
        else:
            i += 1
    return E


def satpos(e, t, mu):
    (af0, af1, af2, iode, crs, dn, m0, cuc, ecc, cus, sqa, toe, cic, om0, cis, i0, crc, w, omd,
     idot) = e[:20]
    tk = t - toe
    A = sqa ** 2
    M = m0 + (np.sqrt(mu / A ** 3) + dn) * tk
    Ek = M
    for _ in range(12):
        Ek = M + ecc * np.sin(Ek)
    v = np.arctan2(np.sqrt(1 - ecc ** 2) * np.sin(Ek), np.cos(Ek) - ecc)
    u = v + w
    u2 = 2 * u
    r = A * (1 - ecc * np.cos(Ek)) + crs * np.sin(u2) + crc * np.cos(u2)
    ii = i0 + cis * np.sin(u2) + cic * np.cos(u2) + idot * tk
    u = u + cus * np.sin(u2) + cuc * np.cos(u2)
    x, y = r * np.cos(u), r * np.sin(u)
    Om = om0 + (omd - OMGE) * tk - OMGE * toe
    return np.array([x * np.cos(Om) - y * np.cos(ii) * np.sin(Om),
                     x * np.sin(Om) + y * np.cos(ii) * np.cos(Om), y * np.sin(ii)])


def geom(nav, sat, t, rx):
    e = min(nav[sat], key=lambda e: abs(e[11] - t))
    tau = 0.075
    for _ in range(3):
        p = satpos(e, t - tau, MU[sat[0]])
        a = OMGE * tau
        p = np.array([p[0] * np.cos(a) + p[1] * np.sin(a), -p[0] * np.sin(a) + p[1] * np.cos(a), p[2]])
        rr = np.linalg.norm(p - rx)
        tau = rr / C
    return rr, p


def elev(p, rx):
    up = rx / np.linalg.norm(rx)
    d = p - rx
    return np.degrees(np.arcsin(np.dot(d, up) / np.linalg.norm(d)))


def approx_pos(obsfile):
    for l in open(obsfile):
        if "APPROX POSITION XYZ" in l:
            return np.array([float(x) for x in l.split()[:3]])


def analyse(obs, nav, rx, label):
    """Renvoie {signal: {sat: [(t, saut_cycles)]}} et un résumé texte."""
    res, txt = {}, []
    groups = collections.defaultdict(lambda: collections.defaultdict(dict))
    for (sy, code), data in sorted(obs.items()):       # GPS et Galileo ensemble par fréquence :
        if sy not in MU or code not in FREQ:            # même horloge, médiane plus robuste
            continue
        for t, d in data.items():
            for s, v in d.items():
                groups[FREQ[code]][t][s] = v
    for fr, data in sorted(groups.items(), reverse=True):
        sy, code = "GE", f"{fr/1e6:.2f}MHz"
        lam = C / fr
        ts = np.array(sorted(data))
        sats = sorted({s for t in ts for s in data[t] if s in nav})
        if len(sats) < 3:
            continue
        V = np.full((ts.size, len(sats)), np.nan)
        EL = np.full(len(sats), np.nan)
        for i, t in enumerate(ts):
            for j, s in enumerate(sats):
                if s in data[t]:
                    g, p = geom(nav, s, SOW0 + t, rx)
                    V[i, j] = data[t][s][1] - g / lam
                    if np.isnan(EL[j]):
                        EL[j] = elev(p, rx)
        dt = np.diff(ts)
        ok = (dt[:-1] == dt[1:])                         # dérivée seconde sur époques régulières
        D2 = V[2:] - 2 * V[1:-1] + V[:-2]
        D2[~ok] = np.nan
        com = np.nanmedian(D2, axis=1, keepdims=True)    # horloge / LO du récepteur
        R = D2 - com
        sig = {}
        txt.append(f"\n[{label}] {sy} {code}  ({len(ts)} époques, {len(sats)} satellites)")
        for j, s in enumerate(sats):
            r = R[:, j]
            good = np.isfinite(r)
            if good.sum() < 20:
                continue
            ev = []
            idx = np.where(np.abs(np.nan_to_num(r)) > SEUIL)[0]
            k = 0
            while k < idx.size:                           # un saut = paire (+x, -x) consécutive
                i = idx[k]
                ev.append((float(ts[i + 1] - ts[0]), float(np.round(r[i], 2))))
                k += 2 if (k + 1 < idx.size and idx[k + 1] == i + 1) else 1
            rms = np.nanstd(np.clip(r, -SEUIL, SEUIL))
            sn = np.nanmean([data[t][s][2] or np.nan for t in ts if s in data[t]])
            sig[s] = ev
            txt.append(f"  {s} él {EL[j]:4.0f}°  C/N0 {sn:4.1f}  bruit {rms:.3f} cyc  "
                       f"{len(ev):2d} sauts : " + " ".join(f"{t:.0f}s({x:+.2f})" for t, x in ev[:12]))
        res[f"{sy}{code}"] = (ts[0], sig)
    return res, txt


def main():
    d = sys.argv[1]
    base_obs = sys.argv[2] if len(sys.argv) > 2 else os.path.join(d, "../base.obs")
    base_nav = sys.argv[3] if len(sys.argv) > 3 else os.path.join(d, "../base.nav")
    nav = rnx_nav(base_nav)
    rx = approx_pos(os.path.join(d, "rov.obs"))
    bx = approx_pos(base_obs)
    r_rov, t1 = analyse(rnx_obs(os.path.join(d, "rov.obs")), nav, rx, "rover")
    r_bas, t2 = analyse(rnx_obs(base_obs), nav, bx, "base")
    out = "\n".join(t1 + t2)
    print(out)
    open(os.path.join(d, "sauts.txt"), "w").write(out + "\n")
    # instants communs : nombre de canaux qui sautent dans la même seconde (rover)
    allev = collections.Counter()
    for k, (t0, sig) in r_rov.items():
        for s, ev in sig.items():
            for t, x in ev:
                allev[round(t)] += 1
    multi = sorted((t, n) for t, n in allev.items() if n >= 2)
    msg = f"\ninstants où >= 2 canaux du rover sautent ensemble : {multi}"
    print(msg)
    open(os.path.join(d, "sauts.txt"), "a").write(msg + "\n")
    fig, ax = plt.subplots(figsize=(14, 6))
    y, labels = 0, []
    for name, res in (("rover", r_rov), ("base", r_bas)):
        for k, (t0, sig) in res.items():
            for s, ev in sorted(sig.items()):
                if ev:
                    ax.scatter([t for t, _ in ev], [y] * len(ev), s=[min(80, 60 * abs(x)) for _, x in ev],
                               c=["r" if abs(abs(x) - 0.5) < 0.2 else "k" for _, x in ev])
                labels.append(f"{name} {s} {k[1:]}")
                y += 1
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=6)
    for t, n in multi:
        ax.axvline(t, color="orange", lw=0.6, alpha=0.5)
    ax.set_xlabel("temps depuis la première époque (s)")
    ax.set_title("Sauts de phase par canal (rouge : ≈ ½ cycle ; orange : ≥ 2 canaux du rover ensemble)", fontsize=9)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(d, "sauts.png"), dpi=110)


if __name__ == "__main__":
    main()
