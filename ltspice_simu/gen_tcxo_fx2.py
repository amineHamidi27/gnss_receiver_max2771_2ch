"""sim4_tcxo_distribution.asc et sim5_fx2_crystal.asc"""
import numpy as np
from ltasc import Sch
import check_netlist

def build_tcxo():
    s = Sch('tcxo')
    s.text(-416, -420, 'Sim 4 : distribution de l\'horloge TCXO1 24 MHz vers XTAL de U1 (via C8 10 nF) et U2 (via C12 10 nF), et vers J2 (SMA, souvent ouvert)', 3)
    s.text(-416, -372, 'TCXO modele = sinusoide ecretee (+-0.4 V, soit 0.8 Vpp a vide) derriere Rtc (impedance de sortie, HYPOTHESE 50 ohm, sensibilite 100 ohm). Rser = 22 ohm optionnel (essai de l\'utilisateur).')
    s.text(-416, -340, 'Entree XTAL du MAX2771 = Cx || Rx (HYPOTHESE : 3 pF || 10 kohm ; le datasheet ne donne pas l\'impedance). J2 : 1 pF de connecteur ouvert, ou cable vers instrument 50 ohm.')
    s.text(-416, -308, 'Critere datasheet MAX2771 : niveau de reference >= 0.5 Vp-p (sinus). Mesures PP sur la fin de la simulation (regime etabli).')
    Y = 0
    p, m = s.vsrc('bv', 'Btcxo', 'V=limit(0.55*sin(2*pi*24Meg*time),-0.4,0.4)', -400, Y, nodes=['e', '0']); s.flag(*m, '0')
    s.text(-448, Y - 64, 'TCXO1 : sinus ecretee 0.8 Vpp')
    r = s.hser('res', 'Rtc', '{Rtc}', -352, Y, nodes=['e', 'o']); s.wire(p[0], p[1], r[0][0], r[0][1])
    r2 = s.hser('res', 'Rser', '{Rser}', r[1][0] + 32, Y, nodes=['o', 'pllclk']); s.wire(*r[1], *r2[0])
    xn = r2[1][0] + 48; s.wire(*r2[1], xn, Y); s.flag(xn, Y, 'pllclk')
    s.text(xn - 32, Y - 48, 'net PLL_CLK')
    # vers U1 (haut) et U2 (bas) et J2 (milieu)
    y1, y2 = -208, 224
    s.wires((xn, Y), (xn, y1)); s.wires((xn, Y), (xn, y2))
    for yy, nm, cn, xt in ((y1, 'C8', 'x1', 'xtal1'), (y2, 'C12', 'x2', 'xtal2')):
        c = s.hser('cap', nm, '10n', xn + 32, yy, nodes=['pllclk', xt]); s.wire(xn, yy, *c[0])
        xp = c[1][0] + 48; s.wire(*c[1], xp, yy); s.flag(xp, yy, xt)
        t, b = s.vsh('cap', 'Cx' + nm[1:], '{Cx}', xp, yy, nodes=[xt, '0']); s.flag(*b, '0')
        xr = xp + 96; s.wire(xp, yy, xr, yy)
        t, b = s.vsh('res', 'Rx' + nm[1:], '{Rx}', xr, yy, nodes=[xt, '0']); s.flag(*b, '0')
        s.text(xp - 16, yy - 64, 'entree XTAL %s' % ('U1' if nm == 'C8' else 'U2'))
    # J2
    xj = xn + 32
    s.wire(xn, Y, xj + 48, Y)
    t, b = s.vsh('cap', 'Cj2', '1p', xj + 48, Y, nodes=['pllclk', '0']); s.flag(*b, '0')
    t, b = s.vsh('res', 'Rj2', '{Rj2}', xj + 160, Y, nodes=['pllclk', '0']); s.wire(xj + 48, Y, xj + 160, Y); s.flag(*b, '0')
    s.text(xj + 32, Y + 112, 'J2 : Rj2 = 1G (ouvert) ou 50 ohm (cable)')
    D = []
    D.append('.param case=1')
    D.append('.param Rj2=table(case,1,1G,2,50,3,1G,4,50,5,1G,6,50,7,1G,8,50,9,1G,10,1G)')
    D.append('.param Rser=table(case,1,1m,2,1m,3,22,4,22,5,1m,6,1m,7,22,8,22,9,1m,10,22)')
    D.append('.param Rtc=table(case,1,50,2,50,3,50,4,50,5,100,6,100,7,100,8,100,9,50,10,50)')
    D.append('.param Rx=table(case,1,10k,2,10k,3,10k,4,10k,5,10k,6,10k,7,10k,8,10k,9,2k,10,2k)')
    D.append('.param Cx=table(case,1,3p,2,3p,3,3p,4,3p,5,3p,6,3p,7,3p,8,3p,9,6p,10,6p)')
    D.append('.step param case 1 10 1')
    D.append('.tran 0 2u 0 0.1n')
    D.append('.meas TRAN v1pp PP V(xtal1) FROM=1.5u TO=2u')
    D.append('.meas TRAN v2pp PP V(xtal2) FROM=1.5u TO=2u')
    D.append('.meas TRAN vjpp PP V(pllclk) FROM=1.5u TO=2u')
    D.append('.meas TRAN v1rms RMS V(xtal1) FROM=1.5u TO=2u')
    for i, d in enumerate(D): s.text(-416, 400 + 32*i, d, directive=True)
    return s

CRY = dict(C0=3e-12, Cm=10e-15, Rm=40.0, CL=12e-12)
def build_fx2():
    s = Sch('fx2')
    C0, Cm, Rm, CL = CRY['C0'], CRY['Cm'], CRY['Rm'], CRY['CL']
    fs = 24e6/np.sqrt(1 + Cm/(C0 + CL)); Lm = 1/((2*np.pi*fs)**2*Cm)
    s.text(-416, -420, 'Sim 5 : oscillateur de Pierce du FX2LP (U3) - quartz XTAL1 24 MHz CL=12 pF, C21 = C22 = 12 pF', 3)
    s.text(-416, -372, 'Quartz (modele typique 24 MHz fondamental, HYPOTHESE) : C0 = 3 pF, Cm = 10 fF, Rm = 40 ohm, Lm = %.4g mH (calcule pour que f = 24.000000 MHz exactement avec CL = 12 pF).' % (Lm*1e3))
    s.text(-416, -340, 'Amplificateur = inverseur gm = 5 mS, Ro = 2 kohm (HYPOTHESE). Boucle ouverte coupee en xi : la frequence d\'oscillation est celle ou la phase de V(xf)/V(xi) = 0 (|T| > 1 = demarrage).')
    s.text(-416, -308, 'Cp = capacite parasite PAR BROCHE (broche FX2LP + piste) ajoutee a C21 et C22. CL_eff = (12p+Cp)/2. Cp = 12 pF donne CL = 12 pF (calibrage : doit redonner ~0 ppm).')
    Y = 0
    p, m = s.vsrc('voltage', 'Vin', 'AC 1', -400, Y, nodes=['xi', '0']); s.flag(*m, '0')
    s.wire(p[0], p[1], -336, Y); s.flag(-336, Y, 'xi')
    s.text(-448, Y - 64, 'entree XTALIN (boucle ouverte)')
    # amplificateur : bi, + a la masse (haut), - vers xo (bas)
    gx = -176
    ap, am = s.vsrc('bi', 'Bamp', 'I=-{gm}*V(xi)', gx, Y + 0, nodes=['0', 'xo']); s.flag(*ap, '0')
    s.text(gx - 64, Y - 64, 'inverseur gm (XTALOUT)')
    yo = am[1] + 16; s.wires(am, (am[0], yo))
    s.flag(am[0], yo, 'xo')
    # noeud xo : Ro, C22 vers GND
    s.wire(am[0], yo, am[0] + 96, yo)
    t, b = s.vsh('res', 'Ro', '{Ro}', am[0] + 96, yo, nodes=['xo', '0']); s.flag(*b, '0')
    s.wire(am[0] + 96, yo, am[0] + 192, yo)
    t, b = s.vsh('cap', 'C22', '12p', am[0] + 192, yo, nodes=['xo', '0'])
    # C22 en parallele avec Cp (deux condensateurs vers GND)
    s.flag(*b, '0')
    s.wire(am[0] + 192, yo, am[0] + 272, yo)
    t, b = s.vsh('cap', 'Cp22', '{Cp}', am[0] + 272, yo, nodes=['xo', '0']); s.flag(*b, '0')
    # quartz xo -> xf
    xq = am[0] + 336; s.wire(am[0] + 272, yo, xq, yo)
    # branche motionnelle : Rm - Lm - Cm en serie ; C0 en parallele
    y1 = yo
    rm = s.hser('res', 'Rm', '%g' % Rm, xq + 48, y1, nodes=['xo', 'm1']); s.wire(xq, y1, *rm[0])
    lm = s.hser('ind', 'Lm', '%.6gm' % (Lm*1e3), rm[1][0] + 32, y1, nodes=['m1', 'm2']); s.wire(*rm[1], *lm[0])
    cm = s.hser('cap', 'Cm', '10f', lm[1][0] + 32, y1, nodes=['m2', 'xf']); s.wire(*lm[1], *cm[0])
    xf = cm[1][0] + 64; s.wire(*cm[1], xf, y1); s.flag(xf, y1, 'xf')
    # C0 au-dessus
    yc = y1 - 112
    c0 = s.hser('cap', 'C0', '3p', xq + 144, yc, nodes=['xo', 'xf'])
    s.wires((xq, y1), (xq, yc), c0[0]); s.wires(c0[1], (xf, yc), (xf, y1))
    t, b = s.vsh('cap', 'C21', '12p', xf, y1, nodes=['xf', '0']); s.flag(*b, '0')
    t, b = s.vsh('cap', 'Cp21', '{Cp}', xf + 96, y1, nodes=['xf', '0']); s.wire(xf, y1, xf + 96, y1); s.flag(*b, '0')
    t, b = s.vsh('res', 'Rfl', '1G', xf + 192, y1, nodes=['xf', '0']); s.wire(xf + 96, y1, xf + 192, y1); s.flag(*b, '0')
    s.text(xq, yc - 48, 'quartz XTAL1 24 MHz 12 pF : branche motionnelle Rm-Lm-Cm || C0')
    D = ['.param gm=5m', '.param Ro=2k', '.param Cp=0', '.step param Cp list 0 2p 3p 6p 10p 12p',
         '.ac lin 40001 23.98Meg 24.04Meg',
         '.meas AC dppm FIND (frequency-24Meg)/24 WHEN ph(V(xf))=0 FALL=1',
         '.meas AC tosc FIND mag(V(xf)) WHEN ph(V(xf))=0 FALL=1',
         '.meas AC fosc FIND frequency WHEN ph(V(xf))=0 FALL=1']
    for i, d in enumerate(D): s.text(-416, 400 + 32*i, d, directive=True)
    return s

if __name__ == '__main__':
    for name, fn in (('sim4_tcxo_distribution.asc', build_tcxo), ('sim5_fx2_crystal.asc', build_fx2)):
        s = fn(); s.save(name); print(name, 'verify', check_netlist.verify(s, name) or 'OK')
