#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Apport de l'antenne sur CH1 (L1) : AGC coupé, gain PGA fixe, puissance estimée par P(|x|=3).
Même méthode que experiments/261018_sweep_ch2 (lo_sweep.py), mais LO fixe sur L1.

    python3 apport_antenne_ch1.py avec      # antenne branchée sur CH1
    python3 apport_antenne_ch1.py sans      # antenne débranchée (entrée CH1 ouverte)
    python3 apport_antenne_ch1.py compare   # apport = avec - sans

La conf gain fixe et les captures sont créées dans un dossier temporaire, supprimé après
chaque mesure ; seuls les résultats sont gardés (mesures_ch1.csv). À la fin, la carte est
remise sur la conf normale (AGC actif) par pocket_conf, registres seulement (pas d'EEPROM).
"""
import os
import re
import sys
import csv
import shutil
import tempfile
import time
import subprocess
import numpy as np
from scipy.special import erfcinv

# ---- paramètres -----------------------------------------------------------
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
PSDR_BIN = os.path.join(ROOT, "third_party/PocketSDR-master/PocketSDR/bin")
BASE_CONF = os.path.join(ROOT, "software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf")
GAINS = list(range(0, 64, 2))    # GAININ balayés (0-63)
T_SEC = 0.4                      # durée de chaque capture (s)
P_MIN, P_MAX = 0.02, 0.45        # plage où P(|x|=3) donne une puissance fiable
CSV_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mesures_ch1.csv")


def make_conf(gain):
    """Conf L1L2 avec CH1 en gain fixe (AGCMODE=2) ; CH2 inchangé."""
    out, sec = [], None
    for line in open(BASE_CONF):
        m = re.match(r"\[(CH\d)\]", line)
        if m:
            sec = m.group(1)
        k = line.split("=")[0].strip()
        if sec == "CH1" and k in ("AGCMODE", "GAININ"):
            line = f"{k:<16}= {2 if k == 'AGCMODE' else gain:>7}\n"
        out.append(line)
    return "".join(out)


def p3(path):
    x = np.fromfile(path, dtype=np.int8)
    x = x[len(x) // 4:]                       # ignore le début (PLL)
    return float(np.mean(np.abs(x) == 3))


def power_db(p):
    """Écart-type relatif au seuil, en dB : sigma/T = 1 / (sqrt(2) erfcinv(p))."""
    if not P_MIN < p < P_MAX:
        return float("nan")
    return 20 * np.log10(1.0 / (np.sqrt(2) * erfcinv(p)))


def capture_p3(conf, tmp, tries=3):
    """Capture courte puis P(|x|=3) sur CH1 ; réessaie si l'USB décroche. NaN si échec."""
    files = [os.path.join(tmp, f"ch{i}.bin") for i in (1, 2)]
    for _ in range(tries):
        try:
            subprocess.run([os.path.join(PSDR_BIN, "pocket_dump"), "-t", str(T_SEC), "-q",
                            "-c", conf] + files,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        except subprocess.TimeoutExpired:
            pass
        ok = os.path.exists(files[0]) and os.path.getsize(files[0]) > 0
        p = p3(files[0]) if ok else float("nan")
        for f in files:
            if os.path.exists(f):
                os.remove(f)                   # capture supprimée tout de suite
        if ok:
            return p
        time.sleep(2)                          # laisse la carte se ré-énumérer
    return float("nan")


def restore():
    """Remet la conf normale (AGC actif) et vérifie par relecture."""
    for _ in range(3):
        subprocess.run([os.path.join(PSDR_BIN, "pocket_conf"), BASE_CONF],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        out = subprocess.run([os.path.join(PSDR_BIN, "pocket_conf")], capture_output=True,
                             text=True, timeout=20).stdout
        m = re.search(r"^AGCMODE\s*=\s*(\d+)", out, re.M)
        if m and m.group(1) == "0":
            print("carte remise sur pocket_board_L1L2_24MHz.conf (AGC actif, vérifié)")
            return
        time.sleep(2)
    print("ATTENTION : remise en AGC non vérifiée, relancer pocket_conf "
          "software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf")


def measure(state):
    tmp = tempfile.mkdtemp()
    rows = []
    try:
        for g in GAINS:
            conf = os.path.join(tmp, "gain_fixe.conf")
            open(conf, "w").write(make_conf(g))
            p = capture_p3(conf, tmp)
            db = power_db(p)
            rows.append((state, g, p, db))
            print(f"{state:5s} GAININ={g:2d}  P(|x|=3)={100*p:5.1f} %  puissance={db:+6.2f} dB")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)  # conf gain fixe supprimée
        restore()
        old = [r for r in load() if r[0] != state]
        with open(CSV_OUT, "w", newline="") as fh:   # écrit même si la mesure a été interrompue
            w = csv.writer(fh)
            w.writerow(["etat", "gainin", "p3", "puissance_db"])
            w.writerows(old + rows)


def load():
    if not os.path.exists(CSV_OUT):
        return []
    with open(CSV_OUT) as fh:
        return [(r["etat"], int(r["gainin"]), float(r["p3"]), float(r["puissance_db"]))
                for r in csv.DictReader(fh)]


def fit(rows, state):
    """Droite puissance = a*GAININ + b sur les points valides ; renvoie (a, b, n)."""
    pts = [(g, db) for s, g, p, db in rows if s == state and np.isfinite(db)]
    if len(pts) < 2:
        return None
    g, db = np.array(pts).T
    a, b = np.polyfit(g, db, 1)
    return a, b, len(pts)


def compare():
    rows = load()
    fa, fs = fit(rows, "avec"), fit(rows, "sans")
    if not fa or not fs:
        sys.exit("il faut au moins 2 points valides 'avec' et 'sans' (relancer les mesures)")
    print(f"avec : {fa[0]:.2f} dB/pas sur {fa[2]} points ; sans : {fs[0]:.2f} dB/pas sur {fs[2]} points")
    common = sorted({g for s, g, p, db in rows if np.isfinite(db)})
    gref = int(np.median(common))
    d = (fa[0] * gref + fa[1]) - (fs[0] * gref + fs[1])
    print(f"apport de l'antenne sur CH1 (L1, bande 4,2 MHz) à GAININ={gref} : {d:+.1f} dB")
    both = {g for s, g, p, db in rows if s == "avec" and np.isfinite(db)} & \
           {g for s, g, p, db in rows if s == "sans" and np.isfinite(db)}
    for g in sorted(both):
        a = [db for s, gg, p, db in rows if s == "avec" and gg == g][0]
        b = [db for s, gg, p, db in rows if s == "sans" and gg == g][0]
        print(f"  mesure directe GAININ={g:2d} : {a - b:+.1f} dB")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("avec", "sans", "compare"):
        sys.exit(__doc__)
    compare() if sys.argv[1] == "compare" else measure(sys.argv[1])
