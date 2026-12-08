# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""Fonctions communes de l'expérience 261208 (lecture de conf, captures, puissance 2 bits)."""
import os
import re
import subprocess

import numpy as np
from scipy.special import erfcinv

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
BIN = os.path.join(ROOT, "third_party/PocketSDR-master/PocketSDR/bin")
CONF = os.path.join(ROOT, "software/configs/pocketsdr/elise_L1E1B1_L2E5b_RDIV20_24MHz.conf")
HERE = os.path.dirname(os.path.abspath(__file__))
FS = 24e6                      # horloge ADC = f_TCXO (REFDIV = 3 : x1)
F_FX2 = 24.00795e6             # quartz du FX2 mesuré le 261205 (+330,6 ppm du TCXO)
P_MIN, P_MAX = 0.005, 0.70     # P(|x|=3) exploitable (sigma/T de -9 à +8 dB, ~17 dB par gain ; tools/ant_sweep.py : 5-85 %)


def read_conf(path):
    """{'CH1': {reg: int}, 'CH2': {...}} (commentaires ignorés)."""
    out, sec = {}, None
    for line in open(path):
        m = re.match(r"\s*\[(CH\d)\]", line)
        if m:
            sec = m.group(1)
            out[sec] = {}
            continue
        line = line.split("#")[0]
        if sec and "=" in line:
            k, v = (s.strip() for s in line.split("=", 1))
            if v:
                out[sec][k] = int(v)
    return out


def f_lo(regs):
    """F_LO (Hz) d'une section de conf : 24 MHz / RDIV x (NDIV + FDIV / 2^20)."""
    return FS / regs["RDIV"] * (regs["NDIV"] + regs.get("FDIV", 0) / 2 ** 20)


def write_conf(base, path, overrides):
    """Copie la conf base en remplaçant des registres : overrides = {'CH1': {reg: val}, ...}."""
    out, sec = [], None
    for line in open(base):
        m = re.match(r"\s*\[(CH\d)\]", line)
        if m:
            sec = m.group(1)
        k = line.split("=")[0].strip()
        if sec in overrides and k in overrides[sec]:
            line = f"{k:<16}= {overrides[sec][k]:>7}\n"
        out.append(line)
    open(path, "w").write("".join(out))


def dump(conf, files, tsec, tries=3):
    """pocket_dump -c conf (registres seulement, jamais l'EEPROM). Renvoie True si les fichiers sont pleins."""
    for _ in range(tries):
        try:
            subprocess.run([os.path.join(BIN, "pocket_dump"), "-t", str(tsec), "-q", "-c", conf] + files,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        except subprocess.TimeoutExpired:
            pass
        if all(os.path.exists(f) and os.path.getsize(f) > 0.5 * tsec * 2 * FS for f in files):
            return True
    return False


def p3(x):
    """Fraction d'échantillons à pleine échelle |x| = 3."""
    return float(np.mean(np.abs(x) == 3))


def power_db(p):
    """sigma / seuil en dB : P(|x|=3) = erfc(T / (sigma sqrt 2)). NaN hors de la plage fiable."""
    if not P_MIN < p < P_MAX:
        return float("nan")
    return 20 * np.log10(1.0 / (np.sqrt(2) * erfcinv(p)))


def load_iq(path, t0, dur):
    """Signal complexe I + jQ (INT8X2) de dur s à partir de t0 s."""
    n = int(dur * FS)
    raw = np.fromfile(path, dtype=np.int8, count=2 * n, offset=2 * int(t0 * FS))
    return raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)
