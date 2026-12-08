"""Verifie que le schema .asc dessine (fils/etiquettes) donne la connectivite voulue :
compare la netlist exportee par LTspice (-netlist) avec les noeuds logiques du generateur."""
import re, subprocess, os, sys
LT = os.path.expanduser('~/.wine/drive_c/Program Files/LTC/LTspiceXVII/XVIIx86.exe')

def ltspice_netlist(asc):
    subprocess.run(['wine', LT, '-netlist', os.path.basename(asc)], cwd=os.path.dirname(os.path.abspath(asc)),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    return os.path.splitext(asc)[0] + '.net'

def parse_net(path):
    els = {}
    for ln in open(path, errors='ignore'):
        if not ln.strip() or ln[0] in '*.+;': continue
        t = ln.split()
        els[t[0].upper()] = t[1:]
    return els

def verify(sch, asc):
    net = ltspice_netlist(asc)
    els = parse_net(net)
    fwd = {}; bwd = {}; errs = []
    for name, (sym, pins) in sch.comps.items():
        e = els.get(name.upper())
        if e is None: errs.append('missing element ' + name); continue
        for i, (pos, lg) in enumerate(pins):
            real = e[i]
            if real == '0' or lg == '0':
                if real != lg: errs.append('%s pin%d logical %s but netlist %s' % (name, i + 1, lg, real))
                continue
            if fwd.setdefault(lg, real) != real: errs.append('node %s -> %s and %s (%s)' % (lg, fwd[lg], real, name))
            if bwd.setdefault(real, lg) != lg: errs.append('net %s joins %s and %s (%s)' % (real, bwd[real], lg, name))
    return errs
