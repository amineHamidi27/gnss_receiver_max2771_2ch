#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
#
# Cours 3b : lire la sortie de pocket_dump et afficher le spectre (NumPy).
# Reproduit l'exemple du PDF, format I/Q 8 bits entrelace.
#
#   python3 lire_spectre.py /tmp/1.bin 4

import sys
import numpy as np
from matplotlib import pyplot as plt

fichier = sys.argv[1] if len(sys.argv) > 1 else '/tmp/1.bin'
fs = float(sys.argv[2]) if len(sys.argv) > 2 else 4      # MHz
N = int(1e5)
fr = np.linspace(-fs/2, fs/2 - fs/N, N)

with open(fichier, 'rb') as f:
    d = np.fromfile(f, dtype=np.int8, count=2*N)
d = d[0::2] - 1j*d[1::2]                                 # I/Q -> complexe, I - jQ (spectre du MAX2771 inverse, comme Pocket SDR)

plt.plot(fr, np.abs(np.fft.fftshift(np.fft.fft(d))))
plt.xlabel('frequence (MHz)'); plt.ylabel('|FFT|'); plt.grid(True)
plt.title(f'Spectre {fichier} (fs = {fs} MHz)')
plt.show()
