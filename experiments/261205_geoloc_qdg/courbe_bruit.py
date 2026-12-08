#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Main curve: position error of QDG and two-step vs added noise (same recording, SNR lowered by att dB).

Usage: courbe_bruit.py STREAM.npy META.json TLE OUT_PREFIX [--ref lat,lon,h | --ref-npy f] [--att 0,3,6,...]
Writes OUT_PREFIX.csv and OUT_PREFIX.png (errors only, never coordinates).
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stream"); ap.add_argument("meta"); ap.add_argument("tle"); ap.add_argument("out")
    ap.add_argument("--ref"); ap.add_argument("--ref-npy"); ap.add_argument("--h")
    ap.add_argument("--att", default="0,4,8,10,12,14,16")
    a = ap.parse_args()
    refarg = ["--ref", a.ref] if a.ref else ["--ref-npy", a.ref_npy]
    if a.h:
        refarg += ["--h", a.h]
    rows = []
    for att in [float(v) for v in a.att.split(",")]:
        bz = f"{a.out}_att{att:g}.npz"
        b = subprocess.run([PY, os.path.join(HERE, "iri_bursts.py"), a.stream, a.meta, bz, "--att", str(att)],
                           capture_output=True, text=True, check=True).stdout
        s = subprocess.run([PY, os.path.join(HERE, "iri_solve.py"), bz, a.tle] + refarg,
                           capture_output=True, text=True, check=True).stdout
        # fair two-step: also with the lowest threshold (every detected burst, 10 dB)
        s10 = subprocess.run([PY, os.path.join(HERE, "iri_solve.py"), bz, a.tle, "--methods", "2s",
                              "--thr2", "10"] + refarg, capture_output=True, text=True, check=True).stdout
        m10 = re.search(r"2-step\s*:.*error\s+([\d.]+) km", s10)
        e10 = float(m10.group(1)) if m10 else None
        nb = int(re.search(r"^(\d+) bursts \((\d+) above", s, re.M).group(1))
        n2 = int(re.search(r"^(\d+) bursts \((\d+) above", s, re.M).group(2))
        e = {k: float(v) for k, v in re.findall(r"(QDG|2-step)\s*:.*error\s+([\d.]+) km", s)}
        q = {k: float(v) for k, v in re.findall(r"(QDG|2-step)\s*:.*quality\s+([\d.]+)", s)}
        rows.append((att, nb, n2, e.get("QDG"), e.get("2-step"), q.get("QDG"), q.get("2-step"), e10))
        print(f"att {att:4.0f} dB: {nb} bursts ({n2} for 2-step) | QDG {e.get('QDG')} km | 2-step {e.get('2-step')} km"
              f" | 2-step thr 10 dB {e10} km", flush=True)
        os.remove(bz)
    with open(a.out + ".csv", "w") as f:
        f.write("att_dB,bursts,bursts_2step,err_qdg_km,err_2step_km,quality_qdg,quality_2step,err_2step_thr10_km\n")
        for r in rows:
            f.write(",".join("" if v is None else f"{v}" for v in r) + "\n")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    att = [r[0] for r in rows]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.semilogy(att, [r[3] for r in rows], "o-", label="QDG (quasi-directe)")
    ax.semilogy(att, [r[4] for r in rows], "s--", label="2 étapes, salves > 13 dB")
    ax.semilogy(att, [r[7] for r in rows], "^:", label="2 étapes, toutes les salves (> 10 dB)")
    ax.set_xlabel("bruit ajouté (dB de SNR en moins)"); ax.set_ylabel("erreur horizontale (km)")
    ax.grid(True, which="both", alpha=0.3); ax.legend()
    ax.set_title("Localisation par les salves Iridium : sensibilité")
    fig.tight_layout(); fig.savefig(a.out + ".png", dpi=120)
    print(f"written {a.out}.csv / .png")


if __name__ == "__main__":
    main()
