#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
"""
RTK en post-traitement d'un rejeu (rnx2rtkp) contre la base ENSMM, avant + arrière, et validation
des fix par cohérence (pas par le ratio) : un fix est jugé bon s'il est à < 5 cm de la solution
fixée médiane ET si avant/arrière fixés concordent à < 5 cm.

    python3 rtk_pp.py <dossier rejeu> [navsys] [options rnx2rtkp en plus : clé=valeur ...]
"""
import os
import re
import sys
import subprocess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../.."))
CONF = os.path.join(ROOT, "software/configs/rtklib/rtkrcv_pocket_ensmm.conf")
R = 6378137.0


def make_conf(path, navsys, soltype, extra):
    txt = open(CONF).read()
    txt = re.sub(r"(?m)^ant2-postype.*$", "ant2-postype       =rinexhead", txt)
    txt = re.sub(r"(?m)^pos1-navsys.*$", f"pos1-navsys        ={navsys}", txt)
    txt = re.sub(r"(?m)^pos1-soltype.*$", f"pos1-soltype       ={soltype}", txt)
    for kv in extra:
        k, v = kv.split("=", 1)
        if re.search(rf"(?m)^{re.escape(k)}\b", txt):
            txt = re.sub(rf"(?m)^{re.escape(k)}\b.*$", f"{k:<19}={v}", txt)
        else:
            txt += f"\n{k:<19}={v}\n"
    open(path, "w").write(txt)


def load(f):
    d = {}
    for l in open(f):
        if l.startswith("%"):
            continue
        s = l.split()
        d[s[1]] = (float(s[2]), float(s[3]), float(s[4]), int(s[5]), int(s[6]), float(s[14]))
    return d


def enu(a, ref):
    la = np.radians(ref[0])
    return np.array([(a[1] - ref[1]) * np.pi / 180 * R * np.cos(la), (a[0] - ref[0]) * np.pi / 180 * R,
                     a[2] - ref[2]])


def main():
    d = sys.argv[1]
    navsys = sys.argv[2] if len(sys.argv) > 2 else "9"
    extra = sys.argv[3:]
    base = os.path.join(d, "..")
    tag = f"ns{navsys}" + ("_" + "_".join(e.replace("=", "") for e in extra) if extra else "")
    sols = {}
    for st in ("forward", "backward"):
        conf = os.path.join(d, f"pp_{tag}_{st}.conf")
        out = os.path.join(d, f"pp_{tag}_{st}.pos")
        make_conf(conf, navsys, st, extra)
        subprocess.run(["rnx2rtkp", "-k", conf, "-o", out, os.path.join(d, "rov.obs"),
                        os.path.join(base, "base.obs"), os.path.join(d, "rov.nav"),
                        os.path.join(base, "base.nav")], stderr=subprocess.DEVNULL, check=False)
        sols[st] = load(out)
    f, b = sols["forward"], sols["backward"]
    fx = {t: v for t, v in f.items() if v[3] == 1}
    bx = {t: v for t, v in b.items() if v[3] == 1}
    ts = sorted(f)
    if not fx:
        print(f"{d} {tag}: aucun fix sur {len(f)} époques")
        return
    allfix = np.array([v[:3] for v in list(fx.values()) + list(bx.values())])
    ref = np.median(allfix, axis=0)
    good = {t for t, v in fx.items() if np.linalg.norm(enu(v, ref)) < 0.05}
    both = [t for t in fx if t in bx]
    agree = [t for t in both if np.linalg.norm(enu(fx[t], bx[t])) < 0.05]
    first = min(fx) if fx else None
    t0 = ts[0]
    def sec(t):
        h, m, s = (float(x) for x in t.split(":"))
        return h * 3600 + m * 60 + s
    e = np.array([enu(v, ref) for t, v in fx.items() if t in good])
    ttff = None                                     # 1er fix bon suivi de >= 90 % de fix bons sur 30 s
    for i, t in enumerate(ts):
        nxt = ts[i:i + 30]
        if t in good and len(nxt) == 30 and sum(x in good for x in nxt) >= 27:
            ttff = sec(t) - sec(t0)
            break
    print(f"{os.path.basename(d):6s} {tag:22s} fix avant {len(fx):3d}/{len(f)} ({100*len(fx)/len(f):.0f} %), "
          f"dont bons (< 5 cm) {len(good)} ; arrière {len(bx)} ; avant=arrière {len(agree)}/{len(both)} ; "
          f"1er fix à {sec(first)-sec(t0):.0f} s, 1er fix stable bon à {ttff} s ; dispersion des bons E/N/U {np.round(e.std(0)*100, 1) if len(e) > 1 else '-'} cm")
    line = "".join({1: "F", 2: "."}.get(f[t][3], "s") if not (f[t][3] == 1 and t not in good) else "x" for t in ts)
    print("   avant  (F bon, x faux, . float) : " + line[::2])


if __name__ == "__main__":
    main()
