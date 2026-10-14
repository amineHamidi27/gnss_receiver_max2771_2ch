#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
diag_gnss.py - Diagnostic autonome d'une capture Pocket SDR / carte firmware_sdr.

Format attendu : INT8X2 (I,Q int8 entrelacés). Un fichier = un canal.

Tranche couche par couche :
  1) Santé des échantillons  (canal mort, saturation, offset DC, AGC)
  2) Spectre                 (où est l'énergie, interféreur CW, forme de bande)
  3) Présence de signal GPS  (acquisition C/A maison, parallel code phase)
     + micro-balayage de fs   -> détecte une erreur d'horloge TCXO/ADC
  4) Verdict par couche

Usage :
  python3 diag_gnss.py sch1.bin --fs 24 --fi 0 --prn 1-32
  python3 diag_gnss.py sch1.bin --fs 24 --ionly         # si Q mort (canal reel)
  python3 diag_gnss.py sch1.bin --fssweep               # cherche la vraie fs
"""
import sys, os, argparse
import numpy as np

# ---------------------------------------------------------------- C/A code
_TAPS = {1:(2,6),2:(3,7),3:(4,8),4:(5,9),5:(1,9),6:(2,10),7:(1,8),8:(2,9),
         9:(3,10),10:(2,3),11:(3,4),12:(5,6),13:(6,7),14:(7,8),15:(8,9),
         16:(9,10),17:(1,4),18:(2,5),19:(3,6),20:(4,7),21:(5,8),22:(6,9),
         23:(1,3),24:(4,6),25:(5,7),26:(6,8),27:(7,9),28:(8,10),29:(1,6),
         30:(2,7),31:(3,8),32:(4,9)}

def ca_code(prn):
    s1, s2 = _TAPS[prn]
    g1 = [1]*10; g2 = [1]*10; out = np.empty(1023, np.int8)
    for i in range(1023):
        out[i] = g1[9] ^ g2[s1-1] ^ g2[s2-1]
        fb1 = g1[2] ^ g1[9]
        fb2 = g2[1] ^ g2[2] ^ g2[5] ^ g2[7] ^ g2[8] ^ g2[9]
        g1 = [fb1] + g1[:9]
        g2 = [fb2] + g2[:9]
    return 1 - 2*out.astype(np.float32)        # 0/1 -> +1/-1

# ---------------------------------------------------------------- IO
def read_iq(path, nmax):
    raw = np.fromfile(path, np.int8, count=2*nmax).astype(np.float32)
    return raw[0::2], raw[1::2]                  # I, Q

def read_tag(path):
    t = path + ".tag"
    if not os.path.exists(t): return {}
    d = {}
    for ln in open(t):
        if "=" in ln:
            k, v = ln.split("=", 1); d[k.strip()] = v.strip()
    return d

# ---------------------------------------------------------------- 1) sante
def health(I, Q):
    print("\n=== 1) SANTE DES ECHANTILLONS ===")
    for name, c in (("I", I), ("Q", Q)):
        u = np.unique(c.astype(int))
        sat = 100*np.mean(np.abs(c) >= np.abs(c).max()) if c.std() else 0
        dead = c.std() < 0.2
        flag = "  <-- MORT/FIGE !!!" if dead else ""
        # NB: pour un ADC 2-bit, ~30% dans les bins +-3 est OPTIMAL, pas de l'ecretage.
        if not dead and sat > 45: flag += "  <-- SUR-CHARGE (>45%: AGC trop forte/interferer)"
        print(f"  {name}: mean={c.mean():+.2f}  std={c.std():.2f}  "
              f"niveaux={u[:6]}  sat={sat:4.1f}%{flag}")
    dcI, dcQ = abs(I.mean()), abs(Q.mean())
    if max(dcI, dcQ) > 0.5: print(f"  ! offset DC notable (I={I.mean():+.2f} Q={Q.mean():+.2f})")
    if Q.std() < 0.2:  print("  ! canal Q absent -> traitement complexe impossible (utiliser --ionly)")
    if I.std() < 0.2:  print("  ! canal I absent -> chaine morte")
    if 1.0 < I.std() < 3.0: print("  + AGC/quantif I plausible (signal RF present)")

# ---------------------------------------------------------------- 2) spectre
def spectrum(x, fs):
    print("\n=== 2) SPECTRE ===")
    n = min(len(x), 1<<20)
    X = np.fft.fftshift(np.fft.fft(x[:n]*np.hanning(n)))
    P = 20*np.log10(np.abs(X)+1e-9); P -= P.max()
    fr = np.linspace(-0.5, 0.5, n, endpoint=False)
    pk = np.argmax(P)
    print(f"  pic spectral : {fr[pk]*fs:+.3f} MHz (fraction fs={fr[pk]:+.3f})")
    # interféreur CW : un bin tres au-dessus de la mediane
    med = np.median(P)
    sharp = np.sum(P > med+25)
    if sharp < 5 and P.max()-np.partition(P, -50)[-50] > 20:
        print(f"  ! raie etroite forte a {fr[pk]*fs:+.3f} MHz -> interferer CW probable")
    # profil
    nb=24; st=n//nb
    print("  profil (max/tranche, dB sous pic):")
    for i in range(nb):
        v=P[i*st:(i+1)*st].max(); bar='#'*max(0,int((v+50)/2))
        print(f"    {fr[i*st+st//2]*fs:+6.2f} MHz {v:6.1f} {bar}")

# ---------------------------------------------------------------- 3) acquisition
def acquire(I, Q, fs_mhz, fi_mhz, prns, ionly, ms=4, dop=5000, dstep=250):
    fs = fs_mhz*1e6
    Ns = int(round(fs/1000.0))                   # echantillons / 1 ms
    nepoch = ms
    if ionly:
        x = I.astype(np.complex64)
    else:
        x = (I - 1j*Q).astype(np.complex64)   # I - jQ: the MAX2771 spectrum is mirrored: Pocket SDR reads INT8X2 files as I - jQ (sdr_rcv.c, 'Q-inverted')
    x = x - x.mean()                              # retire le DC (sinon faux pic a Doppler 0)
    need = Ns*nepoch
    if len(x) < need:
        nepoch = len(x)//Ns; need = Ns*nepoch
    x = x[:need]
    t = np.arange(Ns)/fs
    idx = (np.arange(Ns)*1023.0/Ns).astype(int) % 1023
    res = []
    for prn in prns:
        code = ca_code(prn)[idx]
        CODE = np.conj(np.fft.fft(code))
        best = 0.0; bestd = 0; bestfloor = 1.0
        for d in range(-dop, dop+1, dstep):
            car = np.exp(-2j*np.pi*(fi_mhz*1e6 + d)*t)
            acc = np.zeros(Ns)
            for e in range(nepoch):
                seg = x[e*Ns:(e+1)*Ns]*car
                acc += np.abs(np.fft.ifft(np.fft.fft(seg)*CODE))**2
            pk = int(np.argmax(acc)); mx = acc[pk]
            # plancher robuste : mediane en excluant +-1 chip autour du pic
            w = max(1, Ns//1023)
            mask = np.ones(Ns, bool); mask[max(0,pk-w):pk+w+1] = False
            fl = np.median(acc[mask])
            r = mx/(fl+1e-9)
            if r > best: best = r; bestd = d; bestfloor = fl
        res.append((prn, best, bestd, 0.0))
    return sorted(res, key=lambda r:-r[1])

def report_acq(res, label):
    print(f"\n=== 3) ACQUISITION  [{label}] ===")
    ratios = np.array([r[1] for r in res])
    med = np.median(ratios)                       # niveau "bruit" de la population PRN
    print(f"  mediane des ratios (plancher de bruit population) = {med:.2f}")
    print("  PRN   ratio   ratio/mediane   Doppler   (outlier net = vrai signal)")
    for prn, ratio, d, _ in res[:10]:
        rel = ratio/(med+1e-9)
        flag = "  <== SIGNAL" if (rel > 1.6 and ratio > 4.0) else ""
        print(f"  {prn:3d}   {ratio:6.2f}     {rel:5.2f}        {d:+5d} Hz{flag}")
    # vrai signal = au moins un PRN nettement au-dessus de la population
    sig = [(p,r,d) for p,r,d,_ in res if r/(med+1e-9) > 1.6 and r > 4.0]
    return res[0][1], med, sig

# ---------------------------------------------------------------- main
def parse_prns(s):
    out=[]
    for p in s.split(","):
        if "-" in p: a,b=p.split("-"); out+=list(range(int(a),int(b)+1))
        else: out.append(int(p))
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--fs", type=float, default=24.0)
    ap.add_argument("--fi", type=float, default=0.0)
    ap.add_argument("--prn", default="1-32")
    ap.add_argument("--ionly", action="store_true")
    ap.add_argument("--ms", type=int, default=4)
    ap.add_argument("--fssweep", action="store_true")
    ap.add_argument("--nmax", type=int, default=30_000_000)
    a = ap.parse_args()

    tag = read_tag(a.file)
    print(f"### DIAG {os.path.basename(a.file)} ###")
    if tag: print("  tag:", tag.get("FMT"), "F_S(tag)=", tag.get("F_S"),
                   "F_LO=", tag.get("F_LO"), "  (rappel: le tag peut mentir)")
    I, Q = read_iq(a.file, a.nmax)
    print(f"  {len(I)} echantillons charges  | analyse a fs={a.fs} MHz fi={a.fi} MHz "
          f"{'(I-only/reel)' if a.ionly else '(IQ complexe)'}")

    health(I, Q)
    x = I.astype(np.complex64) if a.ionly else (I-1j*Q)   # I - jQ (MAX2771 spectrum mirrored)
    spectrum(x, a.fs)

    prns = parse_prns(a.prn)
    if a.fssweep:
        print("\n=== 3) MICRO-BALAYAGE fs (detection erreur horloge) ===")
        for fs in [a.fs*(1+e) for e in (-2e-4,-1e-4,0,1e-4,2e-4)]:
            res = acquire(I, Q, fs, a.fi, prns[:8], a.ionly, ms=a.ms)
            print(f"  fs={fs:.5f} MHz -> meilleur ratio={res[0][1]:.2f} (PRN {res[0][0]})")
    else:
        res = acquire(I, Q, a.fs, a.fi, prns, a.ionly, ms=a.ms)
        top, med, sig = report_acq(res, f"fs={a.fs} fi={a.fi}")
        print("\n=== 4) VERDICT ===")
        sat = 100*np.mean(np.abs(I) >= np.abs(I).max()) if I.std() else 0
        if Q.std()<0.2 and not a.ionly:
            print("  -> Q mort : relance avec --ionly (canal reel).")
        if sat > 45:
            print(f"  -> ! SUR-CHARGE I {sat:.0f}% (>45%) : AGC trop forte ou interferer -> reduit la sensibilite.")
        if sig:
            print(f"  -> SIGNAL GPS PRESENT : PRN {[s[0] for s in sig]} se detachent. Chaine OK.")
        else:
            print(f"  -> AUCUN signal GPS : aucun PRN ne se detache (top {top:.1f} ~ mediane {med:.1f}).")
            print("     Causes a verifier dans l'ordre :")
            print("       a) pas de vraie vue ciel / antenne (test controle indispensable)")
            print("       b) horloge TCXO/ADC fausse -> relancer avec --fssweep")
            print("       c) interferer fort (cf. spectre + saturation) qui ecrase le GNSS")
            print("       d) mauvaise bande : sch1->L1CA, sch2->L5 (pocket_acq)")

if __name__ == "__main__":
    main()
