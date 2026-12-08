#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""Compare les registres relus sur la carte (sortie de `pocket_conf` sans argument, relecture seule)
avec la conf demandée, registre par registre.

    python3 verif_regs.py CONF REGS_RELUS.txt
"""
import sys

from commun import read_conf, f_lo

conf, lu = read_conf(sys.argv[1]), read_conf(sys.argv[2])
n_ok = n_diff = 0
for ch in ("CH1", "CH2"):
    print(f"[{ch}] F_LO demandé {f_lo(conf[ch]) / 1e6:.6f} MHz, relu {f_lo(lu[ch]) / 1e6:.6f} MHz")
    for k, v in conf[ch].items():
        if k not in lu[ch]:
            print(f"   {k:<16} demandé {v:>6}   ABSENT de la relecture")
            n_diff += 1
        elif lu[ch][k] != v:
            print(f"   {k:<16} demandé {v:>6}   relu {lu[ch][k]:>6}   DIFFÉRENT")
            n_diff += 1
        else:
            n_ok += 1
print(f"{n_ok} registres identiques, {n_diff} différents")
sys.exit(1 if n_diff else 0)
