"""Antenna passband sweep with the board itself (noise power vs frequency, fixed gain).

The MAX2771 AGC is switched off (AGCMODE = 2, gain set by GAININ) and the LO of each channel is
stepped (integer-N, RDIV = 24 -> 1 MHz comparison, LO = NDIV MHz). At each step 0.3 s of samples
are recorded and the noise power is estimated from the 2-bit samples: with levels +-1/+-3 and a
fixed quantizer threshold T, the fraction p of outer levels is p = 2 Q(T / sigma), so
sigma/T = 1 / Qinv(p/2). An active antenna amplifies the sky noise only in its passband, so the
power curve shows the antenna band (compare with a run without antenna on the same input).

usage: python3 -I tools/ant_sweep.py LABEL [GAININ[,GAININ...]]   (EliseSDR must be stopped)
Several gains (e.g. 25,35,45) extend the dynamic range: keep, per frequency, a reading with 5 % < p < 85 %.
writes data/ant_sweep/LABEL.csv (freq_MHz, channel, gain, p_outer, power_dB) and prints a table.
"""
import os, re, sys, subprocess, tempfile
import numpy as np
from statistics import NormalDist

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BIN = os.path.join(ROOT, "third_party/PocketSDR-master/PocketSDR/bin")
TEMPLATE = os.path.expanduser("~/.local/share/elisesdr/conf/elise_L1L2_24MHz.conf")
OUT = os.path.join(ROOT, "data/ant_sweep")

# (channel, LOBAND, first MHz, last MHz): CH2 covers both bands through J4 (low-band LNA input),
# CH1 the high band through J1. Datasheet LO ranges: high 1525-1610, low 1160-1290 MHz.
STEPS = [(2, 1, 1160, 1290), (2, 0, 1525, 1610), (1, 0, 1525, 1610)]
STEP_MHZ = 5


def set_reg(sec, reg, val):
    pat = re.compile(rf"^({reg}\s*=\s*)\S+", re.M)
    return pat.sub(lambda m: f"{m.group(1)}{val}", sec) if pat.search(sec) else sec + f"\n{reg} = {val}"


def make_conf(ch, loband, mhz, gain):
    text = open(TEMPLATE).read()
    parts = re.split(r"(?m)^(\[CH\d\])", text)       # [pre, '[CH1]', body1, '[CH2]', body2]
    out = [parts[0]]
    for i in range(1, len(parts), 2):
        head, body = parts[i], parts[i + 1]
        for reg, val in (("AGCMODE", 2), ("GAININ", gain)):
            body = set_reg(body, reg, val)
        if head == f"[CH{ch}]":
            for reg, val in (("LOBAND", loband), ("NDIV", mhz), ("RDIV", 24), ("FDIV", 0), ("FBW", 2)):
                body = set_reg(body, reg, val)
        out += [head, body]
    return "".join(out)


def power(fn):
    x = np.fromfile(fn, np.int8, count=4_000_000)
    p = float(np.mean(np.abs(x) >= 2))               # fraction of outer levels (|3|)
    p = min(max(p, 1e-4), 0.9999)
    return p, 20 * np.log10(1 / NormalDist().inv_cdf(1 - p / 2))   # sigma relative to threshold


def main():
    label = sys.argv[1]; gains = [int(g) for g in (sys.argv[2] if len(sys.argv) > 2 else "40").split(",")]
    os.makedirs(OUT, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        conf = os.path.join(tmp, "sweep.conf")
        for gain in gains:
          for ch, loband, f0, f1 in STEPS:
            for mhz in range(f0, f1 + 1, STEP_MHZ):
                open(conf, "w").write(make_conf(ch, loband, mhz, gain))
                subprocess.run([os.path.join(BIN, "pocket_conf"), conf], capture_output=True)
                subprocess.run([os.path.join(BIN, "pocket_dump"), "-q", "-t", "0.3",
                                os.path.join(tmp, "c1.bin"), os.path.join(tmp, "c2.bin")], capture_output=True)
                p, db = power(os.path.join(tmp, f"c{ch}.bin"))
                rows.append((mhz, ch, gain, p, db))
                print(f"G{gain} CH{ch} {mhz:5d} MHz  niveaux extrêmes {100*p:5.1f} %  puissance {db:+6.2f} dB", flush=True)
    with open(os.path.join(OUT, f"{label}.csv"), "w") as f:
        f.write("freq_MHz,channel,gain,p_outer,power_dB\n")
        for r in rows: f.write("%d,%d,%d,%.5f,%.3f\n" % r)
    print("écrit", os.path.join(OUT, f"{label}.csv"))


if __name__ == "__main__":
    main()
