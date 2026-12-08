#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
"""
Bruit de phase commun aux satellites d'un même canal RF (= bruit du LO / de l'horloge), mesuré
sur les signaux GPS L1 C/A eux-mêmes, à 1 ms.

Chaque satellite est poursuivi par une PLL de Costas 3e ordre (comme Pocket SDR) + DLL. L'erreur de
phase phi_i(t) = atan(Q/I) contient : bruit thermique (indépendant d'un satellite à l'autre) +
bruit du LO non suivi par la PLL (identique pour tous les satellites du canal).
  cov(phi_i, phi_j) = variance du bruit commun ; var(phi_i) - cov = bruit propre du satellite.

    python3 pll_commun.py <if_raw8.bin> <trk.log> <t0_capture> <durée> <ch_rf> <bande_pll> G12 G13 ...
"""
import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "../../third_party/PocketSDR-master/PocketSDR/python"))
import raw8                                    # noqa: E402
import sdr_code                                # noqa: E402

FS = raw8.FS
FL1 = 1575.42e6
CHIP = 1.023e6
T = 1e-3
NS = int(T * FS)
B_DLL = 0.5
FI = float(os.environ.get("FI", "0"))   # fréquence intermédiaire (Hz) en échantillons, ex. LO décalé


def doppler_from_log(log, t0, sat):
    best = None
    for l in open(log):
        if l.startswith("$CH,"):
            f = l.split(",")
            if f[4] == sat and abs(float(f[1]) - t0) < 1.0:
                best = float(f[10])
    return best


def acquire(z, code, fd):
    """Phase de code (échantillons) par corrélation FFT sur 10 ms, Doppler fixé ; signe testé."""
    n = np.arange(NS * 10)
    best = (0, None, None)
    for sgn in (1, -1):
        bb = z[: NS * 10] * np.exp(-2j * np.pi * (FI + sgn * fd) * n / FS)
        rep = code[(np.floor(np.arange(NS) / FS * CHIP).astype(int)) % 1023]
        R = np.zeros(NS)
        F = np.conj(np.fft.fft(rep))
        for k in range(10):
            R += np.abs(np.fft.ifft(np.fft.fft(bb[k * NS:(k + 1) * NS]) * F)) ** 2
        k = int(np.argmax(R))
        if R[k] > best[0]:
            best = (R[k], sgn, k)
    return best[1], best[2]


def track(path, rfch, t0, dur, code, fd, sgn, cs, bpll):
    """Costas 3e ordre (Bn = bpll) + DLL lente aidée par la porteuse ; renvoie (erreur cycles, |P|) par ms."""
    W = bpll / 0.7845
    f = FI + sgn * fd                 # fréquence porteuse dans les échantillons
    fc = CHIP * (1 + fd / FL1)        # fréquence de code
    phase, err_prev, acc = 0.0, 0.0, 0.0
    cp = (-cs * CHIP / FS) % 1023     # phase de code (chips) au début de la tranche
    nblk = int(dur / T)
    out = np.zeros((nblk, 2), np.float32)
    nn = np.arange(NS)
    CH = 1.0
    buf, buf_t = None, None
    for k in range(nblk):
        tk = t0 + k * T
        if buf is None or tk + T > buf_t + CH - 1e-9:
            buf_t = tk
            buf = raw8.read(path, rfch, tk, CH + 0.01)
        i0 = int(round((tk - buf_t) * FS))
        bb = buf[i0:i0 + NS] * np.exp(-1j * (2 * np.pi * f * nn / FS + phase)).astype(np.complex64)
        ch = cp + nn * (fc / FS)
        P = np.dot(bb, code[np.floor(ch).astype(int) % 1023])
        E = np.dot(bb, code[np.floor(ch + 0.5).astype(int) % 1023])
        L = np.dot(bb, code[np.floor(ch - 0.5).astype(int) % 1023])
        err = np.arctan(P.imag / P.real) / (2 * np.pi) if P.real != 0 else 0.0   # Costas (cycles)
        acc += W ** 3 * err * T
        f += 2.4 * W * (err - err_prev) + 1.1 * W ** 2 * err * T + acc * T
        err_prev = err
        phase = (phase + 2 * np.pi * f * T) % (2 * np.pi)
        fc = CHIP * (1 + sgn * (f - FI) / FL1)           # aide porteuse
        e, l_ = abs(E), abs(L)
        d = (e - l_) / (e + l_) * 0.5 if e + l_ > 0 else 0.0
        cp = (cp + NS * fc / FS + 0.02 * d) % 1023
        out[k] = (err, abs(P))
    return out


def main():
    path, log = sys.argv[1], sys.argv[2]
    t0, dur, rfch, bpll = float(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5]), float(sys.argv[6])
    sats = sys.argv[7:]
    res = {}
    for s in sats:
        prn = int(s[1:])
        code = np.array(sdr_code.gen_code("L1CA", prn), dtype=np.float32)
        fd = doppler_from_log(log, t0, s)
        z = raw8.read(path, rfch, t0, 0.011)
        sgn, cs = acquire(z, code, fd)
        o = track(path, rfch, t0, dur, code, fd, sgn, cs, bpll)
        amp = o[:, 1]
        print(f"FI {FI:+.0f} Hz ; {s}: Doppler {fd:+.1f} Hz (signe {sgn:+d}), code {cs} éch ; |P| moyen {amp.mean():.0f}, "
              f"erreur PLL {np.degrees(np.std(o[1000:, 0] * 2 * np.pi)):.1f}° rms", flush=True)
        res[s] = o
    np.savez_compressed(os.path.join(HERE, f"pll_commun_{os.environ.get('TAG', '')}{int(t0)}s.npz"), **res)
    names = list(res)
    E = np.array([res[s][1000:, 0] * 360 for s in names])       # degrés, 1 s de convergence retirée
    for w in ((1, 5, 20) if len(names) > 1 else ()):
        Ew = np.array([np.convolve(e, np.ones(w) / w, mode="valid")[::w] for e in E])
        C = np.cov(Ew)
        off = C[~np.eye(len(names), dtype=bool)]
        print(f"moyenne {w:2d} ms : erreur par satellite {np.sqrt(np.diag(C)).round(1)}° rms ; "
              f"part commune sqrt(cov moyenne) = {np.sqrt(max(off.mean(), 0)):.1f}° ; "
              f"corrélation moyenne {np.mean(off / np.sqrt(np.outer(np.diag(C), np.diag(C)))[~np.eye(len(names), dtype=bool)]):.2f}")
    com = E.mean(axis=0)
    tt = t0 + 1 + np.arange(com.size) * T
    fig, ax = plt.subplots(2, 1, figsize=(14, 6), sharex=True)
    for s, e in zip(names, E):
        ax[0].plot(tt, np.convolve(e, np.ones(5) / 5, mode="same"), lw=0.4, label=s)
    ax[0].set_ylabel("erreur PLL (°, 5 ms)")
    ax[0].legend(fontsize=7)
    ax[1].plot(tt, np.convolve(com, np.ones(5) / 5, mode="same"), lw=0.5, color="k")
    ax[1].set_ylabel("moyenne des satellites (°)")
    ax[1].set_xlabel("temps dans la capture (s)")
    for a in ax:
        a.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, f"pll_commun_{os.environ.get('TAG', '')}{int(t0)}s.png"), dpi=110)


if __name__ == "__main__":
    main()
