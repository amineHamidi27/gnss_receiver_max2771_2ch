"""Genere sim1_rf_ch1_L1.asc et sim2_rf_ch2_L2L5.asc (entree RF + bias-tee d'antenne)."""
import numpy as np
from scipy.optimize import brentq
from ltasc import Sch

C1V = 470e-12  # DC block

def zout_ideal(f, L, C2, C1=C1V):
    """impedance vue depuis la broche LNA vers la source 50 ohm (reseau ideal)."""
    w = 2*np.pi*f
    Zs = 50 + 1/(1j*w*C1)
    Zp = 1/(1/Zs + 1j*w*C2)
    return 1j*w*L + Zp

def gamma(f, Zin, L, C2, C1=C1V):
    w = 2*np.pi*f
    Zl = 1j*w*L + Zin
    Zt = 1/(1/Zl + 1j*w*C2) + 1/(1j*w*C1)
    return (Zt-50)/(Zt+50)

def conj_match(f0, L, C2):
    Zi = np.conj(zout_ideal(f0, L, C2))
    return Zi.real, -1/(2*np.pi*f0*Zi.imag)       # R, C (serie)

def rl10(f0, L, C2):
    R, C = conj_match(f0, L, C2)
    w = 2*np.pi*f0
    g = lambda k: abs(gamma(f0, k*R + 1/(1j*w*C), L, C2)) - 10**(-10/20)
    k = brentq(g, 1.0, 20.0)
    return k*R, C

CFG = {
 'ch1': dict(
    file='sim1_rf_ch1_L1.asc', band='L1', f0=1575.42e6, L=5.6e-9, C2=1.7e-12,
    names=dict(J='J1', C1='C1', C2='C2', L='L1', LB='L4', FB='FB1', Ca='C15', Cb='C19', Cc='C44', U='U1 LNAIN_HI (pin 19)', V5='V5'),
    LBv=68e-9, freqs=[('L1', 1575.42e6), ('B1', 1561.098e6), ('G1', 1602.0e6)],
    fit=dict(R=37.17, L=0.0, C=2.17e-12),
    fit_txt='ajuste sur la courbe toc03 du datasheet (RL~10 dB sur 1.2-1.6 GHz)',
    case4='RL = 10 dB a f0 (R x k)', title='CH1 / L1 (J1 -> LNAIN_HI de U1)'),
 'ch2': dict(
    file='sim2_rf_ch2_L2L5.asc', band='L2', f0=1227.60e6, L=8.4e-9, C2=1.1e-12,
    names=dict(J='J4', C1='C3', C2='C4', L='L3', LB='L2', FB='FB2', Ca='C14', Cb='C43', Cc='C45', U='U2 LNAIN_LO (pin 20)', V5='V5'),
    LBv=68e-9, freqs=[('L2', 1227.60e6), ('L5', 1176.45e6), ('E5b', 1207.14e6), ('B3I', 1268.52e6)],
    fit=dict(R=36.65, L=2.2e-9, C=2.55e-12),
    fit_txt='ajuste sur la courbe toc07 du datasheet (dip -22 dB vers 1.10 GHz)',
    case4='conj. a 1176.45 MHz (L5)', title='CH2 / L2-L5 (J4 -> LNAIN_LO de U2)'),
}

def build(key):
    c = CFG[key]; n = c['names']
    f0 = c['f0']; L = c['L']; C2 = c['C2']
    R1, C1_ = conj_match(f0, L, C2)
    cases = {}
    # case: (par, cp_choke, Rin, Lin, Cin)
    cases[1] = (0, 1e-15, R1, 1e-12, C1_)
    cases[2] = (1, 0.1e-12, R1, 1e-12, C1_)
    cases[3] = (1, 0.1e-12, c['fit']['R'], max(c['fit']['L'], 1e-12), c['fit']['C'])
    if key == 'ch1':
        Rk, Ck = rl10(f0, L, C2); cases[4] = (1, 0.1e-12, Rk, 1e-12, Ck)
    else:
        R4, C4 = conj_match(1176.45e6, L, C2); cases[4] = (1, 0.1e-12, R4, 1e-12, C4)
    cases[5] = (1, 0.05e-12, R1, 1e-12, C1_)
    cases[6] = (1, 0.2e-12, R1, 1e-12, C1_)
    cases[7] = (1, 0.4e-12, R1, 1e-12, C1_)
    s = Sch(key)
    Y = 96; YB = -352; YT = 480
    # ------------------------------------------------------------ titre
    s.text(-416, -640, 'Sim %s : entree RF %s + bias-tee antenne (PCB reel : J -> C serie -> C shunt -> L serie -> LNA)' % ('1' if key == 'ch1' else '2', c['title']), 3)
    s.text(-416, -592, 'Source 1 V AC + Rs=50 ohm (port SMA). S11: RL = -20log|2V(%s)-1|. Transmission = puissance dans Rin / puissance disponible (dB).' % n['J'])
    s.text(-416, -560, 'Modele LNA = Rin + Lin + Cin en serie (impedance non donnee par Maxim). cas 1,2 : conjuguee du reseau (adaptation parfaite a f0 = hypothese).')
    s.text(-416, -528, 'cas 3 : %s ; cas 4 : %s ; cas 5-7 : Cp de la self de choc 0.05/0.2/0.4 pF.' % (c['fit_txt'], c['case4']))
    s.text(-416, -496, 'Parasites (cas>=2) : ESL des condensateurs, Q=35 des selfs d\'adaptation, Cp de la self 68 nH (SRF~2 GHz), ferrite generique 600 ohm@100MHz.')
    # ------------------------------------------------------------ chaine RF principale
    V1p, V1m = s.vsrc('voltage', 'V1', 'AC 1', -400, Y, nodes=['src', '0'])
    s.flag(*V1m, '0')
    Rl, Rr = s.hser('res', 'Rs', '50', -352, Y, nodes=['src', n['J']])
    s.wire(V1p[0], V1p[1], Rl[0], Rl[1])
    s.flag(Rl[0], Rl[1], 'src')
    xj = Rr[0] + 32
    s.wire(*Rr, xj, Y); s.flag(xj, Y, n['J'])
    Cl, Cr = s.hser('cap', n['C1'], '470p', xj + 48, Y, nodes=[n['J'], 'a1']); s.wire(xj, Y, *Cl)
    El, Er = s.hser('ind', 'Lc1', '{par*0.4n+1p}', Cr[0] + 32, Y, nodes=['a1', 'n2']); s.wire(*Cr, *El)
    xn = Er[0] + 48; s.wire(*Er, xn, Y); s.flag(xn, Y, 'n2')
    # C2 shunt
    t, b = s.vsh('ind', 'Lc2', '{par*0.3n+1p}', xn, Y, nodes=['n2', 'a2'])
    t2, b2 = s.vsh('cap', n['C2'], '%.2gp' % (C2*1e12), xn, b[1] + 16, nodes=['a2', '0']); s.wire(*b, *t2); s.flag(*b2, '0')
    Ll, Lr = s.hser('ind', n['L'], '%.3gn' % (L*1e9), xn + 64, Y, nodes=['n2', 'a3']); s.wire(xn, Y, *Ll)
    Ql, Qr = s.hser('res', 'RL' + n['L'][1:], '{par*%.2f+1m}' % (2*np.pi*f0*L/35), Lr[0] + 32, Y, nodes=['a3', 'lna']); s.wire(*Lr, *Ql)
    xl = Qr[0] + 32; s.wire(*Qr, xl, Y); s.flag(xl, Y, 'lna')
    Rinl, Rinr = s.hser('res', 'Rin', '{Rin}', xl + 48, Y, nodes=['lna', 'z1']); s.wire(xl, Y, *Rinl)
    Linl, Linr = s.hser('ind', 'Lin', '{Lin}', Rinr[0] + 32, Y, nodes=['z1', 'z2']); s.wire(*Rinr, *Linl)
    ct, cb = s.vsh('cap', 'Cin', '{Cin}', Linr[0], Y, nodes=['z2', '0']); s.wire(*Linr, *ct); s.flag(*cb, '0')
    fl1, fl2 = s.vsh('res', 'Rfl', '1G', Linr[0] + 96, Y, nodes=['z2', '0']); s.wires(Linr, (Linr[0] + 96, Y)); s.flag(*fl2, '0')
    s.text(xl - 64, Y + 192, 'Modele LNA : Rin + Lin + Cin (voir .param) ; Rfl 1G = simple chemin DC (evite un noeud flottant)')
    s.text(-176, Y + 320, 'Ref. %s' % n['U'])
    # ------------------------------------------------------------ branche bias (antenne)
    s.wire(xj, Y, xj, YB)
    Bl, Br = s.hser('ind', n['LB'], '68n', xj + 48, YB, nodes=[n['J'], 'b1']); s.wire(xj, YB, *Bl)
    Rbl, Rbr = s.hser('res', 'RL' + n['LB'][1:], '2', Br[0] + 32, YB, nodes=['b1', 'vb']); s.wire(*Br, *Rbl)
    # Cp en parallele sur self+R
    ycp = YB - 96
    s.wires((Bl[0], YB), (Bl[0], ycp)); cpl, cpr = s.hser('cap', 'Cp' + n['LB'][1:], '{cpch}', Bl[0] + 64, ycp, nodes=[n['J'], 'vb'])
    s.wire(Bl[0], ycp, *cpl); s.wires(cpr, (Rbr[0], ycp), (Rbr[0], YB))
    xv = Rbr[0] + 32; s.wire(*Rbr, xv, YB); s.flag(xv, YB, 'vb')
    # trois condensateurs de decouplage avec ESL / ESR
    xs = xv + 64; xlast = xs
    caps = [(n['Ca'], '100p', '0.4n', '0.15'), (n['Cb'], '0.1u', '0.6n', '0.05'), (n['Cc'], '10u', '1n', '0.01')]
    prev = (xv, YB)
    for i, (nm, val, esl, esr) in enumerate(caps):
        x = xs + 96*i
        s.wire(prev[0], YB, x, YB)
        e1, e2 = s.vsh('ind', 'Ls_' + nm, '{par*%s+1p}' % esl, x, YB, nodes=['vb' if i == 0 else 'vb', 'e%d' % i])
        r1, r2 = s.vsh('res', 'Rs_' + nm, '{par*%s+1m}' % esr, x, e2[1] + 16, nodes=['e%d' % i, 'f%d' % i]); s.wire(*e2, *r1)
        k1, k2 = s.vsh('cap', nm, val, x, r2[1] + 16, nodes=['f%d' % i, '0']); s.wire(*r2, *k1); s.flag(*k2, '0')
        prev = (x, YB); xlast = x
    # ferrite generique
    xf = xlast + 80; s.wire(xlast, YB, xf, YB)
    Fl, Fr = s.hser('res', 'Rdc_' + n['FB'], '0.2', xf, YB, nodes=['vb', 'fa'])
    xa = Fr[0] + 32; s.wire(*Fr, xa, YB)
    xb = xa + 144
    rows = [YB, YB + 80, YB + 160]
    # Rp, Lp, Cp en parallele entre xa et xb
    a = s.hser('res', 'Rp_' + n['FB'], '900', xa, rows[0], nodes=['fa', 'fb']); s.wire(a[1][0], a[1][1], xb, rows[0])
    b_ = s.hser('ind', 'Lp_' + n['FB'], '1.4u', xa, rows[1], nodes=['fa', 'fb']); s.wire(b_[1][0], b_[1][1], xb, rows[1])
    c_ = s.hser('cap', 'Cp_' + n['FB'], '0.15p', xa, rows[2], nodes=['fa', 'fb']); s.wire(c_[1][0], c_[1][1], xb, rows[2])
    s.wires((xa, rows[0]), (xa, rows[1]), (xa, rows[2])); s.wires((xb, rows[0]), (xb, rows[1]), (xb, rows[2]))
    xv5 = xb + 80; s.wire(xb, rows[0], xv5, rows[0])
    v5p, v5m = s.vsrc('voltage', 'V5', 'DC 5 AC 0', xv5, rows[0], nodes=['fb', '0']); s.flag(*v5m, '0')
    s.flag(xv5, rows[0], 'vusb')
    s.text(xv + 16, YB - 64, 'Condensateurs : ESL/ESR de 0402/0603/0805 typiques (hypothese)')
    s.text(xa - 16, YB + 224, 'Ferrite %s generique 0603 : 0.2 ohm DC + (900 ohm || 1.4 uH || 0.15 pF) ~ 600 ohm @100 MHz' % n['FB'])
    s.text(xv5 - 48, rows[0] - 48, '+5 V USB (AC=0)')
    s.text(xj + 32, YB - 160, 'Self de choc %s 68 nH (+ R serie 2 ohm, Cp en //)' % n['LB'])
    # ------------------------------------------------------------ banc d'impedance de la self de choc
    Yz = 560
    s.text(-416, Yz - 96, 'Banc : |Z| de la self de choc %s seule (source de courant 1 A AC -> V(zl) = Z). Montre la resonance propre (SRF).' % n['LB'])
    Ip, Im = s.vsrc('current', 'I1', 'AC 1', -400, Yz, nodes=['zl', '0']); s.flag(*Im, '0')
    s.wire(Ip[0], Ip[1], -272, Yz); s.flag(-272, Yz, 'zl')
    Zl, Zr = s.hser('ind', 'Lz', '68n', -224, Yz, nodes=['zl', 'z3']); s.wire(-272, Yz, *Zl)
    Rzl, Rzr = s.hser('res', 'Rz', '2', Zr[0] + 32, Yz, nodes=['z3', '0']); s.wire(*Zr, *Rzl)
    s.flag(*Rzr, '0')
    yz2 = Yz - 64
    cl_, cr_ = s.hser('cap', 'Cpz', '{cpch}', Zl[0] + 64, yz2, nodes=['zl', '0'])
    s.wires((Zl[0], Yz), (Zl[0], yz2), cl_); s.wires(cr_, (Rzr[0], yz2), (Rzr[0], Yz))
    # ------------------------------------------------------------ directives
    D = []
    D.append('.param case=1')
    D.append('.param par=table(case,1,0,2,1,3,1,4,1,5,1,6,1,7,1)')
    D.append('.param cpch=table(case,' + ','.join('%d,%.4g' % (k, v[1]) for k, v in cases.items()) + ')')
    D.append('.param Rin=table(case,' + ','.join('%d,%.5g' % (k, v[2]) for k, v in cases.items()) + ')')
    D.append('.param Lin=table(case,' + ','.join('%d,%.4g' % (k, v[3]) for k, v in cases.items()) + ')')
    D.append('.param Cin=table(case,' + ','.join('%d,%.5g' % (k, v[4]) for k, v in cases.items()) + ')')
    D.append('.step param case 1 7 1')
    D.append('.ac dec 400 0.8Gig 2.2Gig')
    for tag, f in c['freqs']:
        fs = '%.6gMeg' % (f/1e6)
        D.append('.meas AC rl_%s FIND 1/mag(2*V(%s)-1) AT %s' % (tag, n['J'].lower(), fs))
        D.append('.meas AC tg_%s FIND mag(I(Rin))*sqrt(200*Rin) AT %s' % (tag, fs))
        D.append('.meas AC lk_%s FIND mag(V(vb))/mag(V(%s)) AT %s' % (tag, n['J'].lower(), fs))
        D.append('.meas AC zc_%s FIND mag(V(zl)) AT %s' % (tag, fs))
    for fm in range(900, 2001, 100):
        D.append('.meas AC rlg_%d FIND 1/mag(2*V(%s)-1) AT %dMeg' % (fm, n['J'].lower(), fm))
        D.append('.meas AC tgg_%d FIND mag(I(Rin))*sqrt(200*Rin) AT %dMeg' % (fm, fm))
    D.append('.meas AC zpk MAX mag(V(zl))')
    D.append('.meas AC rlmin MAX 1/mag(2*V(%s)-1)' % n['J'].lower())
    # texte de directives (ligne par ligne)
    yd = 800
    s.text(-416, yd - 48, 'Directives SPICE (resultats .meas dans le .log : valeurs AC affichees en "dB" = 20log10 de la valeur reelle)')
    for i, d in enumerate(D):
        s.text(-416, yd + 32*i, d, directive=True)
    # parametres de reference pour le README
    info = dict(cases=cases, f0=f0)
    return s, info

if __name__ == '__main__':
    import sys, check_netlist
    for key in ('ch1', 'ch2'):
        s, info = build(key)
        path = CFG[key]['file']
        s.save(path)
        print(path, 'cases', {k: tuple('%.4g' % x for x in v) for k, v in info['cases'].items()})
        print('  verify:', check_netlist.verify(s, path) or 'OK')
