"""Resume lisible des .log (decode les dB de LTspice)."""
import parse_logs as p
def row(r, k, i, f=lambda d: d['real'], fmt='%.4g'): return fmt % f(r[k][i])
db = lambda d: d['db']; real = lambda d: d['real']
r = p.parse('sim1_rf_ch1_L1.log'); r2 = p.parse('sim2_rf_ch2_L2L5.log')
for title, R, tags in (('SIM1 CH1', r, ['l1', 'b1', 'g1']), ('SIM2 CH2', r2, ['l2', 'l5', 'e5b', 'b3i'])):
    print('###', title, '(cas 1..7)  RL dB / transmission dB / fuite vers bias dB / |Zchoke| ohm')
    for t in tags:
        for pre, f, fm in (('rl_', db, '%.1f'), ('tg_', db, '%.2f'), ('lk_', db, '%.1f'), ('zc_', real, '%.0f')):
            k = pre + t
            print('%-8s' % k, ' '.join(fm % f(d) for d in R[k]))
    print('zpk (ohm)', ' '.join('%.0f' % d['real'] for d in R['zpk']))
b = p.parse('sim1b_bias_dc.log'); print('### SIM1b (VBUS 4.75/5/5.25)')
for k in b: print(k, [d['real'] for d in b[k]])
q = p.parse('sim3_pll_loop.log'); print('### SIM3 (cas 1..7)')
for k in ('fc', 'pm', 'hpk', 'f3db', 'hfcomp', 'z1k', 'z14k', 'z100k', 'z1m'):
    print(k, ' '.join(('%.4g' % d['real']) if k in ('fc', 'f3db', 'pm', 'z1k', 'z14k', 'z100k', 'z1m') else '%.2f dB' % d['db'] for d in q[k]))
t = p.parse('sim4_tcxo_distribution.log'); print('### SIM4 (cas 1..10) Vpp XTAL1 / XTAL2')
for k in ('v1pp', 'v2pp', 'vjpp'): print(k, ' '.join('%.3f' % d['real'] for d in t[k]))
x = p.parse('sim5_fx2_crystal.log'); print('### SIM5 (Cp=0,2,3,6,10,12 pF) ppm / |T| / f')
print('dppm', ' '.join('%.1f' % d['real'] for d in x['dppm'])); print('|T|', ' '.join('%.2f' % d['real'] for d in x['tosc']))
print('f_MHz', ' '.join('%.5f' % (d['at'] / 1e6) for d in x['dppm']))
