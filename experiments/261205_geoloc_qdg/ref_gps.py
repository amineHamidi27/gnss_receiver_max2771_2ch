#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Reference from the GPS L1 of CH2 (same TCXO, same file): position and exact start time.

From the $POS lines of pocket_trk (field 1 = receiver time since the start of the file, then the GPST
epoch): start of the file in UTC = GPST epoch - field 1 - leap seconds (18 s). The receiver clock
bias of Pocket SDR stays within +-10 ms (20 ms epoch steps), i.e. < 3 Hz of Iridium Doppler error.
Writes (private, next to the capture): ref_gps_llh.npy (mean lat, lon, h) and t_debut_gps_utc.txt.
Prints only the number of fixes, the spread and the PC clock offset, never coordinates.

Usage: ref_gps.py GPS_LOG CAPTURE_DIR
"""
import calendar
import os
import sys
import time
import numpy as np

LEAP = 18.0


def main():
    log, d = sys.argv[1], sys.argv[2]
    rows = []
    for line in open(log):
        if line.startswith("$POS"):
            v = line.strip().split(",")
            trcv = float(v[1])
            y, mo, da, hh, mi = (int(x) for x in v[2:7])
            ss = float(v[7])
            gpst = calendar.timegm((y, mo, da, hh, mi, 0, 0, 0, 0)) + ss
            rows.append((trcv, gpst, float(v[8]), float(v[9]), float(v[10])))
    if not rows:
        raise SystemExit(f"no $POS line in {log}: no GPS fix on CH2")
    r = np.array(rows)
    t0 = np.median(r[:, 1] - r[:, 0]) - LEAP
    lat, lon, h = np.median(r[:, 2]), np.median(r[:, 3]), np.median(r[:, 4])
    k = np.radians(1.0) * 6371e3
    sd = np.hypot(np.std((r[:, 2] - lat) * k), np.std((r[:, 3] - lon) * k * np.cos(np.radians(lat))))
    np.save(os.path.join(d, "ref_gps_llh.npy"), np.array([lat, lon, h]))
    st = time.gmtime(t0)
    with open(os.path.join(d, "t_debut_gps_utc.txt"), "w") as f:
        f.write(time.strftime("%Y/%m/%d %H:%M:%S", st) + f".{int(round((t0 % 1) * 1e6)):06d}\n")
    msg = f"{len(r)} GPS fixes on CH2, horizontal spread {sd:.1f} m, start of file (UTC from GPS) saved"
    tag = None
    for name in os.listdir(d):
        if name.endswith(".tag"):
            for line in open(os.path.join(d, name)):
                if line.startswith("TIME"):
                    s = line.split("=", 1)[1].strip()
                    whole, frac = (s.split(".") + ["0"])[:2]
                    # .tag TIME is GPST (pocket_dump.c:357, utc2gpst(timeget()))
                    tag = calendar.timegm(time.strptime(whole, "%Y/%m/%d %H:%M:%S")) + float("0." + frac) - LEAP
    if tag is not None:
        msg += f"; PC clock (.tag) - GPS = {(tag - t0) * 1e3:+.0f} ms"
    print(msg)


if __name__ == "__main__":
    main()
