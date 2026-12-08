#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
"""
Lecture du format RAW8 de pocket_dump -r (1 octet par échantillon, 2 canaux).
Disposition (PocketSDR sdr_rcv.c, gen_LUTC, IQ = 2, 2 bits) :
  CH1 : I = bits 0-1, Q = bits 2-3 ; CH2 : I = bits 4-5, Q = bits 6-7
  I = {1, 3, -1, -3}[code], Q = {-1, -3, 1, 3}[code]
Spectre NON inversé avec cette table : f_éch = F_RF - F_LO (RF = F_LO + f), sur les deux voies.
Vérifié le 2026-12-06 :
  - CH1 (conf elise_IRIDIUM_24MHz, LO 1621,25 MHz) : les salves d'IRIDIUM 171 tombent à F_LO + f à 5 Hz près
    du Doppler TLE (experiments/261205_geoloc_qdg, README « Test rapide du 06/12 ») ;
  - CH2 (conf elise_IRIDIUM2_24MHz, les deux voies sur 1621,25 MHz) : le préambule des salves vues sur CH1 sort
    sur CH2 à 21,6 dB dans ce sens, -2,9 dB dans l'autre (pdoa_check.py, data/exp_261206_1532_pdoa).
La sortie INT8X2 n'a pas été revérifiée (l'ancien commentaire disait « inversé : F_LO - F_RF »).
"""
import numpy as np

FS = 24e6
_VI = np.array([1, 3, -1, -3], dtype=np.float32)
_VQ = np.array([-1, -3, 1, 3], dtype=np.float32)
LUT = {}
for ch, sh in ((1, 0), (2, 4)):
    b = np.arange(256)
    LUT[ch] = (_VI[(b >> sh) & 3] + 1j * _VQ[(b >> (sh + 2)) & 3]).astype(np.complex64)


def read(path, ch, t0, dur, fs=FS):
    """Échantillons complexes du canal ch (1 ou 2), de t0 à t0 + dur (s)."""
    n = int(dur * fs)
    raw = np.fromfile(path, dtype=np.uint8, count=n, offset=int(t0 * fs))
    return LUT[ch][raw]


def duration(path, fs=FS):
    import os
    return os.path.getsize(path) / fs
