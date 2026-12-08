"""Lit les .log LTspice (.meas) et decode les valeurs AC affichees '(x dB, y deg)'.
LTspice affiche toute mesure AC en dB de sa valeur reelle : reel = 10^(x/20), signe '-' si l'angle est 180.
Usage : python3 parse_logs.py sim1_rf_ch1_L1.log"""
import re, sys, math, collections

def parse(path):
    txt = open(path, encoding='latin-1').read().replace('\r', '')
    res = collections.OrderedDict()
    cur = None
    for ln in txt.split('\n'):
        m = re.match(r'Measurement:\s*(\S+)', ln)
        if m: cur = m.group(1).lower(); res[cur] = []; continue
        if cur is None: continue
        m = re.match(r'\s+(\d+)\s+(.*)$', ln)
        if not m: continue
        step = int(m.group(1)); rest = m.group(2)
        m2 = re.match(r'\(\s*([-+\d.eE]+)dB,\s*([-+\d.eE]+)\S*\)\s*(\S+)?', rest)
        if m2:
            db = float(m2.group(1)); ang = float(m2.group(2)); at = m2.group(3)
            real = 10**(db/20) * (-1 if abs(abs(ang) - 180) < 1 else 1)
            res[cur].append(dict(step=step, db=db, real=real, at=float(at) if at else None, ac=True))
        else:
            t = rest.split()
            try:
                v = float(t[0]); at = float(t[1]) if len(t) > 1 and re.match(r'^[-+\d.eE]+$', t[1]) else None
                res[cur].append(dict(step=step, db=None, real=v, at=at, ac=False))
            except ValueError:
                pass
    return res

if __name__ == '__main__':
    r = parse(sys.argv[1])
    for k, v in r.items():
        print(k, [(d['step'], round(d['db'], 3) if d['db'] is not None else None, '%.6g' % d['real']) for d in v])
