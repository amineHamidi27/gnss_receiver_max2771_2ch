#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Test du TCXO sans satellite : suivi en phase des raies internes de la carte.

- Harmonique du TCXO (CH1 : 66 x 24 = 1584 MHz ; CH2 : 51 x 24 = 1224 MHz) : le LO et l'horloge
  ADC viennent du même TCXO, donc en échantillons la raie est à une fréquence EXACTE
  (CH1 : (26257/400 - 66) x 24 MHz = -8,580 MHz ; CH2 : (1023/20 - 51) x 24 MHz = +3,600 MHz).
  Un écart ou une phase qui erre = bruit de la PLL du LO (ou TCXO différent sur le canal).
- Raie du quartz du FX2 (CH1 : 65,5 x f_FX2 ≈ 1572,52 MHz ; CH2 : 51 x f_FX2 ≈ 1224,405 MHz) :
  sa fréquence donne y = f_FX2/f_TCXO - 1 ; ses variations = sauts / dérive entre les deux horloges.
  CH1 et CH2 doivent donner le même y.

Convention : spectre Pocket SDR inversé, f_échantillons = F_LO - F_RF.

    python3 tcxo_raies.py ch1.bin ch2.bin
"""
import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ---- paramètres -----------------------------------------------------------
FS = 24e6                 # = f_TCXO (horloge ADC)
T_OFF = 1.0               # s ignorées au début (PLL, AGC)
T_BLK = 0.01              # durée d'un bloc de démodulation (s) -> 100 points/s
CHUNK_S = 1.0             # lecture par tranches de 1 s
SEARCH_FX2 = 80e3         # recherche de la raie FX2 à ±80 kHz (±50 ppm)
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# (canal, nom, fréquence attendue en échantillons (Hz), demi-plage de recherche, harmonique FX2, LO/f_TCXO)
TONES = {
    1: [("TCXO 66x24 (1584 MHz)", (26257 / 400 - 66) * FS, 2e3, None, 26257 / 400),
        ("FX2 65,5x (1572,52 MHz)", 1575.42e6 - 65.5 * 24.00795e6, SEARCH_FX2, 65.5, 26257 / 400)],
    2: [("TCXO 51x24 (1224 MHz)", (1023 / 20 - 51) * FS, 2e3, None, 1023 / 20),
        ("FX2 51x (1224,405 MHz)", 1227.60e6 - 51 * 24.00795e6, SEARCH_FX2, 51.0, 1023 / 20)],
}


def read_chunk(path, t0, dur):
    n = int(dur * FS)
    raw = np.fromfile(path, dtype=np.int8, count=2 * n, offset=2 * int(t0 * FS))
    return raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)


def locate(z, f0, half):
    """Fréquence précise de la raie : FFT 1 s autour de f0 (résolution 1 Hz, interpolation parabolique)."""
    n = z.size
    t = np.arange(n) / FS
    # ramène f0 en bande de base puis décime par 1000 (moyenne) -> 24 kHz, assez pour ±half <= 12 kHz
    # pour une recherche plus large, on balaye par pas de 20 kHz
    best = (-np.inf, f0)
    for fc in np.arange(f0 - half, f0 + half + 1, 20e3) if half > 10e3 else [f0]:
        bb = z * np.exp(-2j * np.pi * fc * t).astype(np.complex64)
        dec = bb[: n // 1000 * 1000].reshape(-1, 1000).mean(axis=1)      # 24 kHz
        sp = np.abs(np.fft.fftshift(np.fft.fft(dec))) ** 2
        ff = np.fft.fftshift(np.fft.fftfreq(dec.size, 1000 / FS))
        keep = np.abs(ff) < 10e3
        k = np.argmax(np.where(keep, sp, 0))
        if sp[k] > best[0]:
            a, b, c = np.log(sp[k - 1:k + 2] + 1e-30)
            d = 0.5 * (a - c) / (a - 2 * b + c)
            snr = 10 * np.log10(sp[k] / np.median(sp[keep]))
            best = (sp[k], fc + ff[k] + d * (ff[1] - ff[0]), snr)
    return best[1], best[2]


def track(path, f0, t_len):
    """Fréquence instantanée de la raie (Hz, un point par bloc de T_BLK).

    Chaque tranche de CHUNK_S est recentrée sur la fréquence de la raie mesurée dans la tranche,
    puis démodulée par blocs de T_BLK : la raie peut dériver de plus de ±1/(2 T_BLK) sur la durée
    totale sans repliement. Renvoie aussi la phase résiduelle (rad) après dérive quadratique
    retirée, tranche par tranche."""
    nb = int(T_BLK * FS)
    finst, resid = [], []
    f_seg = f0
    t = T_OFF
    while t < T_OFF + t_len - 1e-9:
        z = read_chunk(path, t, CHUNK_S)
        f_seg, _ = locate(z, f_seg, 0)
        n = np.arange(z.size // nb * nb)
        bb = (z[: n.size] * np.exp(-2j * np.pi * f_seg * n / FS).astype(np.complex64))
        ph = np.unwrap(np.angle(bb.reshape(-1, nb).sum(axis=1)))
        tt = np.arange(ph.size) * T_BLK
        finst.append(f_seg + np.diff(ph) / (2 * np.pi * T_BLK))
        resid.append(ph - np.polyval(np.polyfit(tt, ph, 2), tt))
        t += CHUNK_S
    return np.concatenate(finst), np.concatenate(resid)


def adev(y, tau0, taus):
    out = []
    for m in taus:
        if 3 * m > y.size:
            break
        ym = y[: y.size // m * m].reshape(-1, m).mean(axis=1)
        out.append((m * tau0, np.sqrt(0.5 * np.mean(np.diff(ym) ** 2))))
    return np.array(out)


def main(files):
    dur_file = os.path.getsize(files[0]) / 2 / FS
    t_len = np.floor(dur_file - T_OFF - 0.5)
    print(f"durée analysée : {t_len:.0f} s par canal, blocs de {T_BLK*1e3:.0f} ms")
    res = []
    for ch, path in enumerate(files, start=1):
        z1 = read_chunk(path, T_OFF, 1.0)
        for name, f_nom, half, harm, lo_ratio in TONES[ch]:
            f_est, snr = locate(z1, f_nom, half)
            finst, resid = track(path, f_est, t_len)
            tt = np.arange(finst.size + 1) * T_BLK
            f_mean = float(np.mean(finst))
            r = dict(ch=ch, name=name, f_nom=f_nom, f=f_mean, snr=snr, tt=tt, finst=finst,
                     resid=resid, harm=harm)
            if harm is None:
                r["ecart"] = f_mean - f_nom
            else:
                ratio = (lo_ratio - f_mean / FS) / harm                    # f_FX2 / f_TCXO
                r["y_ppm"] = (ratio - 1) * 1e6
                yt = -finst / (harm * FS)                                  # y(t) - y_moy (signe : f = LO - harm f_FX2)
                r["yt"] = yt - yt.mean()
                r["adev"] = adev(r["yt"], T_BLK, [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000])
                r["drift_ppb_s"] = np.polyfit(tt[1:], yt, 1)[0] * 1e9
            res.append(r)
    report(res)
    fx2 = [r for r in res if r["harm"] is not None]
    if len(fx2) == 2:
        n = min(fx2[0]["yt"].size, fx2[1]["yt"].size)
        k = 10                                                             # moyennes de 100 ms
        a, b = (r["yt"][: n // k * k].reshape(-1, k).mean(axis=1) for r in fx2)
        print(f"\ncorrélation y(t) FX2 CH1 / CH2 (moyennes 100 ms) : {np.corrcoef(a, b)[0, 1]:.3f}"
              f" ; écart y CH1 - CH2 = {(fx2[0]['y_ppm'] - fx2[1]['y_ppm'])*1e3:+.2f} ppb")
    plot(res)


def report(res):
    for r in res:
        print(f"\n=== CH{r['ch']} {r['name']}")
        print(f"  attendue {r['f_nom']/1e6:+.6f} MHz, mesurée {r['f']/1e6:+.6f} MHz, "
              f"SNR {r['snr']:.1f} dB (bins de 1 Hz)")
        print(f"  fréquence instantanée (blocs {T_BLK*1e3:.0f} ms) : écart-type {np.std(r['finst']):.2f} Hz, "
              f"crête-à-crête {np.ptp(r['finst']):.1f} Hz")
        print(f"  phase résiduelle (dérive quadratique retirée) : {np.degrees(np.std(r['resid'])):.1f}° rms")
        if r["harm"] is None:
            print(f"  ÉCART À LA VALEUR EXACTE : {r['ecart']:+.3f} Hz  (0 attendu si LO et ADC sur le même TCXO)")
        else:
            print(f"  y = f_FX2/f_TCXO - 1 = {r['y_ppm']:+.3f} ppm ; dérive {r['drift_ppb_s']:+.3f} ppb/s")
            print("  ADEV de y : " + "  ".join(f"{t:g}s:{a:.1e}" for t, a in r["adev"]))


def plot(res):
    fig, axs = plt.subplots(len(res), 1, figsize=(12, 2.6 * len(res)), sharex=True)
    for ax, r in zip(axs, res):
        sm = np.convolve(r["finst"], np.ones(10) / 10, mode="valid")      # moyenne 100 ms
        ax.plot(r["tt"][1:], r["finst"] - np.mean(r["finst"]), lw=0.3, alpha=0.4, label="10 ms")
        ax.plot(r["tt"][10:10 + sm.size], sm - np.mean(r["finst"]), lw=1, label="100 ms")
        lab = f"écart {r['ecart']:+.2f} Hz" if r["harm"] is None else f"y = {r['y_ppm']:+.2f} ppm"
        ax.set_title(f"CH{r['ch']} {r['name']} : f - f_moy  ({lab})", fontsize=9)
        ax.set_ylabel("Hz")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, loc="upper right")
    axs[-1].set_xlabel("temps (s)")
    fig.tight_layout()
    out = os.path.join(OUT_DIR, "tcxo_raies.png")
    fig.savefig(out, dpi=120)
    print(f"\nfigure : {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1:])
