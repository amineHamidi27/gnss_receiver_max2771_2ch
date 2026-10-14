#!/usr/bin/env python3
"""Copie d'une capture pocket_dump INT8X2 avec Q change de signe (I, -Q) : le spectre du MAX2771 est
inverse (Pocket SDR et nos codes lisent I - jQ) ; gnss-sdr lit I + jQ. Usage : conj_iq.py in.bin out.bin"""
import sys, numpy as np
with open(sys.argv[1], 'rb') as fi, open(sys.argv[2], 'wb') as fo:
    while True:
        b = np.frombuffer(fi.read(1 << 24), dtype=np.int8)
        if not len(b): break
        x = b.copy(); q = x[1::2].astype(np.int16); x[1::2] = np.clip(-q, -128, 127).astype(np.int8)
        fo.write(x.tobytes())
