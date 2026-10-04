#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Écrit un firmware (.ihx) dans l'EEPROM de démarrage du FX2LP au format C2, puis relit
pour vérifier. Passe par le firmware de test tools/fx2_i2c_test_fw (chargé en RAM),
quand fxload / Vend_Ax échoue (« mark EEPROM as unbootable: Resource temporarily unavailable »).

  python3 tools/fx2_eeprom_flash.py firmware/fx2lp_max2771/build/my_fw.ihx          # rapide (pages de 64 o, ~30 s)
  python3 tools/fx2_eeprom_flash.py --slow firmware/fx2lp_max2771/build/my_fw.ihx   # secours (~13 min)

Pré-requis : cavalier J6 en place (EEPROM à 0x51), carte en 04b4:8613.
Après écriture : débrancher/rebrancher, la carte doit démarrer seule en 04b4:1004.
Pour revenir à un FX2 vierge : python3 tools/fx2_eeprom_flash.py --erase
"""
import argparse
import os
import subprocess
import sys
import time

import usb.core

TEST_FW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fx2_i2c_test_fw/build/i2c_test.ihx")
EEPROM_ADDR = 0x51
SETTINGS_ADDR = 0x3F00          # zone utilisée par le firmware pour sauver les registres MAX2771


def read_ihx(path):
    mem = {}
    for line in open(path):
        line = line.strip()
        if not line.startswith(":"):
            continue
        n, addr, typ = int(line[1:3], 16), int(line[3:7], 16), int(line[7:9], 16)
        if typ == 0:
            for i in range(n):
                mem[addr + i] = int(line[9 + 2 * i:11 + 2 * i], 16)
    return mem


def c2_image(mem, vid=0x04B4, pid=0x1004, did=0x0000, config=0x40):
    """En-tête C2 + enregistrements (longueur ≤ 1023) + écriture finale de CPUCS = 0."""
    img = [0xC2, vid & 0xFF, vid >> 8, pid & 0xFF, pid >> 8, did & 0xFF, did >> 8, config]
    addrs = sorted(a for a in mem if a < 0x4000)
    seg = []
    for a in addrs + [None]:
        if seg and (a is None or a != seg[-1] + 1 or len(seg) == 1023):
            start = seg[0]
            img += [len(seg) >> 8, len(seg) & 0xFF, start >> 8, start & 0xFF] + [mem[x] for x in seg]
            seg = []
        if a is not None:
            seg.append(a)
    img += [0x80, 0x01, 0xE6, 0x00, 0x00]
    return bytes(img)


def open_test_fw():
    if usb.core.find(idVendor=0x04B4, idProduct=0x8613):
        subprocess.run(["cycfx2prog", f"prg:{TEST_FW}", "run"], capture_output=True)
    else:
        subprocess.run(["cycfx2prog", "-id=04b4.1004", f"prg:{TEST_FW}", "run"], capture_output=True)
    time.sleep(1)
    for _ in range(40):
        d = usb.core.find(idVendor=0x04B4, idProduct=0x1004)
        if d is not None:
            try:
                d.ctrl_transfer(0xC0, 0xB4, 0, 0, 1, timeout=1000)
                return d
            except usb.core.USBError:
                pass
        time.sleep(0.2)
    sys.exit("firmware de test non démarré : débrancher/rebrancher la carte (04b4:8613) et relancer")


def write_byte(d, mem, val):
    r = d.ctrl_transfer(0xC0, 0xB3, mem, (val << 8) | EEPROM_ADDR, 6, timeout=5000)
    return all(s != 0xFE and s & 0x02 and not s & 0x04 for s in r[:4])


def read_block(d, mem, n):
    r = bytes(d.ctrl_transfer(0xC0, 0xB2, mem, EEPROM_ADDR, n + 1, timeout=5000))
    return r[1:]


def write_page(d, mem, data):
    d.ctrl_transfer(0x40, 0xB6, mem, EEPROM_ADDR, bytes(data), timeout=5000)
    st = d.ctrl_transfer(0xC0, 0xB7, 0, 0, 6, timeout=5000)
    return all(x != 0xFE and x & 0x02 and not x & 0x04 for x in st[:4]) and st[5] == len(data)


def flash_pages(d, img):
    """Écriture par pages de 64 o (une requête USB par page), octet 0 en dernier."""
    t0 = time.time()
    if not write_byte(d, 0, 0xFF):
        sys.exit("échec d'écriture à l'adresse 0")
    a = 1
    while a < len(img):
        n = min(64 - (a % 64), len(img) - a)              # ne pas franchir une page de 64 o
        if not write_page(d, a, img[a:a + n]):
            sys.exit(f"échec d'écriture de la page à 0x{a:04X}")
        a += n
        if a // 64 % 16 == 0:
            print(f"  écriture {a}/{len(img)} octets ({time.time() - t0:.0f} s)", flush=True)
    print("  relecture et vérification...", flush=True)
    back = b"".join(read_block(d, i, min(32, len(img) - i)) for i in range(0, len(img), 32))
    bad = [i for i in range(1, len(img)) if back[i] != img[i]]
    if bad:
        sys.exit(f"VÉRIFICATION ÉCHOUÉE : {len(bad)} octets différents (premier à 0x{bad[0]:04X}) ; octet 0 laissé à 0xFF")
    if not write_byte(d, 0, 0xC2) or read_block(d, 0, 1)[0] != 0xC2:
        sys.exit("échec de l'écriture de l'en-tête C2")
    print(f"OK : {len(img)} octets écrits et vérifiés en {time.time() - t0:.0f} s")
    print("Débranche puis rebranche la carte (cavalier J6 en place) : elle doit apparaître en 04b4:1004.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ihx", nargs="?")
    ap.add_argument("--slow", action="store_true", help="via le firmware de test, octet par octet (~13 min)")
    ap.add_argument("--erase", action="store_true", help="efface l'octet 0 (carte de nouveau vierge au démarrage)")
    a = ap.parse_args()
    d = open_test_fw()
    if a.ihx and not a.slow and not a.erase:
        img = c2_image(read_ihx(a.ihx))
        if len(img) >= SETTINGS_ADDR:
            sys.exit(f"image C2 trop grande ({len(img)} o)")
        print(f"image C2 : {len(img)} octets (VID 04B4, PID 1004), écriture par pages de 64 o...")
        flash_pages(d, img)
        return

    if a.erase:
        ok = write_byte(d, 0, 0xFF)
        print("octet 0 effacé (0xFF) : la carte redémarrera en 04b4:8613" if ok else "ÉCHEC de l'effacement")
        return
    if not a.ihx:
        ap.error("fichier .ihx manquant")

    img = c2_image(read_ihx(a.ihx))
    if len(img) >= SETTINGS_ADDR:
        sys.exit(f"image C2 trop grande ({len(img)} o) : elle écraserait la zone des réglages à 0x{SETTINGS_ADDR:04X}")
    print(f"image C2 : {len(img)} octets (VID 04B4, PID 1004), écriture dans l'EEPROM 0x{EEPROM_ADDR:02X}...")

    # octet 0 en dernier : tant qu'il n'est pas C2, la carte reste démarrable en mode vierge
    t0 = time.time()
    if not write_byte(d, 0, 0xFF):
        sys.exit("échec d'écriture à l'adresse 0")
    for i in range(1, len(img)):
        if not write_byte(d, i, img[i]):
            sys.exit(f"échec d'écriture à l'adresse 0x{i:04X}")
        if i % 1000 == 0:
            print(f"  {i}/{len(img)} octets ({time.time() - t0:.0f} s)")
    back = b"".join(read_block(d, i, min(32, len(img) - i)) for i in range(0, len(img), 32))
    bad = [i for i in range(1, len(img)) if back[i] != img[i]]
    if bad:
        sys.exit(f"VÉRIFICATION ÉCHOUÉE : {len(bad)} octets différents (premier à 0x{bad[0]:04X}) ; octet 0 laissé à 0xFF")
    if not write_byte(d, 0, 0xC2) or read_block(d, 0, 1)[0] != 0xC2:
        sys.exit("échec de l'écriture de l'en-tête C2")
    print(f"OK : {len(img)} octets écrits et vérifiés en {time.time() - t0:.0f} s")
    print("Débranche puis rebranche la carte : elle doit apparaître directement en 04b4:1004.")


if __name__ == "__main__":
    main()
