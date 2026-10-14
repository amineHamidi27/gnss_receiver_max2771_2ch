#!/usr/bin/env python3
"""Boîtier imprimable 3D pour la carte SDR MAX2771 (EliseSDR).

Génère base.stl et lid.stl (couvercle) dans le dossier du script.
Dépendances : pip install manifold3d numpy

Repère : origine = coin avant-gauche du PCB, X vers la droite, Y vers l'arrière
(côté USB-C), Z vers le haut. Coordonnées KiCad : X = kx - 74.5, Y = 182.2 - ky.

Principe : le boîtier est coupé au plan médian du PCB, qui est aussi l'axe des
trois SMA. Chaque SMA est pris à moitié dans la base, à moitié dans le
couvercle : la carte est bloquée sans vis. Un épaulement dans l'épaisseur des
parois centre le couvercle, et des bourrelets le clipsent.
"""
import os
import numpy as np
from manifold3d import CrossSection, Manifold, OpType, set_circular_segments

set_circular_segments(96)

# ---------------- Paramètres (mm) ----------------
PCB_W, PCB_L, PCB_T = 32.4, 55.7, 1.6
GAP = 0.3            # jeu PCB / paroi (côtés droit et arrière)
GAP_SMA = 1.4        # côtés avant et gauche : corps carré des SMA (1.3 mm hors PCB)
WALL = 2.0           # épaisseur des parois
FLOOR = 1.6          # épaisseur du fond et du dessus
UNDER = 3.4          # vide sous le PCB (pattes traversantes)
ABOVE = 5.4          # vide au-dessus du PCB (USB-C = 3.3 mm)
R_OUT = 3.0          # rayon des coins extérieurs
LEDGE = 0.9          # recouvrement du rebord sous le PCB
JOINT_H = 1.5        # hauteur de l'emboîtement
FIT = 0.15           # jeu de l'emboîtement (augmenter si trop serré)
SMA_D = 6.8          # Ø perçage SMA (filetage 1/4"-36 = 6.35)
J5_SLOT = True       # fente au-dessus du connecteur SPI J5 (5 broches)
J6_SLOT = True       # fente au-dessus du cavalier J6

# Connecteurs (repère PCB)
SMA_FRONT = {"L1 (J1)": 10.65, "L2 (J4)": 22.21}   # X, sur le bord avant
SMA_LEFT = {"CLK (J2)": 26.05}                     # Y, sur le bord gauche
USB_X = 15.79                                      # USB-C sur le bord arrière
USB_W, USB_H = 8.94, 3.26                          # corps du réceptacle GCT USB4105
LED_X, LED_Y0, LED_Y1 = 28.65, 34.15, 35.35        # LED5 / LED6
J5_X, J5_Y0, J5_Y1 = 2.25, 10.22, 20.38            # broches 1..5
J6_X, J6_Y = 5.7, 45.83

# ---------------- Cotes dérivées ----------------
X0, X1 = -GAP_SMA - WALL, PCB_W + GAP + WALL
Y0, Y1 = -GAP_SMA - WALL, PCB_L + GAP + WALL
Z_PCB = FLOOR + UNDER                 # dessous du PCB
SPLIT = Z_PCB + PCB_T / 2             # plan de coupe = axe des SMA
Z_TOP = Z_PCB + PCB_T + ABOVE + FLOOR
USB_Z = Z_PCB + PCB_T + USB_H / 2
BIG = 500.0


def box(x0, y0, z0, x1, y1, z1):
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def rrect(x0, y0, x1, y1, r):
    """Rectangle à coins arrondis (CrossSection)."""
    r = max(min(r, (x1 - x0) / 2 - 1e-3, (y1 - y0) / 2 - 1e-3), 0.01)
    c = CrossSection.circle(r)
    pts = [(x0 + r, y0 + r), (x1 - r, y0 + r), (x1 - r, y1 - r), (x0 + r, y1 - r)]
    return CrossSection.batch_hull([c.translate(p) for p in pts])


def prism(cs, z0, z1):
    return cs.extrude(z1 - z0).translate([0, 0, z0])


def slot_y(xc, yc, w, z0, z1, length, r=None):
    """Trou oblong traversant une paroi perpendiculaire à Y (USB-C)."""
    cs = rrect(xc - length / 2, z0, xc + length / 2, z1, (z1 - z0) / 2 if r is None else r)
    # extrude le long de Z puis bascule pour que l'épaisseur suive Y
    return cs.extrude(w).rotate([90, 0, 0]).translate([0, yc + w / 2, 0])


def cyl_x(y, z, d):
    """Cylindre d'axe X, de X = -BIG jusqu'au milieu du PCB (paroi gauche seulement)."""
    return Manifold.cylinder(BIG, d / 2).rotate([0, 90, 0]).translate([PCB_W / 2 - BIG, y, z])


def cyl_y(x, z, d):
    """Cylindre d'axe Y, de Y = -BIG jusqu'au milieu du PCB (paroi avant seulement)."""
    return Manifold.cylinder(BIG, d / 2).rotate([-90, 0, 0]).translate([x, PCB_L / 2 - BIG, z])


def ring(off_out, off_in, z0, z1):
    """Anneau suivant le contour, entre deux décalages depuis la face extérieure."""
    outer = rrect(X0 + off_out, Y0 + off_out, X1 - off_out, Y1 - off_out, R_OUT - off_out)
    inner = rrect(X0 + off_in, Y0 + off_in, X1 - off_in, Y1 - off_in, R_OUT - off_in)
    return prism(outer - inner, z0, z1)


# ---------------- Coque pleine ----------------
outer = prism(rrect(X0, Y0, X1, Y1, R_OUT), 0, Z_TOP)
cavity = prism(rrect(X0 + WALL, Y0 + WALL, X1 - WALL, Y1 - WALL, R_OUT - WALL),
               FLOOR, Z_TOP - FLOOR)
shell = outer - cavity

# Rebord intérieur qui porte le PCB
ledge = prism(rrect(X0 + WALL, Y0 + WALL, X1 - WALL, Y1 - WALL, 0.5)
              - rrect(LEDGE, LEDGE, PCB_W - LEDGE, PCB_L - LEDGE, 0.5), FLOOR, Z_PCB)
shell = shell + ledge

# ---------------- Découpes ----------------
cuts = []
h = 3.6  # demi-largeur des dégagements autour du corps carré des SMA (6.35 mm)
for x in SMA_FRONT.values():
    cuts.append(cyl_y(x, SPLIT, SMA_D))
    cuts.append(box(x - h, Y0 + WALL - 0.1, SPLIT - h, x + h, 4.6, SPLIT + h))
for y in SMA_LEFT.values():
    cuts.append(cyl_x(y, SPLIT, SMA_D))
    cuts.append(box(X0 + WALL - 0.1, y - h, SPLIT - h, 4.6, y + h, SPLIT + h))

# USB-C : passage du réceptacle + lamage extérieur pour le surmoulage de la fiche
cuts.append(slot_y(USB_X, Y1 - WALL / 2, WALL + 1, USB_Z - 1.95, USB_Z + 1.95, 9.6))
cuts.append(slot_y(USB_X, Y1 - 0.2, 2.4, USB_Z - 3.8, USB_Z + 3.8, 13.0, r=1.5))  # 1.4 mm de profondeur

# Fenêtre des LED
cuts.append(prism(rrect(LED_X - 1.0, LED_Y0 - 1.0, LED_X + 1.0, LED_Y1 + 1.0, 1.0),
                  Z_TOP - FLOOR - 1, Z_TOP + 1))
if J5_SLOT:
    cuts.append(prism(rrect(J5_X - 1.5, J5_Y0 - 1.5, J5_X + 1.5, J5_Y1 + 1.5, 0.5),
                      Z_TOP - FLOOR - 1, Z_TOP + 1))
if J6_SLOT:
    cuts.append(prism(rrect(J6_X - 2.5, J6_Y - 1.5, J6_X + 2.5, J6_Y + 1.5, 0.5),
                      Z_TOP - FLOOR - 1, Z_TOP + 1))

holes = Manifold.batch_boolean(cuts, OpType.Add)
shell = shell - holes

# ---------------- Coupe base / couvercle avec emboîtement ----------------
# La moitié extérieure de la paroi monte dans la base, la moitié intérieure
# descend dans le couvercle.
half = WALL / 2
below = box(-BIG, -BIG, -1, BIG, BIG, SPLIT)
# base : garde la moitié extérieure au-dessus de la coupe, perd la moitié intérieure en dessous
base = shell ^ (below - ring(half - FIT / 2, WALL, SPLIT - JOINT_H, SPLIT)
                + ring(0, half - FIT / 2, SPLIT, SPLIT + JOINT_H))
# couvercle : complément, avec FIT de jeu radial et 0.2 mm de jeu sous la jupe
lid = (shell - below - ring(0, half + FIT / 2, SPLIT, SPLIT + JOINT_H)
       + (shell ^ ring(half + FIT / 2, WALL, SPLIT - JOINT_H + 0.2, SPLIT)))

# Bourrelets de clipsage sur les grands côtés
for x, sgn in ((X0 + half, -1), (X1 - half, 1)):
    for yc in (PCB_L * 0.3, PCB_L * 0.7):
        def bead(r):
            return Manifold.cylinder(10, r).rotate([-90, 0, 0]).translate(
                [x, yc - 5, SPLIT - JOINT_H / 2 + 0.1])
        base = base - bead(0.45)
        lid = lid + (bead(0.35) ^ box(min(x, x - sgn * 1), -BIG, -BIG,
                                 max(x, x - sgn * 1), BIG, BIG))

# Supprime les éclats isolés laissés par les découpes (ex. sous l'USB-C)
base = max(base.decompose(), key=lambda c: c.volume())
lid = max(lid.decompose(), key=lambda c: c.volume())

# Le couvercle s'imprime à l'envers (dessus sur le plateau)
lid_print = lid.rotate([180, 0, 0]).translate([0, 0, Z_TOP])
lid_print = lid_print.translate([X1 - X0 + 8, 0, 0])


def save_stl(m, path):
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties)[:, :3]
    t = np.asarray(mesh.tri_verts)
    tri = v[t]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    data = np.zeros(len(t), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    data["n"], data["v"] = n, tri
    with open(path, "wb") as f:
        f.write(b"EliseSDR enclosure".ljust(80, b"\0"))
        f.write(np.uint32(len(t)).tobytes())
        f.write(data.tobytes())


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    save_stl(base, os.path.join(here, "base.stl"))
    save_stl(lid_print, os.path.join(here, "lid.stl"))
    print(f"Extérieur : {X1 - X0:.1f} x {Y1 - Y0:.1f} x {Z_TOP:.1f} mm, coupe à Z = {SPLIT:.2f}")
    print(f"base : volume {base.volume():.0f} mm³, genre {base.genus()}")
    print(f"lid  : volume {lid.volume():.0f} mm³, genre {lid.genus()}")
