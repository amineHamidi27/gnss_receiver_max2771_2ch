"""sim1b_bias_dc.asc : tension DC delivree a l'antenne active (CH1: FB1+L4 ; CH2: FB2+L2), depuis +5V USB."""
from ltasc import Sch
import check_netlist

def build():
    s = Sch('bias')
    s.text(-416, -300, 'Sim 1b : bias-tee d\'antenne, analyse DC. +5V (VBUS USB 4.75/5.00/5.25 V) -> ferrite FB -> self de choc 68 nH -> centre du SMA', 3)
    s.text(-416, -252, 'Resistances DC (hypotheses, composants 0603/0402 generiques) : ferrite 0.2 ohm (0.1-0.3), self 68 nH 0402 1.6 ohm (1.2-2 ohm typ.). Charge = courant de l\'antenne active.')
    s.text(-416, -220, 'Le condensateur de blocage C1/C3 (470 pF) isole le LNA du MAX2771 : aucun courant DC ne va dans U1/U2. Les 3 condensateurs de decouplage sont ouverts en DC.')
    def chain(y, tag, fb, lb, iname, srcname, vusb, bsrc):
        p, m = s.vsrc('voltage', srcname, '{vbus}', -400, y, nodes=[vusb, '0']); s.flag(*m, '0')
        a = s.hser('res', 'R' + fb, '0.2', -352, y, nodes=[vusb, 'vb' + tag]); s.wire(p[0], p[1], a[0][0], a[0][1]); s.flag(p[0], p[1], vusb)
        s.wire(*a[1], a[1][0] + 32, y); s.flag(a[1][0] + 32, y, 'vb' + tag)
        b = s.hser('res', 'R' + lb, '1.6', a[1][0] + 80, y, nodes=['vb' + tag, 'ant' + tag]); s.wire(a[1][0] + 32, y, *b[0])
        # fb node = apres la ferrite ; renommer logique
        s.wire(*b[1], b[1][0] + 48, y); xa = b[1][0] + 48; s.flag(xa, y, 'ant' + tag)
        if bsrc == 'I':
            ip, im = s.vsrc('current', 'I1', '0', xa, y, nodes=['ant' + tag, '0'])
        else:
            ip, im = s.vsrc('bi', 'B2', 'I=I(I1)', xa, y, nodes=['ant' + tag, '0'])
        s.flag(*im, '0')
        s.text(-352, y + 48, '%s : +5V -> %s -> %s -> antenne %s' % (tag.upper(), fb, lb, tag))
        s.text(xa + 32, y + 24, 'charge antenne')
        return xa
    # on utilise le meme noeud 'vb' = sortie ferrite
    chain(0, 'ch1', 'FB1', 'L4', 'I1', 'V5a', 'vusb1', 'I')
    chain(256, 'ch2', 'FB2', 'L2', 'I2', 'V5b', 'vusb2', 'B')
    D = ['.step param vbus list 4.75 5 5.25',
         '.dc I1 0 0.1 0.001']
    for ma in (0, 10, 20, 50):
        i = ma/1000.0
        D.append('.meas DC vant1_%dmA FIND V(antch1) AT %g' % (ma, i))
        D.append('.meas DC vant2_%dmA FIND V(antch2) AT %g' % (ma, i))
    D.append('.meas DC drop1_20mA FIND V(vusb1)-V(antch1) AT 0.02')
    D.append('.meas DC drop2_20mA FIND V(vusb2)-V(antch2) AT 0.02')
    D.append('.meas DC pL4_20mA FIND (V(vbch1)-V(antch1))*I(I1) AT 0.02')
    D.append('.meas DC pFB_20mA FIND (V(vusb1)-V(vbch1))*I(I1) AT 0.02')
    for i, d in enumerate(D): s.text(-416, 560 + 32*i, d, directive=True)
    return s
if __name__ == '__main__':
    s = build(); s.save('sim1b_bias_dc.asc'); print('verify', check_netlist.verify(s, 'sim1b_bias_dc.asc') or 'OK')
