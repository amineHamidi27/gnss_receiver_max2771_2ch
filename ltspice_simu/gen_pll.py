"""sim3_pll_loop.asc : boucle PLL MAX2771 (R=400, N entier), filtre de boucle de la carte."""
from ltasc import Sch
import check_netlist

def build():
    s = Sch('pll')
    s.text(-416, -420, 'Sim 3 : PLL entiere du MAX2771 - gain de boucle ouverte G(s), boucle fermee, impedance du filtre (C7 || (R1 + C6), CH1 ; CH2 : C11, R3, C10 identiques)', 3)
    s.text(-416, -372, 'Unites : phases en CYCLES (1 V = 1 cycle). Pompe de charge : Icp*(phi_ref - phi_div) [A]. VCO + diviseur : phi_div = Kvco/N * Vtune / s (condensateur 1 F = integrateur).')
    s.text(-416, -340, 'G(s) = Icp*Kvco/N * Z(s)/s,  Z(s) = (1+s R1 C6)/(s (C6+C7) (1+s R1 C6 C7/(C6+C7))). Fz = 1/(2 pi R1 C6) = 14.1 kHz ; Fp = 1/(2 pi R1 Cs) = 721 kHz.')
    s.text(-416, -308, 'cas 1: L1 ICP=0 (0.5 mA) ; 2: L1 ICP=1 (1 mA) ; 3: L2 ICP=0 ; 4: L2 ICP=1 ; 5: reference datasheet (L1, fcomp=1.023 MHz, N=1540, ICP=0) ; 6,7: L1/L2 ICP=0 avec C6=4.7 nF (proposition)')
    def loop(y, tag, closed):
        # source d'erreur
        x0 = -400
        if not closed:
            p, m = s.vsrc('voltage', 'Verr', 'AC 1', x0, y, nodes=['err', '0']); s.flag(*m, '0')
            s.wire(p[0], p[1], p[0] + 64, p[1]); s.flag(p[0] + 64, p[1], 'err'); s.text(x0 - 16, y - 64, 'erreur de phase (1 cycle AC)')
        else:
            p, m = s.vsrc('voltage', 'Vref', 'AC 1', x0, y, nodes=['ref', '0']); s.flag(*m, '0')
            s.wire(p[0], p[1], p[0] + 64, p[1]); s.flag(p[0] + 64, p[1], 'ref'); s.text(x0 - 16, y - 64, 'phase de reference (1 cycle AC)')
            q, qm = s.vsrc('bv', 'Berr', 'V=V(ref)-V(phic)', x0 + 192, y, nodes=['errc', '0']); s.flag(*qm, '0')
            s.wire(q[0], q[1], q[0] + 48, q[1]); s.flag(q[0] + 48, q[1], 'errc'); s.text(x0 + 128, y - 64, 'detecteur : ref - phi_div')
        errn = 'errc' if closed else 'err'
        ph = 'phic' if closed else 'phi'
        xb = 0
        # pompe de charge : bi, + en haut au GND, - en bas vers cpout
        cp, cm = s.vsrc('bi', 'Bcp' + tag, 'I={Icp}*V(%s)' % errn, xb, y, nodes=['0', 'cp' + tag]); s.flag(*cp, '0')
        ycp = cm[1]
        s.text(xb + 16, y + 24, 'pompe de charge (Icp)')
        xc = xb + 64
        s.wires(cm, (cm[0], ycp + 16), (xc + 48, ycp + 16)); s.flag(cm[0], ycp + 16, 'cp' + tag)
        # branche C7
        t, b = s.vsh('cap', 'C7' + tag, '15p', xc + 48, ycp + 16, nodes=['cp' + tag, '0']); s.flag(*b, '0')
        # fuite 1 Tohm (chemin DC pour le simulateur)
        s.wire(xc + 48, ycp + 16, xc + 112, ycp + 16)
        t, b = s.vsh('res', 'Rcp' + tag, '1T', xc + 112, ycp + 16, nodes=['cp' + tag, '0']); s.flag(*b, '0')
        # branche R1 + C6
        xr = xc + 176
        s.wire(xc + 112, ycp + 16, xr, ycp + 16)
        t, b = s.vsh('res', 'R1' + tag, '15k', xr, ycp + 16, nodes=['cp' + tag, 'rc' + tag])
        t2, b2 = s.vsh('cap', 'C6' + tag, '{C6x}', xr, b[1] + 16, nodes=['rc' + tag, '0']); s.wire(*b, *t2); s.flag(*b2, '0')
        # VCO / diviseur
        xv = xr + 176
        s.text(xv - 80, y - 48, 'commande : Vtune = V(cp%s) (noeud du filtre)' % tag)
        vp, vm = s.vsrc('bi', 'Bv' + tag, 'I={Kvco}/{N}*V(cp%s)' % tag, xv, y, nodes=['0', ph]); s.flag(*vp, '0')
        # relier le noeud cp au bloc VCO (controle par nom de noeud) : etiquette
        xp = xv + 112
        s.wires(vm, (vm[0], vm[1] + 16), (xp, vm[1] + 16)); s.flag(vm[0], vm[1] + 16, ph)
        t, b = s.vsh('cap', 'Cint' + tag, '1', xp, vm[1] + 16, nodes=[ph, '0']); s.flag(*b, '0')
        t, b = s.vsh('res', 'Rlk' + tag, '1T', xp + 80, vm[1] + 16, nodes=[ph, '0']); s.wire(xp, vm[1] + 16, xp + 80, vm[1] + 16); s.flag(*b, '0')
        s.text(xv + 16, y + 24, 'VCO (Kvco/N), integrateur')
        s.text(xp + 96, vm[1] + 40, 'phi_div (cycles)')
    # le segment xr -> xv relie cp au noeud du VCO ; ici seulement une etiquette est utilisee
    loop(-96, 'o', False)
    loop(352, 'c', True)
    # bloc Laplace (verification analytique)
    yl = 784
    s.text(-416, yl - 64, 'Verification analytique (bloc comportemental Laplace) : V(phil) = G(s) * V(err). Les petits termes (s+1e-3) evitent la division par 0 au point de repos.', 2)
    lp, lm = s.vsrc('bv', 'Blap', 'V=V(err) Laplace={Icp}*{Kvco}/{N}*(1+s*15k*{C6x})/((s+1e-3)*(s+1e-3)*({C6x}+15p)*(1+s*15k*{C6x}*15p/({C6x}+15p)))', 0, yl, nodes=['phil', '0'])
    s.flag(*lm, '0'); s.wire(lp[0], lp[1], lp[0] + 64, lp[1]); s.flag(lp[0] + 64, lp[1], 'phil')
    s.wire(lp[0] + 64, lp[1], lp[0] + 112, lp[1])
    t, b = s.vsh('res', 'Rlap', '1Meg', lp[0] + 112, lp[1], nodes=['phil', '0']); s.flag(*b, '0')
    # banc impedance du filtre
    yz = 1088
    s.text(-416, yz - 64, 'Impedance du filtre de boucle vue de CPOUT : source de courant 1 A AC -> V(zlf) = Z(f) en ohms', 2)
    ip, im = s.vsrc('current', 'Iz', 'AC 1', -400, yz, nodes=['zlf', '0']); s.flag(*im, '0')
    xz = -336; s.wire(ip[0], ip[1], xz, yz); s.flag(xz, yz, 'zlf')
    s.wire(xz, yz, xz + 48, yz)
    t, b = s.vsh('cap', 'C7z', '15p', xz + 48, yz, nodes=['zlf', '0']); s.flag(*b, '0')
    s.wire(xz + 48, yz, xz + 144, yz)
    t, b = s.vsh('res', 'R1z', '15k', xz + 144, yz, nodes=['zlf', 'rcz'])
    t2, b2 = s.vsh('cap', 'C6z', '{C6x}', xz + 144, b[1] + 16, nodes=['rcz', '0']); s.wire(*b, *t2); s.flag(*b2, '0')
    s.wire(xz + 144, yz, xz + 240, yz)
    t, b = s.vsh('res', 'Rzd', '1T', xz + 240, yz, nodes=['zlf', '0']); s.flag(*b, '0')
    D = []
    D.append('.param case=1')
    D.append('.param Icp=table(case,1,0.5m,2,1m,3,0.5m,4,1m,5,0.5m,6,0.5m,7,0.5m)')
    D.append('.param Kvco=table(case,1,70Meg,2,70Meg,3,76Meg,4,76Meg,5,70Meg,6,70Meg,7,76Meg)')
    D.append('.param N=table(case,1,26257,2,26257,3,20460,4,20460,5,1540,6,26257,7,20460)')
    D.append('.param C6x=table(case,1,750p,2,750p,3,750p,4,750p,5,750p,6,4.7n,7,4.7n)')
    D.append('.step param case 1 7 1')
    D.append('.ac dec 200 10 10Meg')
    D.append('.meas AC fc WHEN mag(V(phi))=1')
    D.append('.meas AC pm FIND 180+ph(V(phi)) WHEN mag(V(phi))=1')
    D.append('.meas AC fc_lap WHEN mag(V(phil))=1')
    D.append('.meas AC pm_lap FIND 180+ph(V(phil)) WHEN mag(V(phil))=1')
    D.append('.meas AC hpk MAX mag(V(phic))')
    D.append('.meas AC f3db WHEN mag(V(phic))=0.707107 FALL=1')
    D.append('.meas AC hfcomp FIND mag(V(phic)) AT 60k')
    D.append('.meas AC g1k FIND mag(V(phi)) AT 1k')
    D.append('.meas AC z1k FIND mag(V(zlf)) AT 1k')
    D.append('.meas AC z14k FIND mag(V(zlf)) AT 14.1k')
    D.append('.meas AC z100k FIND mag(V(zlf)) AT 100k')
    D.append('.meas AC z1M FIND mag(V(zlf)) AT 1Meg')
    for i, d in enumerate(D): s.text(-416, 1300 + 32*i, d, directive=True)
    return s
if __name__ == '__main__':
    s = build(); s.save('sim3_pll_loop.asc'); print('verify', check_netlist.verify(s, 'sim3_pll_loop.asc') or 'OK')
