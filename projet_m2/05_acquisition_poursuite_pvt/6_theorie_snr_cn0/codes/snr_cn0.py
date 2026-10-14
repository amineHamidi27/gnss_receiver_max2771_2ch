#!/usr/bin/env python3
"""Cours 5, partie 6 : SNR, C/N0, Eb/N0 et Shannon-Hartley, verifies sur nos mesures.
Lit la poursuite de notre chaine (data/acq_261012/maison/G*.mat, prompt I/Q toutes les 1 ms).

- C/N0 (dB-Hz) -> SNR dans une bande B : SNR = C/N0 - 10 log10(B)
- integration coherente de N ms (dans un meme bit de 20 ms) : SNR(N) = C/N0 x N T  (+10 log10 N dB)
  mesure : SNR = <I>^2 / (2 var(Q)) sur les sommes de N corrélateurs P (PLL verrouillee, bits retires)
- Eb/N0 des bits de navigation (50 bit/s) = C/N0 - 10 log10(50)
- Shannon-Hartley : R < B log2(1 + SNR) ; en bande infinie, R < (C/N0) / ln 2
"""
import os, glob, math, numpy as np, scipy.io as sio, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy.special import erfc
here = os.path.dirname(os.path.abspath(__file__)); out = os.path.join(here, "..")
S = [sio.loadmat(f, squeeze_me=True)["S"] for f in sorted(glob.glob(os.path.join(here, "../../../../data/acq_261012/maison/G*.mat")))]
S = [{k: s[k].item() for k in s.dtype.names} for s in S]
S.sort(key=lambda s: -np.nanmean(s["cn0"]))
Ns = [1, 2, 4, 5, 10, 20]
lines = []
fig, ax = plt.subplots(figsize=(9, 5.5))
for i, s in enumerate(S):
    cn0 = np.mean(s["cn0"][~np.isnan(s["cn0"])][2:])            # dB-Hz (estimateur des moments, 1 s)
    off = int(s["bitoff"]); I = s["I"]; Q = s["Q"]
    k0 = 3000 + ((off - 3000) % 20)                               # debut d'un bit apres l'accrochage
    nb = (len(I) - k0) // 20
    Ib = I[k0:k0 + 20 * nb].reshape(nb, 20); Qb = Q[k0:k0 + 20 * nb].reshape(nb, 20)
    sgn = np.sign(Ib.sum(1, keepdims=True))                       # retire le bit de navigation
    meas = []
    for N in Ns:
        Ia = (Ib * sgn).reshape(nb, 20 // N, N).sum(2).ravel(); Qa = (Qb * sgn).reshape(nb, 20 // N, N).sum(2).ravel()
        meas.append(10 * np.log10(np.mean(Ia) ** 2 / (2 * np.var(Qa))))   # A^2/(2 sigma^2), comme C/N0 x T
    th = [cn0 + 10 * np.log10(N * 1e-3) for N in Ns]
    ax.plot(Ns, meas, "o", color=plt.cm.tab10(i), label=f"G{int(s['prn']):02d} mesure (C/N0 {cn0:.1f})")
    ax.plot(Ns, th, "-", color=plt.cm.tab10(i), lw=1)
    ebn0 = cn0 - 10 * np.log10(50)
    lines.append((int(s["prn"]), cn0, cn0 - 10 * np.log10(4.2e6), cn0 - 10 * np.log10(12e6), meas[0], th[0], meas[-1], th[-1],
                  ebn0, 0.5 * erfc(math.sqrt(10 ** (ebn0 / 10))), 10 ** (cn0 / 10) / math.log(2)))
ax.set_xscale("log"); ax.set_xticks(Ns); ax.set_xticklabels(Ns); ax.grid(alpha=.3)
ax.set_xlabel("integration coherente N (ms), dans un bit de navigation"); ax.set_ylabel("SNR apres correlation (dB)")
ax.set_title("Gain d'integration : mesure (points) et theorie C/N0 x N T (traits)")
ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(os.path.join(out, "snr_integration.png"), dpi=110)

with open(os.path.join(out, "snr_cn0.txt"), "w") as f:
    f.write("PRN  C/N0   SNR 4,2 MHz  SNR 12 MHz  SNR 1 ms mes/th   SNR 20 ms mes/th   Eb/N0 (50 b/s)  BER BPSK      Shannon (C/N0)/ln2\n")
    for p, c, s42, s12, m1, t1, m20, t20, e, ber, cap in lines:
        f.write(f"G{p:02d}  {c:4.1f}   {s42:6.1f} dB   {s12:6.1f} dB   {m1:5.1f} / {t1:5.1f}    {m20:5.1f} / {t20:5.1f}     {e:5.1f} dB        {ber:9.1e}     {cap/1e3:6.1f} kbit/s\n")
print(open(os.path.join(out, "snr_cn0.txt")).read())
