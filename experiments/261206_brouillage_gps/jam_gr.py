#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Digital GPS jamming of a pocket_dump RAW8 capture, with GNU Radio (no radio emission).

Only CH2 (GNSS L1, bits 4-7 of each byte) is touched; CH1 (Iridium, bits 0-3) is copied unchanged.
The CH2 2-bit samples are decoded ({+-1, +-3}, raw8.py convention), a swept-CW jammer like a cheap "personal
privacy device" is added (linear sweep over +-SWEEP Hz around the L1 LO every PERIOD s), then the sum is
quantised again to 2 bits with an AGC (threshold = 1 sigma per axis on each block), as the MAX2771 would.
Jammer power is given as J/N, against the power of the captured CH2 samples (noise-dominated: GNSS is below
the noise). Profile: J/N steps from the jam start, STEP_S long each.

The jammed window [t0, t1] is written to a segment file, then copied in place into the capture (np.memmap),
so that the capture becomes the jammed version (run the clean processing first).
Usage: jam_gr.py RAW8 --t0 240 --t1 480 [--steps 0,5,10,15,20,25,30,35] [--in-place]
"""
import argparse
import os
import numpy as np
from gnuradio import gr, blocks

FS = 24e6
SWEEP = 2.0e6          # +-2 MHz: inside the 4.2 MHz CH2 filter
PERIOD = 10e-6         # sweep period: 240 samples at 24 MHz
_VI = np.array([1, 3, -1, -3], np.float32)
_VQ = np.array([-1, -3, 1, 3], np.float32)
B = np.arange(256)
LUT2 = (_VI[(B >> 4) & 3] + 1j * _VQ[(B >> 6) & 3]).astype(np.complex64)


def chirp_period(fs=FS):
    n = int(round(PERIOD * fs))
    t = np.arange(n) / fs
    k = 2 * SWEEP / PERIOD                       # Hz/s, from -SWEEP to +SWEEP
    return np.exp(1j * 2 * np.pi * (-SWEEP * t + 0.5 * k * t * t)).astype(np.complex64)


class Jammer(gr.sync_block):
    def __init__(self, t0, steps, step_s, fs=FS):
        gr.sync_block.__init__(self, name="gps_jammer", in_sig=[np.uint8], out_sig=[np.uint8])
        self.t0, self.steps, self.step_s, self.fs = t0, steps, step_s, fs
        self.cp = chirp_period(fs)
        self.np_ = len(self.cp)

    def work(self, input_items, output_items):
        x = input_items[0]; y = output_items[0]
        n = len(x)
        s0 = self.nitems_read(0)                 # sample index from the segment start
        t = self.t0 + s0 / self.fs
        jn = self.steps[min(int((t - self.t0) // self.step_s), len(self.steps) - 1)]
        z = LUT2[x]
        pn = float(np.mean(np.abs(z) ** 2))      # captured CH2 power (noise)
        ph = (s0 + np.arange(n)) % self.np_
        z = z + np.sqrt(pn * 10 ** (jn / 10)) * self.cp[ph]
        thr_i = np.std(z.real); thr_q = np.std(z.imag)   # AGC: 1 sigma per axis
        vi, vq = z.real, z.imag
        ci = np.where(vi >= 0, (np.abs(vi) > thr_i).astype(np.uint8), np.where(np.abs(vi) > thr_i, 3, 2).astype(np.uint8))
        cq = np.where(vq < 0, (np.abs(vq) > thr_q).astype(np.uint8), np.where(np.abs(vq) > thr_q, 3, 2).astype(np.uint8))
        y[:] = (x & 0x0F) | (ci << 4) | (cq << 6)
        return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("--t0", type=float, default=240.0)
    ap.add_argument("--t1", type=float, default=480.0)
    ap.add_argument("--steps", default="0,5,10,15,20,25,30,35", help="J/N per step (dB)")
    ap.add_argument("--in-place", action="store_true", help="copy the jammed segment into the capture")
    ap.add_argument("--apply", action="store_true",
                    help="only copy an already generated segment into the capture (implies --in-place)")
    a = ap.parse_args()
    steps = [float(v) for v in a.steps.split(",")]
    step_s = (a.t1 - a.t0) / len(steps)
    i0, i1 = int(a.t0 * FS), int(a.t1 * FS)
    if i1 > os.path.getsize(a.raw):
        raise SystemExit("capture shorter than the jam window")
    seg = a.raw + ".jam_segment"
    if not a.apply:
        tb = gr.top_block()
        src = blocks.file_source(gr.sizeof_char, a.raw, False, i0, i1 - i0)
        jam = Jammer(a.t0, steps, step_s)
        snk = blocks.file_sink(gr.sizeof_char, seg, False)
        snk.set_unbuffered(False)
        tb.connect(src, jam, snk)
        print(f"GNU Radio: jamming CH2 from {a.t0:.0f} to {a.t1:.0f} s, J/N {steps} dB, {step_s:.0f} s per step")
        tb.run(max_noutput_items=1 << 22)
    if os.path.getsize(seg) != i1 - i0:
        raise SystemExit(f"segment size {os.path.getsize(seg)} != {i1 - i0}")
    if a.in_place or a.apply:
        m = np.memmap(a.raw, np.uint8, "r+", offset=i0, shape=(i1 - i0,))
        s = np.memmap(seg, np.uint8, "r", shape=(i1 - i0,))
        for k in range(0, i1 - i0, 1 << 26):
            m[k:k + (1 << 26)] = s[k:k + (1 << 26)]
        m.flush(); del m, s
        os.remove(seg)
        print(f"jammed segment copied into {a.raw}")
        with open(os.path.join(os.path.dirname(os.path.abspath(a.raw)), "brouillage.txt"), "w") as f:
            f.write(f"CH2 jammed {a.t0}-{a.t1} s, swept CW +-{SWEEP / 1e6} MHz / {PERIOD * 1e6} us, J/N steps {steps} dB, {step_s} s each\n")


if __name__ == "__main__":
    main()
