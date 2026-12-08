"""Raies parasites des deux voies (spectre inversé par Pocket SDR : une raie RF à F sort à -(F - F_LO)) : fréquence au hertz près, harmonique de 24 MHz la plus proche, image, réjection.

Une raie qui vient du TCXO (horloge des MAX2771, donc aussi du LO et de l'ADC) tombe sur n x 24 MHz - F_LO à moins
de 1 Hz. Une raie qui vient d'une autre horloge à 24 MHz (quartz XTAL1 du FX2LP / USB) est décalée de
n x 24 MHz x (écart entre les deux quartz), soit quelques kHz.

Usage : python3 experiments/261016_diagnostic_complet/raies_parasites.py DOSSIER NOM:CONF [NOM:CONF ...]
        (DOSSIER contient NOM_ch1.bin et NOM_ch2.bin, INT8X2, F_S lu dans le .tag)
"""
import os
import re
import sys
import numpy as np

FREF = 24e6


def lo_of(conf):
    """F_LO (Hz) de CH1 et CH2 lus dans la config Pocket SDR (PLL : 24 MHz / RDIV x (NDIV + FDIV / 2^20))."""
    ch, v = None, {1: {}, 2: {}}
    for line in open(conf):
        m = re.match(r"\s*\[CH(\d)\]", line)
        if m:
            ch = int(m.group(1)); continue
        m = re.match(r"\s*(\w+)\s*=\s*(-?\d+)", line)
        if m and ch in v:
            v[ch][m.group(1)] = int(m.group(2))
    out = []
    for c in (1, 2):
        d = v[c]
        frac = d.get("FDIV", 0) / 2 ** 20 if d.get("INT_PLL", 1) == 0 else 0.0
        out.append(FREF / d["RDIV"] * (d["NDIV"] + frac))
    return out


def fs_of(path):
    tag = open(path + ".tag").read()
    return float(re.search(r"F_S\s*=\s*([\d.]+)", tag).group(1)) * 1e6


def load(path, fs, dur=2.0, skip=0.4):
    n = int(fs * dur)
    raw = np.fromfile(path, dtype=np.int8, count=2 * n, offset=2 * int(fs * skip))
    x = raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)
    return (x - x.mean()).astype(np.complex64)


def welch(x, fs, nfft=1 << 16):
    seg = x[: len(x) // nfft * nfft].reshape(-1, nfft) * np.hanning(nfft).astype(np.float32)
    p = np.mean(np.abs(np.fft.fft(seg, axis=1)) ** 2, axis=0)
    return np.fft.fftshift(np.fft.fftfreq(nfft, 1 / fs)), 10 * np.log10(np.fft.fftshift(p) + 1e-12)


def local_floor(p, half=150):
    """Médiane glissante (plancher de bruit local) par blocs."""
    out = np.empty_like(p)
    for i in range(0, len(p), 64):
        out[i:i + 64] = np.median(p[max(0, i - half):i + half])
    return out


def refine(x, fs, f0):
    """Fréquence précise d'une raie : mélange à -f0, moyenne par blocs (débit 10 kHz), FFT zéro-paddée sur 2 s."""
    blk = int(fs / 10e3)
    n = len(x) // blk * blk
    t = np.arange(n, dtype=np.float64) / fs
    y = (x[:n] * np.exp(-2j * np.pi * f0 * t)).reshape(-1, blk).mean(axis=1)
    m = 1 << 22
    s = np.abs(np.fft.fft(y * np.hanning(len(y)), m))
    f = np.fft.fftfreq(m, blk / fs)
    k = int(np.argmax(np.where(np.abs(f) < 300, s, 0)))
    return f0 + f[k]


def analyse(folder, name, conf):
    print(f"\n=== {name}  ({os.path.basename(conf)})")
    los = lo_of(conf)
    for c in (1, 2):
        path = os.path.join(folder, f"{name}_ch{c}.bin")
        fs = fs_of(path)
        x = load(path, fs)
        f, p = welch(x, fs)
        fl = local_floor(p)
        ex = p - fl
        lo = los[c - 1]
        # raies : > 6 dB au-dessus du plancher local, une par groupe de cases voisines, |f| < 0,45 fs
        cand = np.where((ex > 6) & (np.abs(f) < 0.45 * fs))[0]
        groups = np.split(cand, np.where(np.diff(cand) > 3)[0] + 1) if len(cand) else []
        print(f"  CH{c}  F_LO = {lo / 1e6:.6f} MHz, F_S = {fs / 1e6:g} MHz, {len(groups)} raie(s) > 6 dB")
        rows = []
        for g in groups:
            k = g[np.argmax(ex[g])]
            f0 = refine(x, fs, f[k]) if abs(f[k]) > 2e3 else f[k]
            # spectre inversé (I/Q) : une raie réelle à F apparaît à -(F - F_LO)
            n = round((lo - f0) / FREF)
            th = -(n * FREF - lo)
            rows.append((f0, ex[k], n, th))
        for f0, lvl, n, th in sorted(rows, key=lambda r: -r[1])[:12]:
            d = f0 - th
            if abs(f0) < 2e3:
                src = "composante continue (DC, fuite du LO)"
            elif abs(d) < 5:
                src = f"n={n} x 24 MHz à {d:+.2f} Hz -> horloge du LO (TCXO1)"
            elif abs(d) < 50e3:
                src = f"n={n} x 24 MHz à {d / 1e3:+.3f} kHz = {d / (n * FREF) * 1e6:+.2f} ppm -> autre quartz 24 MHz (XTAL1/FX2 ?)"
            else:
                src = "pas une harmonique de 24 MHz"
            img = [r for r in rows if abs(r[0] + f0) < 2e3 and abs(f0) > 2e3]
            im = (f" | image {lvl - img[0][1]:.1f} dB plus bas" if img and lvl >= img[0][1]
                  else (" | (image d'une raie plus forte)" if img else ""))
            src += f"  [RF {(lo - f0) / 1e6:.4f} MHz]"
            print(f"    {f0 / 1e6:+10.6f} MHz  +{lvl:5.1f} dB  {src}{im}")


if __name__ == "__main__":
    folder = sys.argv[1]
    for arg in sys.argv[2:]:
        name, conf = arg.split(":", 1)
        analyse(folder, name, conf)
