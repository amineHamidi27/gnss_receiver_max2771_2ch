#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Feasibility of two-antenna interferometry (PDOA) on the Iridium ring-alert bursts.

Both channels on Iridium (conf elise_IRIDIUM2_24MHz: same integer-N LO, same 24 MHz clock, the two samples
of one instant in the same RAW8 byte). For every strong CH1 burst (preamble frame of 2.56 ms found by
iri_bursts.py on CH1), on the same samples of CH2:
  - SNR of the tone on CH2, for both spectrum senses (CH2 sense never verified): the right sense has the tone
  - coherence |sum x1 conj(x2)| / sqrt(sum|x1|^2 sum|x2|^2) and phase difference dphi = arg(sum x1 conj(x2))
  - stability: dphi change between consecutive bursts of the same satellite (same FOA track, 4.32 s apart).
    The geometry moves dphi slowly (a few degrees per burst for a baseline of a few wavelengths); a large
    scatter means no usable phase (multipath, unstable LO phase between the two MAX2771).
Usage: pdoa_check.py QDG_DIR_CH1 QDG_DIR_CH2 OUT_PREFIX
  QDG_DIR_CH1 holds ra_P.npy, ra_meta.json, b_P.npz (iri_bursts.py) ; QDG_DIR_CH2 holds ra_P.npy, ra_M.npy
Writes OUT_PREFIX.png and OUT_PREFIX.csv (no position).
"""
import json
import sys
import numpy as np

W = 320            # 2.56 ms at 125 kS/s (iri_bursts.W)


def main():
    d1, d2, out = sys.argv[1:4]
    m = json.load(open(f"{d1}/ra_meta.json"))
    fs, t0 = m["fs"], m["t_start_unix"]
    x1 = np.load(f"{d1}/ra_P.npy", mmap_mode="r")
    x2 = {s: np.load(f"{d2}/ra_{s}.npy", mmap_mode="r") for s in "PM"}
    z = np.load(f"{d1}/b_P.npz")
    t, foa, pk = z["t"], z["foa"], 10 * np.log10(np.maximum(z["peak"], 1e-9))
    strong = np.where(pk > 20)[0]
    print(f"{len(t)} CH1 bursts, {len(strong)} above 20 dB")
    rows = []
    for i in strong:
        s0 = int(round((t[i] - t0) * fs - W / 2))
        if s0 < 0 or s0 + W > len(x1):
            continue
        a = np.asarray(x1[s0:s0 + W])
        n = np.arange(W)
        lo = np.exp(-2j * np.pi * foa[i] * n / fs)                 # tone to DC (FOA from the RA centre)
        res = [t[i] - t0, foa[i], pk[i]]
        for s in "PM":
            b = np.asarray(x2[s][s0:s0 + W])
            # SNR of the tone on CH2: |sum b lo|^2 against the same sum at +-5 kHz (noise)
            sig = abs(np.sum(b * lo)) ** 2
            nz = np.mean([abs(np.sum(b * lo * np.exp(-2j * np.pi * df * n / fs))) ** 2 for df in (-9e3, -6e3, 6e3, 9e3)])
            c = np.sum(a * np.conj(b))
            coh = abs(c) / np.sqrt(np.sum(abs(a) ** 2) * np.sum(abs(b) ** 2))
            res += [10 * np.log10(sig / max(nz, 1e-12)), coh, np.angle(c)]
        rows.append(res)
    if not rows:
        raise SystemExit("no strong burst: is the antenna on CH1 receiving Iridium?")
    R = np.array(rows)          # t, foa, pk1, snrP, cohP, dphiP, snrM, cohM, dphiM
    sP, sM = np.median(R[:, 3]), np.median(R[:, 6])
    S = "P" if sP >= sM else "M"
    o = 3 if S == "P" else 6
    print(f"CH2 tone SNR (median, tone vs neighbours): sense P {sP:.1f} dB, sense M {sM:.1f} dB -> CH2 sense {S}")
    coh, dphi = R[:, o + 1], R[:, o + 2]
    print(f"coherence CH1/CH2 on the preamble: median {np.median(coh):.2f} (1 = same signal, ~0 = noise)")
    # tracks: consecutive bursts 3.5..5.2 s apart with FOA within 400 Hz (same satellite)
    order = np.argsort(R[:, 0])
    tt, ff, ph = R[order, 0], R[order, 1], dphi[order]
    steps = []
    for k in range(len(tt)):
        for j in range(k + 1, len(tt)):
            dt = tt[j] - tt[k]
            if dt > 5.2:
                break
            if dt > 3.5 and abs(ff[j] - ff[k]) < 400:
                steps.append(np.angle(np.exp(1j * (ph[j] - ph[k]))))
    steps = np.array(steps)
    if len(steps):
        print(f"dphi change between consecutive bursts of one satellite: {len(steps)} pairs, "
              f"median |step| {np.degrees(np.median(abs(steps))):.1f} deg, "
              f"{100 * np.mean(abs(steps) < np.radians(30)):.0f} % below 30 deg")
    else:
        print("no pair of consecutive bursts of one satellite (too short / too few bursts)")
    np.savetxt(out + ".csv", R, delimiter=",", fmt="%.6g",
               header="t_s,foa_hz,peak1_db,snr2P_db,cohP,dphiP_rad,snr2M_db,cohM,dphiM_rad")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    sc = ax[0].scatter(R[:, 0], np.degrees(dphi), c=R[:, 1] / 1e3, s=10, cmap="viridis")
    ax[0].set_ylabel("phase CH1 − CH2 (°)"); ax[0].set_ylim(-180, 180); ax[0].grid(alpha=0.3)
    fig.colorbar(sc, ax=ax[0], label="FOA (kHz)")
    ax[1].plot(R[:, 0], coh, ".", ms=4); ax[1].set_ylabel("cohérence"); ax[1].set_ylim(0, 1)
    ax[1].set_xlabel("temps (s)"); ax[1].grid(alpha=0.3)
    ax[0].set_title(f"Iridium, 2 antennes : phase entre voies (CH2 sens {S})")
    fig.tight_layout(); fig.savefig(out + ".png", dpi=110)
    print(f"written {out}.png / .csv")


if __name__ == "__main__":
    main()
