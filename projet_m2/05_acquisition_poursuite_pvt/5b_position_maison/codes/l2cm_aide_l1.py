#!/usr/bin/env python3
"""Poursuite GPS L2CM (voie CH2) aidee par notre poursuite L1 C/A (voie CH1), meme capture du 12/10.

Les deux MAX2771 partagent le TCXO : le Doppler L2 vaut le Doppler L1 x 1227,6/1575,42 (+ un petit ecart
df estime au depart puis suivi par une FLL). L'heure d'emission tx(t) connue par L1 donne la phase du
code L2CM (10 230 chips, 20 ms, aligne sur le temps GPS). Il ne reste qu'a mesurer le retard L2 - L1,
b(t) (ionosphere + ecart entre voies), avec des correlateurs E/P/L a +-0,5 chip (chips a 1,023 MHz,
CM entrelace avec des zeros a la place de CL), integres 20 ms sur une periode de code (un symbole CNAV),
puis cumules en puissance sur 1 s. b est corrige chaque seconde (DLL a 1 Hz).

Usage : python3 l2cm_aide_l1.py PRN      -> data/acq_261012/maison/L2_Gxx.npz (hors Git)
"""
import os, sys, glob, numpy as np, scipy.io as sio
here = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(here, "../../../..")
sys.path.insert(0, os.path.join(R, "third_party/PocketSDR-master/PocketSDR/python"))
import sdr_code
FS = 12e6; K = 1227.6 / 1575.42; RC = 1.023e6; TCM = 0.02
F2 = os.path.join(R, "data/acq_261012/ch2_L2_12MHz_245s.bin")
prn = int(sys.argv[1])

# ---- L1 : heure d'emission tx(t) (meme construction que pvt_maison.py) et Doppler ----
s = sio.loadmat(os.path.join(R, f"data/acq_261012/maison/G{prn:02d}.mat"), squeeze_me=True)["S"]
s = {k: s[k].item() for k in s.dtype.names}
t, dop, lock = s["t"], np.nan_to_num(s["dop"]), s["lock"]
st = np.atleast_1d(s["sf_start"]).astype(int) - 1; tows = np.atleast_1d(s["sf_tow"])
M0 = 1000 + int(s["bitoff"]) + 20 * st[0]; tx0 = tows[0] - 6.0
m = np.arange(1, len(t)); txg = tx0 + (m - M0) * 1e-3; tg = t[m - 1]     # tx au debut de chaque periode de code L1
ok = np.isfinite(tg)
tg, txg = tg[ok], txg[ok]
def tx_of(T): return np.interp(T, tg, txg)
def T_of(tx): return np.interp(tx, txg, tg)
def dop_of(T): return np.interp(T, t, dop)

code = sdr_code.gen_code_L2CM(prn).astype(np.float32)                 # 20 460 chips (CM, 0, CM, 0, ...)
x8 = np.memmap(F2, dtype=np.int8, mode="r")
def read(n0, n):
    r = np.asarray(x8[2*n0:2*(n0+n)], dtype=np.float32)
    return r[0::2] - 1j * r[1::2]                                       # I - jQ, comme read_gnss.m

def replica(T0, T1, n0, n, b, shift=0.0):
    """Code L2CM sur les echantillons n0..n0+n, debut de periode de code a T0, suivant a T1."""
    ts = (n0 + np.arange(n)) / FS
    ph = ((ts - T0) / (T1 - T0) + shift / 20460) * 20460                # chips depuis le debut de la periode
    return code[np.floor(ph).astype(np.int64) % 20460]

# ---- acquisition fine : decalage de code b et ecart de frequence df, FFT sur 3 periodes ----
Tst = tg[0] + 2.0
best = None
for sgn in (1, -1):
    for df in np.arange(-15, 16, 5):     # voies sur le meme TCXO : df ~ 0 ; la FLL a produit carre est ambigue a 25 Hz pres
        acc = 0
        for j in range(3):
            n0 = int(round((Tst + j * TCM) * FS)); n = 240000
            tt = np.arange(n) / FS; f2 = sgn * K * dop_of(n0 / FS) + df
            y = read(n0, n) * np.exp(-2j * np.pi * f2 * tt)
            tx = tx_of(n0 / FS); k0 = np.floor(tx / TCM)
            r = replica(T_of(k0 * TCM), T_of((k0 + 1) * TCM), n0, n, 0.0)
            acc = acc + np.abs(np.fft.ifft(np.fft.fft(y) * np.conj(np.fft.fft(r)))) ** 2
        k = int(np.argmax(acc)); pk = acc[k] / np.median(acc)
        if best is None or pk > best[0]: best = (pk, sgn, df, k)
pk, sgn, df, k = best
df = float(np.clip(df, -10, 10))
b = (k if k < 120000 else k - 240000) / FS                             # L2 en retard sur L1 de b (s)
print(f"G{prn:02d} L2CM : pic/mediane {pk:.0f}, signe Doppler {sgn:+d}, df {df:+.0f} Hz, b {b*1e9:.0f} ns")

# ---- poursuite : une periode de code (20 ms) par iteration ----
dE = 0.5; noise_shift = 7000.0                                          # E/L a +-0,5 chip ; correlateur de bruit loin du pic
out = dict(T=[], b=[], cn0=[], df=[], lk=[])
acc = np.zeros(4); nacc = 0; Pprev = None; phase = 0.0; fll = []
kc = np.floor((tx_of(Tst) - b) / TCM) + 1
Tend = tg[-1] - 0.1 if len(sys.argv) < 3 else Tst + float(sys.argv[2])   # 2e argument : duree de test (s)
while True:
    T0 = T_of(kc * TCM + b); T1 = T_of((kc + 1) * TCM + b)              # debut et fin de la periode de code L2 (fichier)
    if T1 > Tend: break
    n0 = int(np.ceil(T0 * FS)); n = int(np.ceil(T1 * FS)) - n0
    f2 = sgn * K * dop_of((T0 + T1) / 2) + df
    tt = (n0 + np.arange(n)) / FS - T0
    y = read(n0, n) * np.exp(-2j * np.pi * (phase + f2 * tt))
    phase = (phase + f2 * (T1 - T0)) % 1.0
    E = y @ replica(T0, T1, n0, n, b, +dE); P = y @ replica(T0, T1, n0, n, b, 0.0)   # shift > 0 : replique en avance
    L = y @ replica(T0, T1, n0, n, b, -dE); Nn = y @ replica(T0, T1, n0, n, b, noise_shift)
    acc += np.abs([E, P, L, Nn]) ** 2; nacc += 1
    if Pprev is not None:                                               # FLL a produit carre (insensible aux symboles)
        z = (P * np.conj(Pprev)) ** 2; fll.append(np.angle(z) / 2 / (2 * np.pi * TCM))
    Pprev = P
    if nacc == 50:                                                      # chaque seconde : DLL et C/N0
        pE, pP, pL, pN = acc / nacc
        aE, aL = np.sqrt(max(pE - pN, 0)), np.sqrt(max(pL - pN, 0))
        tau = 0.5 * (aL - aE) / (aE + aL) if aE + aL > 0 else 0.0      # chips, > 0 : signal plus tard que la replique
        cn0 = 10 * np.log10(max(pP - pN, 1e-9) / pN / TCM)
        b += tau / RC
        df = float(np.clip(df + 0.5 * np.median(fll), -10, 10)); fll = []   # meme TCXO : df reste pres de 0 (G10 s'accrochait a -25 Hz)
        out["T"].append(T1); out["b"].append(b); out["cn0"].append(cn0); out["df"].append(df)
        out["lk"].append(float(np.mean(lock[max(0, int(T1 * 1000) - 1000):int(T1 * 1000)])))
        acc[:] = 0; nacc = 0
    kc += 1
o = {k: np.array(v) for k, v in out.items()}
np.savez(os.path.join(R, f"data/acq_261012/maison/L2_G{prn:02d}.npz"), prn=prn, sgn=sgn, **o)
print(f"G{prn:02d} : {len(o['T'])} s, C/N0 L2 moyen {np.mean(o['cn0']):.1f} dB-Hz, b {o['b'][0]*1e9:.0f} -> {o['b'][-1]*1e9:.0f} ns, df {o['df'][-1]:+.1f} Hz")
