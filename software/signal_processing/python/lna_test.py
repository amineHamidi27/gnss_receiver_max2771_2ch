#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Test LNA actif / LNA coupé / mixer coupé sur un canal MAX2771, gain PGA fixe.
Un LNA qui fonctionne fait monter nettement la puissance quand on l'active.

Usage :
  python3 lna_test.py --ch 2                 # CH2 (LNA bande basse) à 1227,6 et 1300,8 MHz
  python3 lna_test.py --ch 1 --gain 30       # CH1 (LNA bande haute) à 1575,6 MHz
"""
import argparse
import os
import subprocess
import tempfile

import lo_sweep as L


def measure(ch, f, lna, mix, gain, tmp):
    ndiv, rdiv, flo = L.lo_regs(f, rdiv=20)
    ov = {"NDIV": ndiv, "RDIV": rdiv, "FDIV": 0, "INT_PLL": 1, "LOBAND": 1 if flo < 1400 else 0,
          "LNAMODE": lna, "MIXERMODE": mix, "AGCMODE": 2, "GAININ": gain,
          "FBW": 2, "FCENX": 0, "FCEN": 0}
    conf = os.path.join(tmp, "lna.conf")
    open(conf, "w").write(L.make_conf(L.BASE_CONF, ch, ov))
    files = [os.path.join(tmp, f"ch{i}.bin") for i in (1, 2)]
    subprocess.run([L.DUMP, "-t", "0.5", "-q", "-c", conf] + files,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    if os.path.getsize(files[ch - 1]) == 0:
        raise SystemExit("capture vide : recharger le firmware puis relancer")
    return flo, L.power_db(files[ch - 1])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ch", type=int, default=2)
    ap.add_argument("--gain", type=int, default=50)
    ap.add_argument("--freqs", type=float, nargs="+", default=None, help="MHz")
    a = ap.parse_args()

    band = 1 if a.ch == 2 else 0  # CH2 : entrée LNA bande basse câblée ; CH1 : bande haute
    freqs = a.freqs or ([1227.6, 1300.8] if a.ch == 2 else [1575.6])
    tmp = tempfile.mkdtemp()
    def fmt(r):
        p, db = r
        if p >= 0.495:
            return f"{100 * p:5.1f} % SATURÉ  "
        if p <= 0.005:
            return f"{100 * p:5.1f} % plancher"
        return f"{100 * p:5.1f} % {db:+6.2f} dB"
    for f in freqs:
        flo, on = measure(a.ch, f, band, band, a.gain, tmp)
        _, off = measure(a.ch, f, 2, band, a.gain, tmp)
        _, mixoff = measure(a.ch, f, band, 2, a.gain, tmp)
        print(f"CH{a.ch} gain {a.gain} F_LO={flo:7.1f}  LNA on {fmt(on)} | LNA off {fmt(off)} | mixer off {fmt(mixoff)}")
    print("Lecture : LNA on nettement > LNA off (ou SATURÉ) = LNA OK ; LNA on = LNA off = rien ne passe par le LNA")


if __name__ == "__main__":
    main()
