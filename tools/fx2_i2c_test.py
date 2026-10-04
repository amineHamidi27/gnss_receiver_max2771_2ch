#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Test lecture / écriture de l'EEPROM I2C d'une carte FX2LP, avec le firmware de test
tools/fx2_i2c_test_fw (timeout et statut à chaque étape, pas de boucle infinie).

  python3 tools/fx2_i2c_test.py            # charge le firmware de test, scan, puis lecture/écriture
  python3 tools/fx2_i2c_test.py --fast     # idem à 400 kHz

La carte doit être en 04b4:8613 (FX2 vierge) ; le script charge le firmware en RAM.
"""
import argparse
import os
import subprocess
import sys
import time

import usb.core

FW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fx2_i2c_test_fw/build/i2c_test.ihx")
BERR, ACK, DONE, TMO = 0x04, 0x02, 0x01, 0xFE


def fmt(s):
    if s == TMO:
        return "TIMEOUT"
    fl = [n for n, m in (("BERR", BERR), ("ACK", ACK), ("DONE", DONE)) if s & m]
    return f"0x{s:02X} [{' '.join(fl) or '-'}]"


def ok(s):
    return s != TMO and s & ACK and not s & BERR


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mem", type=lambda x: int(x, 0), default=0x3FF0, help="adresse mémoire de test")
    ap.add_argument("--fast", action="store_true", help="I2C à 400 kHz")
    a = ap.parse_args()

    if usb.core.find(idVendor=0x04B4, idProduct=0x8613):
        subprocess.run(["cycfx2prog", f"prg:{FW}", "run"], capture_output=True)
    d = None
    for _ in range(40):                           # ré-énumération : jusqu'à 8 s
        d = usb.core.find(idVendor=0x04B4, idProduct=0x1004)
        if d is not None:
            break
        time.sleep(0.2)
    if d is None:
        sys.exit("firmware de test non démarré (débrancher/rebrancher la carte, elle doit être en 04b4:8613)")
    c = lambda req, val=0, idx=0, n=1: bytes(d.ctrl_transfer(0xC0, req, val, idx, n, timeout=5000))
    if a.fast:
        d.ctrl_transfer(0x40, 0xB5, 1, 0, None, timeout=1000)
    print(f"I2C à {'400' if a.fast else '100'} kHz, I2CS au départ : {fmt(c(0xB4)[0])}")

    sc = c(0xB1, n=8)
    found = [0x50 + i for i, s in enumerate(sc) if ok(s)]
    for i, s in enumerate(sc):
        print(f"  adresse 0x{0x50 + i:02X} : {'ACK  <-- EEPROM' if ok(s) else 'pas de réponse'}  ({fmt(s)})")
    if not found:
        print("==> AUCUNE EEPROM NE RÉPOND")
        return
    ad = found[0]

    def read(n=4):
        r = c(0xB2, a.mem, ad, n + 1)
        return r[0], r[1:]

    s, before = read()
    print(f"\nLECTURE 0x{ad:02X} @0x{a.mem:04X} : {before.hex() if len(before) == 4 else 'incomplète'}  (statut {fmt(s)})")
    if len(before) != 4:
        print("==> LA LECTURE NE FONCTIONNE PAS")
        return
    new = before[0] ^ 0xFF
    w = c(0xB3, a.mem, (new << 8) | ad, 6)
    print(f"ÉCRITURE 0x{new:02X} @0x{a.mem:04X} :")
    for name, s in zip(("adresse I2C", "adresse haute", "adresse basse", "donnée"), w[:4]):
        print(f"    {name:13s} : {fmt(s) if s else '(non atteint)'}")
    if w[4]:
        print(f"    fin du cycle d'écriture après {w[4]} ms")
    s, after = read()
    print(f"LECTURE après : {after.hex() if len(after) == 4 else 'incomplète'}  (statut {fmt(s)})")
    if len(after) == 4 and after[0] == new:
        print("\n==> LECTURE ET ÉCRITURE FONCTIONNENT")
        c(0xB3, a.mem, (before[0] << 8) | ad, 6)
        print(f"    valeur d'origine 0x{before[0]:02X} restaurée")
    else:
        print("\n==> L'ÉCRITURE NE FONCTIONNE PAS")


if __name__ == "__main__":
    main()
