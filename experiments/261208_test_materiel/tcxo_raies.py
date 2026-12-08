#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""Test du TCXO et des PLL de LO sans satellite (antennes à l'intérieur), avec n'importe quelle conf.
Généralise experiments/261205_banc_interieur/tcxo_raies.py (qui supposait les LO RDIV 400).

- Raie harmonique du TCXO (n x 24 MHz) : LO et horloge ADC viennent du même TCXO, donc dans les
  échantillons la raie est à une fréquence EXACTE, f = F_LO - n x 24 MHz (repliée dans ±12 MHz).
  Écart à cette valeur ou phase qui erre = PLL du LO déverrouillée ou bruyante.
  Chutes brèves d'amplitude de la raie = « coups » de LO (cause des sauts de phase du 261205).
- Raie du quartz du FX2 (h x f_FX2, h demi-entier) : donne y = f_FX2 / f_TCXO - 1 et sa stabilité
  (ADEV). CH1 et CH2 doivent donner le même y si les deux voies partagent le TCXO.

Le bruit propre du TCXO et sa justesse absolue ne se voient pas ici (communs à la raie et au LO) :
il faut une référence externe (GNSS dehors, ou 10 MHz du labo).

    python3 tcxo_raies.py CONF ch1.bin ch2.bin
"""
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from commun import FS, F_FX2, HERE, read_conf, f_lo, load_iq

T_OFF = 1.0          # s ignorées (PLL, AGC)
T_BLK = 0.01         # bloc de démodulation (s)
CHUNK = 1.0          # recentrage de la fréquence chaque seconde
FBW_MHZ = {0: 2.5, 1: 8.7, 2: 4.2, 3: 23.4, 4: 36.0, 7: 16.4}


def fold(f):
    return (f + FS / 2) % FS - FS / 2


def candidats(lo, fbw):
    """Raies TCXO et FX2 attendues : RF à moins de 16 MHz du LO (bande du filtre et premier repliement),
    (type, harmonique, f_attendue repliée dans ±12 MHz, demi-plage de recherche)."""
    out = []
    for n in range(40, 80):
        if abs(lo - n * FS) < 16e6:
            out.append(("TCXO", n, fold(lo - n * FS), 2e3))
    for m in range(80, 160):
        h = m / 2
        if abs(lo - h * F_FX2) < 16e6:
            out.append(("FX2", h, fold(lo - h * F_FX2), 10e3))   # ±10 kHz ≈ ±6 ppm : FX2 stable à ±1 ppm (330,6 le 261205, 331 le 261016)
    return out


def locate(z, f0, half):
    """Fréquence de la raie à ±half de f0 : mélange vers f0, décimation, FFT de toute la tranche
    (résolution 1/durée), interpolation parabolique. Renvoie (fréquence, SNR en dB par case)."""
    d = 1000 if half <= 10e3 else 100                       # 24 kHz ou 240 kHz après décimation
    n = z.size // d * d
    bb = z[:n] * np.exp(-2j * np.pi * f0 * np.arange(n) / FS).astype(np.complex64)
    dec = bb.reshape(-1, d).mean(axis=1)
    sp = np.abs(np.fft.fftshift(np.fft.fft(dec))) ** 2
    ff = np.fft.fftshift(np.fft.fftfreq(dec.size, d / FS))
    keep = np.abs(ff) < half
    k = int(np.argmax(np.where(keep, sp, 0)))
    a, b, c = np.log(sp[k - 1:k + 2] + 1e-30)
    den = a - 2 * b + c
    dk = 0.5 * (a - c) / den if den != 0 else 0.0
    ref = np.median(sp[np.abs(ff) < max(half, 10e3)])
    return f0 + ff[k] + dk * (ff[1] - ff[0]), 10 * np.log10(sp[k] / ref)


def track(path, f0, t_len):
    """Fréquence instantanée (Hz), amplitude et phase résiduelle de la raie, par blocs de T_BLK."""
    nb = int(T_BLK * FS)
    fi, amp, res = [], [], []
    f_seg, t = f0, T_OFF
    while t < T_OFF + t_len - 1e-9:
        z = load_iq(path, t, CHUNK)
        f_seg, _ = locate(z, f_seg, 50.0)
        n = np.arange(z.size // nb * nb)
        s = (z[: n.size] * np.exp(-2j * np.pi * f_seg * n / FS).astype(np.complex64)).reshape(-1, nb).sum(axis=1)
        ph = np.unwrap(np.angle(s))
        tt = np.arange(ph.size) * T_BLK
        fi.append(f_seg + np.diff(ph) / (2 * np.pi * T_BLK))
        amp.append(np.abs(s))
        res.append(ph - np.polyval(np.polyfit(tt, ph, 2), tt))
        t += CHUNK
    return np.concatenate(fi), np.concatenate(amp), np.concatenate(res)


def adev(y, tau0):
    out = []
    for m in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000):
        if 3 * m > y.size:
            break
        ym = y[: y.size // m * m].reshape(-1, m).mean(axis=1)
        out.append((m * tau0, np.sqrt(0.5 * np.mean(np.diff(ym) ** 2))))
    return np.array(out)


def main(conf, files):
    c = read_conf(conf)
    t_len = np.floor(os.path.getsize(files[0]) / 2 / FS - T_OFF - 0.5)
    lines = []
    say = lambda s="": (print(s), lines.append(s))
    say(f"durée analysée : {t_len:.0f} s par voie, blocs de {T_BLK * 1e3:.0f} ms")
    res = []
    for ch, path in enumerate(files, start=1):
        sec = c[f"CH{ch}"]
        lo, fbw = f_lo(sec), FBW_MHZ[sec["FBW"]]
        z1 = load_iq(path, T_OFF, 1.0)
        say(f"\n=== CH{ch} : F_LO {lo / 1e6:.6f} MHz, filtre {fbw} MHz ; raies candidates :")
        best = {}
        for typ, h, f_att, half in candidats(lo, fbw):
            f_m, snr = locate(z1, f_att, half)
            say(f"   {typ} {h:g} x : attendue {f_att / 1e6:+.6f} MHz, trouvée {f_m / 1e6:+.6f} MHz, SNR {snr:5.1f} dB")
            if typ not in best or snr > best[typ][3]:
                best[typ] = (h, f_att, f_m, snr)
        for typ, (h, f_att, f_m, snr) in best.items():
            if snr < 15:
                say(f"   {typ} : aucune raie assez forte (meilleure {snr:.1f} dB), non suivie")
                continue
            fi, amp, ph = track(path, f_m, t_len)
            r = dict(ch=ch, typ=typ, h=h, f_att=f_att, snr=snr, fi=fi, amp=amp, ph=ph, lo=lo,
                     f=float(np.mean(fi)), tt=np.arange(fi.size + 1) * T_BLK)
            a = amp / np.median(amp)
            r["coups"] = int(np.sum(a < 0.5))
            r["amp_min"] = float(a.min())
            if typ == "TCXO":
                r["ecart"] = r["f"] - f_att
                rf = h * FS
                r["y"] = (fi - fi.mean()) / rf          # écart relatif de fréquence de la raie (sans unité)
            else:
                k = round((lo - h * F_FX2 - f_att) / FS)   # repliement utilisé pour f_att
                f_unf = r["f"] + k * FS
                r["y_ppm"] = ((lo - f_unf) / FS / h - 1) * 1e6
                r["y"] = -(fi - fi.mean()) / (h * FS)
                tt = r["tt"][1:]
                r["drift_ppb_s"] = np.polyfit(tt, r["y"], 1)[0] * 1e9
            r["adev"] = adev(r["y"], T_BLK)
            res.append(r)
    say("\n=== Résultats")
    for r in res:
        say(f"CH{r['ch']} {r['typ']} {r['h']:g} x (RF {r['h'] * (FS if r['typ'] == 'TCXO' else F_FX2) / 1e6:.3f} MHz), SNR {r['snr']:.1f} dB :")
        say(f"   fréquence instantanée (10 ms) : écart-type {np.std(r['fi']):.2f} Hz ; phase résiduelle {np.degrees(np.std(r['ph'])):.1f}° rms")
        say(f"   amplitude : minimum {100 * r['amp_min']:.0f} % de la médiane ; blocs < 50 % : {r['coups']} / {r['amp'].size}")
        if r["typ"] == "TCXO":
            say(f"   ÉCART À LA FRÉQUENCE EXACTE : {r['ecart']:+.3f} Hz (0 attendu : LO verrouillé sur le TCXO)")
        else:
            say(f"   y = f_FX2/f_TCXO - 1 = {r['y_ppm']:+.3f} ppm ; dérive {r['drift_ppb_s']:+.2f} ppb/s")
        say("   ADEV : " + "  ".join(f"{t:g}s:{a:.1e}" for t, a in r["adev"]))
    fx2 = [r for r in res if r["typ"] == "FX2"]
    if len(fx2) == 2:
        n = min(r["y"].size for r in fx2)
        a, b = (r["y"][: n // 10 * 10].reshape(-1, 10).mean(axis=1) for r in fx2)
        say(f"\nFX2 vu par CH1 et CH2 : écart de y {(fx2[0]['y_ppm'] - fx2[1]['y_ppm']) * 1e3:+.2f} ppb, "
            f"corrélation des variations (100 ms) {np.corrcoef(a, b)[0, 1]:.3f}")
    open(os.path.join(HERE, "resultats_tcxo.txt"), "w").write("\n".join(lines) + "\n")
    plot(res)


def plot(res):
    fig, axs = plt.subplots(len(res), 1, figsize=(12, 2.5 * len(res)), sharex=True, squeeze=False)
    for ax, r in zip(axs[:, 0], res):
        sm = np.convolve(r["fi"], np.ones(10) / 10, mode="valid")
        ax.plot(r["tt"][1:], r["fi"] - r["f"], lw=0.3, alpha=0.4, label="10 ms")
        ax.plot(r["tt"][10:10 + sm.size], sm - r["f"], lw=1, label="100 ms")
        lab = f"écart à l'exact {r['ecart']:+.2f} Hz" if r["typ"] == "TCXO" else f"y = {r['y_ppm']:+.2f} ppm"
        ax.set_title(f"CH{r['ch']} raie {r['typ']} {r['h']:g} x : f − f_moy ({lab}, SNR {r['snr']:.0f} dB)", fontsize=9)
        ax.set_ylabel("Hz")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, loc="upper right")
    axs[-1, 0].set_xlabel("temps (s)")
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "tcxo_raies.png"), dpi=120)
    fig, ax = plt.subplots(figsize=(7, 5))
    for r in res:
        if len(r["adev"]):
            ax.loglog(r["adev"][:, 0], r["adev"][:, 1], "o-", ms=3,
                      label=f"CH{r['ch']} {r['typ']} {r['h']:g}x" + (" (LO vs TCXO)" if r["typ"] == "TCXO" else " (FX2 vs TCXO)"))
    ax.set_xlabel("τ (s)")
    ax.set_ylabel("écart-type d'Allan σy(τ)")
    ax.set_title("Stabilité relative des raies internes")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "tcxo_adev.png"), dpi=120)
    print("figures : tcxo_raies.png, tcxo_adev.png")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
