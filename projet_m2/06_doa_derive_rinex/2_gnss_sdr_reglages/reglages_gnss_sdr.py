#!/usr/bin/env python3
"""Balayage des parametres de gnss-sdr (GNU Radio) sur la capture du 12/10 (245 s, CH1 L1) :
pour chaque jeu de parametres, gnss-sdr calcule les positions (1/s), puis on mesure leur dispersion
et l'ecart de leur moyenne a la position RTK statique (base IGN BSCN). Aucune coordonnee absolue affichee.

Usage : python3 reglages_gnss_sdr.py            -> tous les essais de ESSAIS, tableau dans resultats.txt
        python3 reglages_gnss_sdr.py base dll0.5  -> seulement ces essais
        python3 reglages_gnss_sdr.py "mon_essai:pll=20,dll=1,masque=10"   -> essai libre (cles de BASE)
Les sorties de gnss-sdr vont dans data/acq_261012/gnss_sdr_essais/<essai>/ (hors Git).
"""
import os, sys, math, subprocess, time, numpy as np
here = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(here, "../../..")
FICHIER = os.path.join(R, "data/acq_261012/ch1_L1_12MHz_245s.bin")
OUT = os.path.join(R, "data/acq_261012/gnss_sdr_essais")
RTK = os.path.join(R, "data/acq_261012/rtk/rtk_p3.pos")

BASE = dict(fichier=FICHIER, spectre_inverse="true", n_gps=12, n_gal=8, pfa=0.001, pll=25.0, dll=2.0,
            el_gps=0.5, lissage="false", facteur_lissage=200, masque=5)
ESSAIS = {                                   # nom : modifications par rapport a BASE
    "base":          {},
    "gps_seul":      dict(n_gal=0),
    "masque15":      dict(masque=15),
    "pfa1e-4":       dict(pfa=0.0001),
    "pll15":         dict(pll=15.0),
    "dll0.5":        dict(dll=0.5),
    "el0.25":        dict(el_gps=0.25),
    "lissage200":    dict(lissage="true", facteur_lissage=200),
    "lissage+dll0.5": dict(lissage="true", facteur_lissage=200, dll=0.5),
}

a_, f_ = 6378137.0, 1 / 298.257223563; e2 = f_ * (2 - f_)
def ecef(la, lo, h):
    la, lo = math.radians(la), math.radians(lo); N = a_ / math.sqrt(1 - e2 * math.sin(la) ** 2)
    return np.array([(N + h) * math.cos(la) * math.cos(lo), (N + h) * math.cos(la) * math.sin(lo), (N * (1 - e2) + h) * math.sin(la)])
def enu_rot(p):
    lo = math.atan2(p[1], p[0]); la = math.atan2(p[2], math.hypot(p[0], p[1]) * (1 - e2))
    return np.array([[-math.sin(lo), math.cos(lo), 0], [-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)],
                     [math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)]])
def dm(s): v = float(s); d = int(v / 100); return d + (v - 100 * d) / 60

def lire_nmea(f):
    """Positions (ECEF) et nombre de satellites des trames GGA valides."""
    X, ns = [], []
    for l in open(f, errors="ignore"):
        g = l.strip().split(",")
        if len(g) > 11 and g[0].endswith("GGA") and g[6] not in ("", "0") and g[2]:
            la = dm(g[2]) * (1 if g[3] == "N" else -1); lo = dm(g[4]) * (1 if g[5] == "E" else -1)
            X.append(ecef(la, lo, float(g[9]) + float(g[11] or 0))); ns.append(int(g[7]))
    return np.array(X), np.array(ns)

def essai(nom, mods):
    p = dict(BASE, **mods); d = os.path.join(OUT, nom); os.makedirs(d, exist_ok=True)
    conf = open(os.path.join(here, "gnss_sdr_L1E1_modele.conf")).read().format(**p)
    open(os.path.join(d, "essai.conf"), "w").write(conf)
    if os.path.exists(os.path.join(d, "pvt.nmea")): os.remove(os.path.join(d, "pvt.nmea"))
    t0 = time.time()
    with open(os.path.join(d, "console.log"), "w") as log:
        subprocess.run(["gnss-sdr", "--config_file=essai.conf"], cwd=d, stdout=log, stderr=subprocess.STDOUT)
    return (*lire_nmea(os.path.join(d, "pvt.nmea")), time.time() - t0)

ref = None
if os.path.exists(RTK):
    ref = np.array([float(v) for v in [l for l in open(RTK) if not l.startswith("%")][-1].split()[2:5]])
noms = []
for arg in sys.argv[1:] or list(ESSAIS):            # "nom" (dans ESSAIS) ou "nom:cle=val,cle=val" (essai libre)
    if ":" in arg:
        nom, kv = arg.split(":", 1)
        ESSAIS[nom] = {k: (float(v) if v.replace(".", "", 1).replace("e-", "", 1).isdigit() else v)
                       for k, v in (x.split("=") for x in kv.split(","))}
        arg = nom
    noms.append(arg)
lignes = ["essai              positions  sats  disp. E/N/U (m)       2D     moyenne - RTK E/N/U (m)   2D   duree"]
for nom in noms:
    X, ns, dt = essai(nom, ESSAIS[nom])
    if len(X) < 10:
        lignes.append(f"{nom:18s} {len(X):5d}   pas assez de positions ({dt:.0f} s)"); print(lignes[-1]); continue
    X = X[len(X) // 10:]                      # sans les premiers 10 % (convergence)
    Rm = enu_rot(X.mean(0)); d = (Rm @ (X - X.mean(0)).T).T; s = d.std(0)
    o = Rm @ (X.mean(0) - ref) if ref is not None else np.full(3, np.nan)
    lignes.append(f"{nom:18s} {len(X):5d}   {np.median(ns):4.0f}  {s[0]:5.1f} {s[1]:5.1f} {s[2]:5.1f}   {math.hypot(s[0], s[1]):5.1f}"
                  f"    {o[0]:+6.1f} {o[1]:+6.1f} {o[2]:+6.1f}   {math.hypot(o[0], o[1]):5.1f}  {dt:4.0f} s")
    print(lignes[-1], flush=True)
open(os.path.join(here, "resultats.txt"), "w").write("\n".join(lignes) + "\n")
print("\n".join(lignes))
