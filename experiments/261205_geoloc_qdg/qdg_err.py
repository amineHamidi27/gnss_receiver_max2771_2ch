#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Accuracy of the real-time Iridium fixes over a long session, from the app error log qdg_err_*.jsonl.

The app writes one line per solution (every 30 s): error of the QDG fix and of the two-step fix against the GNSS
fix, in km (north, east, horizontal). No position is in the file. The solution uses all the bursts since the
start, so each line is the error after span_s of integration.
Prints, for each method, the median / 68 % / 95 % / max of the horizontal error after --after minutes of
integration, the median north and east errors (bias, east-west ridge), the share of rejected / refined QDG.
Usage: qdg_err.py qdg_err_*.jsonl [--after 10] [--save PREFIX]
"""
import argparse
import json
import numpy as np


def load(path):
    rows = []
    with open(path, errors="replace") as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("wall_ms") is not None:
                rows.append(r)
    return rows


def col(rows, k):
    return np.array([np.nan if r.get(k) is None else float(r[k]) for r in rows])


def stats(name, e, dn, de):
    ok = np.isfinite(e)
    if not ok.any():
        print(f"  {name:9s} no fix with a GNSS reference")
        return
    e, dn, de = e[ok], dn[ok], de[ok]
    print(f"  {name:9s} {ok.sum():4d} fixes  median {np.median(e):6.2f} km  68 % {np.percentile(e, 68):6.2f}  "
          f"95 % {np.percentile(e, 95):6.2f}  max {e.max():6.2f} km   north {np.median(dn):+6.2f}  east {np.median(de):+6.2f} km")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--after", type=float, default=10.0, help="minutes of integration before the statistics")
    ap.add_argument("--save")
    a = ap.parse_args()
    rows = load(a.log)
    if not rows:
        raise SystemExit("empty log")
    t = (col(rows, "wall_ms") - rows[0]["wall_ms"]) / 60e3
    span = col(rows, "span_s") / 60
    gnss = np.array([r.get("gnss_stat") not in (None, 0) for r in rows])
    print(f"{len(rows)} solutions over {t[-1]:.0f} min, GNSS reference in {gnss.sum()}, "
          f"Iridium time in {sum(bool(r.get('iridium_time')) for r in rows)}")
    m = span >= a.after
    print(f"\nafter {a.after:.0f} min of integration ({m.sum()} solutions):")
    q = {k: col(rows, "qdg_" + k) for k in ("err_km", "dn_km", "de_km", "rejected_km")}
    s = {k: col(rows, "s2_" + k) for k in ("err_km", "dn_km", "de_km")}
    stats("QDG", q["err_km"][m], q["dn_km"][m], q["de_km"][m])
    stats("two-step", s["err_km"][m], s["dn_km"][m], s["de_km"][m])
    refined = np.array([r.get("qdg_refined") is True for r in rows])
    rej = np.isfinite(q["rejected_km"])
    print(f"  QDG global search rejected in {np.sum(rej & m)} / {m.sum()} (refined {np.sum(refined & m)})")
    dr = col(rows, "drift_pp_hz")
    if np.isfinite(dr).any():
        print(f"  TCXO drift correction active in {np.sum(np.isfinite(dr))} solutions, last change over the window {dr[np.isfinite(dr)][-1]:+.1f} Hz")
    print("\nerror against integration time (median over the solutions in each band):")
    for t0, t1 in ((1, 5), (5, 10), (10, 20), (20, 40), (40, 80), (80, 1e9)):
        k = (span >= t0) & (span < t1)
        if k.any():
            fq = q["err_km"][k]; fs = s["err_km"][k]
            mq = np.nanmedian(fq) if np.isfinite(fq).any() else np.nan
            ms = np.nanmedian(fs) if np.isfinite(fs).any() else np.nan
            print(f"  {t0:3.0f}-{min(t1, 999):3.0f} min  {k.sum():4d}  QDG {mq:6.2f} km   two-step {ms:6.2f} km")

    if a.save:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
        ax[0].semilogy(span, q["err_km"], ".", label="QDG")
        ax[0].semilogy(span, s["err_km"], ".", label="deux étapes")
        ax[0].set_xlabel("durée d'intégration (min)"); ax[0].set_ylabel("erreur horizontale (km)")
        ax[0].grid(True, which="both", alpha=0.3); ax[0].legend()
        ax[1].plot(q["de_km"][m], q["dn_km"][m], ".", label="QDG")
        ax[1].plot(s["de_km"][m], s["dn_km"][m], ".", label="deux étapes")
        ax[1].plot(0, 0, "k+", ms=14)
        ax[1].set_xlabel("erreur est (km)"); ax[1].set_ylabel("erreur nord (km)")
        ax[1].set_aspect("equal", "datalim"); ax[1].grid(True, alpha=0.3); ax[1].legend()
        ax[1].set_title(f"après {a.after:.0f} min d'intégration", fontsize=10)
        fig.suptitle("Géolocalisation Iridium temps réel : erreur face au GNSS")
        fig.tight_layout()
        fig.savefig(a.save + ".png", dpi=110)
        print(f"written {a.save}.png")


if __name__ == "__main__":
    main()
