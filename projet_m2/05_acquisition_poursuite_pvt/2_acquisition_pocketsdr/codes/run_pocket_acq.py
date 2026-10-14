#!/usr/bin/env python3
"""Lance pocket_acq.py de Pocket SDR sans ecran et enregistre sa figure (plt.show -> PNG).
Usage : python3 run_pocket_acq.py figure.png [options de pocket_acq.py] fichier.bin"""
import os, sys, runpy
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

png = sys.argv[1]
psdr = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "../../../../third_party/PocketSDR-master/PocketSDR/python")
sys.path.insert(0, os.path.abspath(psdr))
plt.show = lambda *a, **k: plt.gcf().savefig(png, dpi=110, bbox_inches="tight")
sys.argv = ["pocket_acq.py"] + sys.argv[2:]
runpy.run_path(os.path.join(psdr, "pocket_acq.py"), run_name="__main__")
