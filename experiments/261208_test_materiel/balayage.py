#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""Plage de fréquence de chaque voie : LO balayé de 1100 à 1700 MHz, au-delà des plages de la fiche
technique (LOBAND 1 : 1160-1290 MHz, LOBAND 0 : 1525-1610 MHz, MAX2771.pdf « LO Frequency Range »).

À chaque point : AGC coupé (AGCMODE 2, gain fixe GAININ), filtre 4,2 MHz, PLL integer-N avec
RDIV 24 (comparaison 1 MHz, F_LO = NDIV MHz), 0,3 s capturées puis supprimées.
- puissance de bruit par P(|x|=3) (exploitée entre 0,5 et 70 %) : réponse antenne + LNA + mélangeur + filtre ;
- verrouillage de la PLL : quand une harmonique du TCXO (n x 24 MHz) tombe dans la bande, elle doit
  être à la fréquence EXACTE F_LO - n x 24 MHz ; on ajoute exprès des points F_LO = n x 24 + 1 MHz.
  Une PLL déverrouillée (VCO en butée) déplace ou étale la raie.
CH1 : LNA bande haute (J1 -> LNAIN_HI) ; CH2 : LNA bande basse (J4 -> LNAIN_LO, seule entrée câblée).

    python3 balayage.py LABEL GAINS [CH...]     ex. python3 balayage.py avec 15,30,45 1 2
écrit balayage_LABEL.csv ; la carte est remise sur la conf de l'appli à la fin (registres seulement).
"""
import os
import sys
import tempfile
import subprocess
import time

import numpy as np

from commun import BIN, CONF, FS, HERE, write_conf, dump, p3, power_db

T_SEC = 0.3
LNA = {1: 0, 2: 1}                       # LNAMODE / MIXERMODE forcés par voie


def points():
    """(LOBAND, F_LO MHz) : pas de 10 MHz + points de contrôle de verrouillage n x 24 + 1 MHz."""
    pts = set()
    for f in range(1100, 1401, 10):
        pts.add((1, f))
    for f in range(1400, 1701, 10):
        pts.add((0, f))
    for n in range(46, 71):
        f = 24 * n + 1
        pts.add((1 if f < 1400 else 0, f))
    return sorted(pts, key=lambda t: t[1])


def raie_tcxo(z, lo_hz):
    """SNR (dB) et écart (Hz) de l'harmonique du TCXO attendue dans ±2,5 MHz ; (nan, nan) si aucune."""
    best = (float("nan"), float("nan"))
    for n in range(40, 80):
        f = ((lo_hz - n * FS) + FS / 2) % FS - FS / 2
        if abs(f) > 2.5e6:
            continue
        t = np.arange(z.size) / FS
        bb = z * np.exp(-2j * np.pi * f * t).astype(np.complex64)
        dec = bb[: z.size // 1000 * 1000].reshape(-1, 1000).mean(axis=1)     # 24 kHz
        sp = np.abs(np.fft.fftshift(np.fft.fft(dec))) ** 2
        ff = np.fft.fftshift(np.fft.fftfreq(dec.size, 1000 / FS))
        near = np.abs(ff) < 200                                              # ±200 Hz autour de l'exact
        k = np.argmax(np.where(near, sp, 0))
        snr = 10 * np.log10(sp[k] / np.median(sp))
        if not snr <= best[0]:
            best = (snr, ff[k])
    return best


def main():
    label, gains = sys.argv[1], [int(g) for g in sys.argv[2].split(",")]
    chans = [int(c) for c in sys.argv[3:]] or [1, 2]
    out = os.path.join(HERE, f"balayage_{label}.csv")
    pts = points()
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp, open(out, "w") as fo:
        fo.write("label,ch,loband,lna,f_lo_MHz,gain,p3,power_dB,tcxo_snr_dB,tcxo_ecart_Hz\n")
        conf = os.path.join(tmp, "b.conf")
        files = [os.path.join(tmp, "c1.bin"), os.path.join(tmp, "c2.bin")]
        k = 0
        for ch in chans:
            for gain in gains:
                for loband, mhz in pts:
                    ov = {"NDIV": mhz, "RDIV": 24, "FDIV": 0, "INT_PLL": 1, "LOBAND": loband,
                          "LNAMODE": LNA[ch], "MIXERMODE": LNA[ch], "AGCMODE": 2, "GAININ": gain,
                          "FBW": 2, "FCENX": 0, "FCEN": 0}
                    write_conf(CONF, conf, {f"CH{ch}": ov})
                    ok = dump(conf, files, T_SEC)
                    if ok:
                        raw = np.fromfile(files[ch - 1], dtype=np.int8)[int(0.1 * FS) * 2:]
                        p = p3(raw)
                        z = raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)
                        snr, ec = raie_tcxo(z[: int(0.2 * FS)], mhz * 1e6)
                    else:
                        p, snr, ec = float("nan"), float("nan"), float("nan")
                    for f in files:
                        if os.path.exists(f):
                            os.remove(f)
                    fo.write(f"{label},{ch},{loband},{LNA[ch]},{mhz},{gain},{p:.5f},{power_db(p):.3f},{snr:.1f},{ec:.1f}\n")
                    fo.flush()
                    k += 1
                    print(f"[{k}/{len(pts) * len(gains) * len(chans)} {time.time() - t0:5.0f} s] CH{ch} G{gain} "
                          f"LOBAND {loband} {mhz} MHz  P3 {100 * p:5.1f} %  {power_db(p):+6.2f} dB  raie TCXO {snr:5.1f} dB {ec:+6.1f} Hz",
                          flush=True)
    # remise sur la conf normale de l'appli (registres seulement, pas d'EEPROM)
    subprocess.run([os.path.join(BIN, "pocket_conf"), CONF], capture_output=True)
    print(f"écrit {out}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main()
