#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
iridium_detect.py - Detecte des signaux IRIDIUM dans une capture Pocket SDR.

Iridium downlink = 1616-1626.5 MHz, emis en BURSTS forts (LEO ~780 km) :
  - duplex  ~8.3 ms,  simplex/ring-alert ~20.3 ms, largeur ~35 kHz, QPSK.
Contrairement au GNSS (sous le bruit), les bursts Iridium sont VISIBLES
au-dessus du plancher -> on les detecte par spectrogramme + seuil.

Format capture : INT8X2 (I,Q int8 entrelaces), zero-IF autour de F_LO.
Traitement par blocs (captures longues sans saturer la RAM), plancher de bruit
estime par case de frequence (la reponse du front-end n'est pas plate).
Le spectre de la carte MAX2771 est inverse (une raie a F_LO + d sort a -d) :
corrige par defaut, --no-invert pour desactiver.

Usage :
  python3 iridium_detect.py iridium1.bin --fs 24 --flo 1621.25
  python3 iridium_detect.py iridium1.bin --dur 30 --thr 8 --png /tmp/iridium.png
"""
import argparse, os, sys
import numpy as np


def frames(path, fmt, N, nmax, block):
    """Spectres |FFT|^2 en dB (float32), bloc par bloc."""
    win = np.hanning(N).astype(np.float32)
    per = 2 if fmt == "INT8X2" else 1
    done = 0
    with open(path, "rb") as f:
        while done < nmax:
            n = min(block, nmax - done)
            raw = np.fromfile(f, np.int8, count=n * N * per).astype(np.float32)
            n = len(raw) // (N * per)
            if n == 0:
                return
            raw = raw[: n * N * per]
            if fmt == "INT8X2":
                x = (raw[0::2] - 1j * raw[1::2]).astype(np.complex64).reshape(n, N)   # I - jQ: the MAX2771 spectrum is mirrored: Pocket SDR reads INT8X2 files as I - jQ (sdr_rcv.c, 'Q-inverted')
                S = np.fft.fftshift(np.fft.fft(x * win, axis=1), axes=1)
            else:
                S = np.fft.rfft(raw.reshape(n, N) * win, axis=1)[:, : N // 2]
            yield (10 * np.log10(np.abs(S) ** 2 + 1e-12)).astype(np.float32)
            done += n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--fs",  type=float, default=24.0, help="freq echant. MHz")
    ap.add_argument("--flo", type=float, default=1621.25, help="F_LO MHz")
    ap.add_argument("--fmt", default="INT8X2", choices=["INT8X2", "INT8"],
                    help="INT8X2=IQ complexe (zero-IF) ; INT8=reel (I-seul)")
    ap.add_argument("--dur", type=float, default=10.0, help="duree analysee (s)")
    ap.add_argument("--nfft", type=int, default=4096)
    ap.add_argument("--thr", type=float, default=8.0, help="seuil burst dB au-dessus du plancher local")
    ap.add_argument("--no-invert", action="store_true", help="ne pas corriger l'inversion du spectre")
    ap.add_argument("--png", default="/tmp/iridium_spec.png")
    a = ap.parse_args()

    fs, N = a.fs * 1e6, a.nfft
    nmax = int(a.dur * fs) // N
    t_res = N / fs
    if a.fmt == "INT8X2":
        rel = np.linspace(-0.5, 0.5, N, endpoint=False) * a.fs
        if not a.no_invert:
            rel = -rel
    else:
        rel = np.linspace(0, 0.5, N // 2, endpoint=False) * a.fs
    f_axis = rel + a.flo
    iri = (f_axis >= 1616.0) & (f_axis <= 1626.5)
    if not iri.any():
        print("  ! la bande Iridium n'est pas dans la capture (mauvais F_LO/fs)")
        sys.exit(1)
    fi = f_axis[iri]

    # passe 1 : plancher par case de frequence (mediane sur ~1 s)
    first = np.concatenate(list(frames(a.file, a.fmt, N, min(nmax, int(1.0 / t_res)), 2048)))
    floor_bin = np.median(first, axis=0)
    floor = float(np.median(floor_bin))

    # passe 2 : detection + spectrogramme decime
    peak, peak_f, rows = [], [], []
    dec = max(1, nmax // 1500)
    acc = []
    for P in frames(a.file, a.fmt, N, nmax, 2048):
        R = P - floor_bin
        Ri = R[:, iri]
        peak.append(Ri.max(axis=1))
        peak_f.append(fi[Ri.argmax(axis=1)])
        acc.append(R)
        cat = np.concatenate(acc)
        k = len(cat) // dec
        if k:
            rows.append(cat[: k * dec].reshape(k, dec, -1).max(axis=1))
            acc = [cat[k * dec:]]
    peak, peak_f = np.concatenate(peak), np.concatenate(peak_f)
    nfr = len(peak)

    print(f"### IRIDIUM DETECT {os.path.basename(a.file)} ###")
    print(f"  fs={a.fs} MHz  F_LO={a.flo} MHz  bande analysee {f_axis.min():.1f}..{f_axis.max():.1f} MHz"
          f"  (spectre {'non ' if a.no_invert else ''}inverse)")
    print(f"  {nfr} trames x {t_res*1e3:.2f} ms = {nfr*t_res:.2f} s analysees")
    print(f"  plancher median = {floor:.1f} dB, pente dans la bande Iridium = "
          f"{floor_bin[iri].max()-floor_bin[iri].min():.1f} dB   seuil = plancher local +{a.thr} dB")

    active = peak > a.thr
    bursts, i = [], 0
    while i < nfr:
        if active[i]:
            j = i
            while j < nfr and active[j]:
                j += 1
            seg = slice(i, j)
            bursts.append((i * t_res, (j - i) * t_res * 1e3, float(np.median(peak_f[seg])), float(peak[seg].max())))
            i = j
        else:
            i += 1

    iri_bursts = [b for b in bursts if 1.0 <= b[1] <= 100.0]
    print(f"\n  bursts detectes (bande Iridium) : {len(bursts)}  "
          f"dont duree plausible Iridium (1-100 ms) : {len(iri_bursts)}")
    print("   t(s)   duree(ms)   freq(MHz)   SNR(dB)")
    for t, d, cf, snr in iri_bursts[:20]:
        flag = "  <-- ring-alert?" if 1626.0 <= cf <= 1626.5 else ""
        print(f"   {t:6.3f}  {d:7.2f}   {cf:9.3f}   {snr:5.1f}{flag}")

    print("\n=== VERDICT ===")
    nspread = len({round(b[2], 1) for b in iri_bursts})
    if len(iri_bursts) >= 5 and nspread >= 2:
        print(f"  -> IRIDIUM PROBABLE : {len(iri_bursts)} bursts transitoires sur "
              f"{nspread} frequences de la bande 1616-1626.5 MHz.")
    elif iri_bursts:
        print(f"  -> Quelques bursts ({len(iri_bursts)}) : possible Iridium faible, "
              f"ou interferer. Augmenter --dur, verifier antenne/ciel.")
    else:
        print("  -> AUCUN burst : pas de signal Iridium detecte.")
        print("     Verifier : F_LO=1621.25 applique (firmware/-c), antenne L-band, vue ciel.")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        img = np.concatenate(rows) if rows else np.zeros((1, len(f_axis)))
        order = np.argsort(f_axis)
        plt.figure(figsize=(11, 6))
        plt.imshow(img[:, order], aspect="auto", extent=[f_axis.min(), f_axis.max(), nfr * t_res, 0],
                   vmin=0, vmax=max(a.thr * 2, 15), cmap="viridis")
        plt.axvline(1616.0, color="r", ls="--", lw=0.8); plt.axvline(1626.5, color="r", ls="--", lw=0.8)
        plt.colorbar(label="dB au-dessus du plancher local"); plt.xlabel("Frequence (MHz)"); plt.ylabel("Temps (s)")
        plt.title(f"Spectrogramme (max sur {dec} trames) - bursts Iridium entre lignes rouges")
        plt.tight_layout(); plt.savefig(a.png, dpi=110)
        print(f"\n  spectrogramme -> {a.png}")
    except Exception as e:
        print(f"  (png non genere: {e})")


if __name__ == "__main__":
    main()
