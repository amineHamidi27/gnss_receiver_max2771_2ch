#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Erreur de fréquence du TCXO par le Doppler des ring alerts Iridium (IRA).

Pour chaque IRA (position du satellite + fréquence mesurée par EliseSDR) :
    écart = f_mesurée - f_émise (1626,270833 MHz) - Doppler calculé
Le Doppler vient de la trajectoire du satellite (positions IRA horodatées, lissées par un polynôme),
vue depuis le récepteur. L'écart commun à tous les satellites est l'erreur d'horloge :
    biais b (Hz) -> erreur TCXO = -b / f (ppb)
Le retard entre la réception d'un burst et son envoi en UDP par l'appli (quelques secondes) est
estimé en même temps (l'écart vaut b - retard x dDoppler/dt).

Entrée : sortie UDP d'EliseSDR (page Iridium, bouton UDP), soit écoutée en direct (--listen 600),
soit un fichier JSONL déjà enregistré (une ligne IRA par message, avec "t_rx").

Usage :
  python3 tools/iridium_tcxo.py --listen 600 --save ira.jsonl --png iridium_tcxo.png
  python3 tools/iridium_tcxo.py ira.jsonl --png iridium_tcxo.png
"""

import argparse
import json
import math
import socket
import time

import numpy as np

C = 299792458.0
F0 = 1626.270833e6                      # canal ring alert
RX = (47.24, 6.02, 300.0)               # récepteur (lat, lon en degrés, hauteur en m), à adapter


def ecef(lat, lon, h):
    a, e2 = 6378137.0, 6.69437999014e-3
    la, lo = math.radians(lat), math.radians(lon)
    n = a / math.sqrt(1 - e2 * math.sin(la)**2)
    return np.array([(n + h) * math.cos(la) * math.cos(lo), (n + h) * math.cos(la) * math.sin(lo),
                     (n * (1 - e2) + h) * math.sin(la)])


def listen(seconds, save):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 15007)); s.settimeout(1.0)
    out, t0 = [], time.time()
    f = open(save, "w") if save else None
    print(f"écoute UDP 127.0.0.1:15007 pendant {seconds:.0f} s (activer UDP sur la page Iridium)...")
    while time.time() - t0 < seconds:
        try:
            d, _ = s.recvfrom(65535)
        except socket.timeout:
            continue
        try:
            m = json.loads(d.decode("utf-8", "replace"))
        except ValueError:
            continue
        if m.get("type") == "IRA":
            m["t_rx"] = time.time(); out.append(m)
            if f:
                f.write(json.dumps(m) + "\n"); f.flush()
    return out


def analyse(R, rx):
    rows, tracks = [], {}
    for sat in sorted(set(r["sat"] for r in R)):
        p = [r for r in R if r["sat"] == sat and r["alt"] > 500]          # positions du satellite (~800 km)
        if len(p) < 10:
            continue
        t = np.array([r["t_rx"] for r in p]); tt = t - t.mean()
        X = np.array([ecef(r["lat"], r["lon"], r["alt"] * 1e3) for r in p]); f = np.array([r["freq"] for r in p])
        keep = np.ones(len(t), bool)
        for _ in range(3):                                                  # trajectoire lissée, points aberrants retirés
            cf = [np.polyfit(tt[keep], X[keep, k], 3) for k in range(3)]
            Xf = np.array([np.polyval(c, tt) for c in cf]).T
            err = np.linalg.norm(X - Xf, axis=1); keep = err < max(5 * np.median(err[keep]), 3e3)
        V = np.array([np.polyval(np.polyder(c), tt) for c in cf]).T
        A = np.array([np.polyval(np.polyder(c, 2), tt) for c in cf]).T
        L = Xf - rx; rng = np.linalg.norm(L, axis=1); u = L / rng[:, None]
        rr = np.sum(V * u, 1); rra = np.sum(A * u, 1) + (np.sum(V * V, 1) - rr**2) / rng
        dop, ddop = -F0 * rr / C, -F0 * rra / C
        k = keep & (np.abs(f - F0 - dop) < 20e3)
        tracks[sat] = (t[k], f[k] - F0, dop[k])
        rows += [(sat, t[i], f[i] - F0 - dop[i], ddop[i]) for i in np.where(k)[0]]
    if not rows:
        raise SystemExit("pas assez de ring alerts avec position de satellite (il en faut >= 10 par satellite)")
    sat, t, res, dd = map(np.array, zip(*rows))
    M = np.c_[np.ones_like(dd), -dd]
    (b, tau), *_ = np.linalg.lstsq(M, res, rcond=None)
    e = res - M @ [b, tau]
    sb = math.sqrt(np.linalg.inv(M.T @ M)[0, 0] * np.var(e))
    return dict(sat=sat, t=t, res=res, dd=dd, b=b, tau=tau, sb=sb, e=e, tracks=tracks)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="JSONL déjà enregistré")
    ap.add_argument("--listen", type=float, default=0, help="écouter l'UDP d'EliseSDR pendant N s")
    ap.add_argument("--save", default=None, help="enregistrer les IRA reçus (JSONL)")
    ap.add_argument("--png", default=None, help="figure de sortie")
    a = ap.parse_args()
    if a.listen:
        R = listen(a.listen, a.save)
    elif a.file:
        R = [json.loads(l) for l in open(a.file) if l.strip()]
    else:
        raise SystemExit("donner un fichier JSONL ou --listen N")
    r = analyse(R, ecef(*RX))
    print(f"{len(R)} ring alerts, {len(r['res'])} utilisés, satellites {sorted(r['tracks'])}")
    print(f"biais commun : {r['b']:+.0f} Hz ± {r['sb']:.0f} Hz  (retard UDP estimé {r['tau']:.1f} s, résidu {r['e'].std():.0f} Hz rms)")
    for s in sorted(r["tracks"]):
        print(f"  satellite {s:2d} : {np.median(r['e'][r['sat'] == s]) + r['b']:+.0f} Hz")
    print(f"=> erreur TCXO restante ≈ {-r['b'] / F0 * 1e9:+.0f} ppb")

    if a.png:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(14, 5))
        t0 = min(r["t"])
        for s, (t, fm, dop) in r["tracks"].items():
            ax[0].plot((t - t0) / 60, fm / 1e3, ".", ms=4, label=f"sat {s} mesuré")
            ax[0].plot((t - t0) / 60, dop / 1e3, "-", lw=1, color="k")
        ax[0].set_xlabel("temps (min)"); ax[0].set_ylabel("f - 1626,270833 MHz (kHz)")
        ax[0].set_title("Doppler : mesure (points) et calcul (traits)"); ax[0].legend(fontsize=8); ax[0].grid(alpha=.3)
        corr = r["res"] + r["tau"] * r["dd"]                                # écart corrigé du retard UDP
        for s in sorted(r["tracks"]):
            k = r["sat"] == s
            ax[1].plot((r["t"][k] - t0) / 60, corr[k], ".", ms=4, label=f"sat {s}")
        ax[1].axhline(r["b"], color="r", lw=2, label=f"biais commun {r['b']:+.0f} ± {r['sb']:.0f} Hz")
        ax[1].axhline(0, color="k", lw=0.8)
        ax[1].set_ylim(-500, 500); ax[1].set_xlabel("temps (min)"); ax[1].set_ylabel("écart mesure - calcul (Hz)")
        ax[1].set_title(f"erreur TCXO ≈ {-r['b'] / F0 * 1e9:+.0f} ppb"); ax[1].legend(fontsize=8); ax[1].grid(alpha=.3)
        fig.tight_layout(); fig.savefig(a.png, dpi=110)
        print(f"figure : {a.png}")


if __name__ == "__main__":
    main()
