"""Delay between the two RF channels of the board, measured on the same L1 C/A satellites.

Both channels are tuned to L1 (conf elise_L1L1_24MHz, two antennas ~9 cm apart: < 0.3 ns of
geometry). For each run the board is reconfigured (pocket_conf) and 3 s are recorded; the code
offset of the strongest PRNs is searched on both channels (pocket_acq) and CH2 - CH1 is the
inter-channel delay (same TCXO, same ADC clock: it should be constant).

usage: python3 -I tools/ch_delay.py LABEL [NRUNS] [FBW_CH1,FBW_CH2] [NDIV_CH2]   (EliseSDR stopped)
NDIV_CH2 moves the CH2 LO (RDIV 400: LO = NDIV x 60 kHz) so that L1 sits off-centre in its filter.
FBW codes (MAX2771): 0 2.5 MHz, 2 4.2, 1 8.7, 7 16.4, 3 23.4, 4 36 MHz (low-pass mode).
"""
import os, re, sys, subprocess, statistics as st

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BIN = os.path.join(ROOT, "third_party/PocketSDR-master/PocketSDR/bin")
CONF = os.path.expanduser("~/.local/share/elisesdr/conf/elise_L1L1_24MHz.conf")
OUT = os.path.join(ROOT, "data/chdelay")
FS = 24e6


def acq(fn, prns):
    r = subprocess.run([os.path.join(BIN, "pocket_acq"), "-sig", "L1CA", "-prn", prns, "-fmt", "INT8X2", "-f", "24",
                        "-fi", "0", "-tint", "0.02", fn], capture_output=True, text=True).stdout
    out = {}
    for m in re.finditer(r"PRN=\s*(\d+), COFF=\s*([\d.]+) ms, DOP=\s*(-?\d+) Hz, C/N0=\s*([\d.]+)", re.sub(r"\x1b\[[0-9;]*m", "", r)):
        out[int(m.group(1))] = (float(m.group(2)) * 1e-3, int(m.group(3)), float(m.group(4)))
    return out


def main():
    label = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    conf = CONF
    if len(sys.argv) > 3:                     # override the IF filter of each channel
        fbw = sys.argv[3].split(",")
        text = open(CONF).read(); parts = re.split(r"(?m)^(\[CH\d\])", text); out = [parts[0]]
        for i in range(1, len(parts), 2):
            body = parts[i + 1]; k = int(parts[i][3]) - 1
            body = re.sub(r"(?m)^(FBW\s*=\s*)\S+", lambda m: m.group(1) + fbw[k], body)
            if k == 1 and len(sys.argv) > 4:
                body = re.sub(r"(?m)^(NDIV\s*=\s*)\S+", lambda m: m.group(1) + sys.argv[4], body)
            out += [parts[i], body]
        conf = os.path.join(OUT, f"{label}.conf"); open(conf, "w").write("".join(out))
    os.makedirs(OUT, exist_ok=True)
    c1, c2 = os.path.join(OUT, "c1.bin"), os.path.join(OUT, "c2.bin")
    with open(os.path.join(OUT, f"{label}.csv"), "a") as log:
        for run in range(n):
            subprocess.run([os.path.join(BIN, "pocket_conf"), conf], capture_output=True)
            subprocess.run([os.path.join(BIN, "pocket_dump"), "-q", "-t", "5", c1, c2], capture_output=True)
            a1 = acq(c1, "1-32")
            strong = sorted((v[2], p) for p, v in a1.items() if v[2] >= 42)[::-1][:5]
            if not strong:
                print(f"run {run}: aucun satellite fort sur CH1"); continue
            prns = ",".join(str(p) for _, p in strong)
            co = []
            fo2 = int(sys.argv[4]) * 0.06 if len(sys.argv) > 4 else 1575.42
            for fn, fo in ((c1, 1575.42), (c2, fo2)):   # tracking: code offset at t = 4 s, sub-ns resolution
                lg = fn + ".log"
                subprocess.run([os.path.join(BIN, "pocket_trk"), "-fmt", "INT8X2", "-f", "24", "-fo", f"{fo:.4f}",
                                "-IQ", "2", "-sig", "L1CA", "-prn", prns, "-log", lg, fn], capture_output=True)
                c = {}
                for l in open(lg):
                    q = l.split(",")
                    if q[0] == "$CH" and abs(float(q[1]) - 4.0) < 0.6 and float(q[7]) > 1.0:
                        c[int(q[6])] = (float(q[9]) * 1e-3, float(q[8]))
                co.append(c)
            d = []
            for _, p in strong:
                if p in co[0] and p in co[1]:
                    dt = co[1][p][0] - co[0][p][0]
                    dt -= round(dt / 1e-3) * 1e-3              # code period 1 ms
                    d.append(dt * 1e9)
                    log.write(f"{label},{run},{p},{co[0][p][1]},{co[1][p][1]},{dt*1e9:.2f}\n")
            if d:
                print(f"run {run}: CH2-CH1 = {st.median(d):+8.2f} ns ({st.median(d)*FS/1e9:+.3f} éch.)  "
                      f"[{len(d)} sats : {' '.join(f'{x:+.1f}' for x in d)}]", flush=True)
            else:
                print(f"run {run}: pas de satellite suivi sur les deux voies", flush=True)
    for f in (c1, c2, c1 + '.log', c2 + '.log'):
        if os.path.exists(f): os.remove(f)


if __name__ == "__main__":
    main()
