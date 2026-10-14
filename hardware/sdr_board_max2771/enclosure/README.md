# Boîtier imprimable 3D — carte SDR MAX2771 (EliseSDR)

Boîtier en deux pièces (base + couvercle) pour la carte [`../kicad/pcb.kicad_pcb`](../kicad/pcb.kicad_pcb)
(32,4 × 55,7 × 1,6 mm). Dimensions extérieures : **38,1 × 61,4 × 13,6 mm**.

| Fichier | Rôle |
|---------|------|
| `base.stl` | Fond, à imprimer tel quel |
| `lid.stl` | Couvercle, déjà retourné (dessus sur le plateau) |
| `make_enclosure.py` | Script paramétrique qui génère les deux STL |
| `coupes.png` | Coupes de contrôle (carte en vert, SMA en jaune, USB-C en gris) |

## Principe

- La carte n'a pas de trous de fixation. Le boîtier est donc coupé au **plan médian du PCB**,
  qui est aussi l'axe des trois SMA à montage sur chant. Chaque SMA est pris à moitié dans la base,
  à moitié dans le couvercle : la carte est bloquée sans vis.
- La carte repose sur un rebord de 0,9 mm sur son pourtour (3,4 mm de vide dessous pour les pattes
  traversantes). Le rebord est dégagé au niveau des corps des SMA.
- Ouvertures : L1 (J1) et L2 (J4) à l'avant, CLK (J2) à gauche, USB-C à l'arrière (avec lamage
  pour le surmoulage de la fiche), fenêtre au-dessus des LED, fentes au-dessus de J5 (SPI) et J6
  (cavalier).
- Le couvercle s'emboîte dans l'épaisseur des parois et se clipse avec 4 petits bourrelets.

## Impression

- PLA ou PETG, buse 0,4 mm, couches de 0,2 mm, 3 périmètres, **sans supports**.
- Le pont au-dessus du passage USB-C (≈ 10 mm) passe sans support.
- PETG ou ASA conseillé si le récepteur reste au soleil (antenne active, voiture…).

## Montage

1. Poser la carte dans la base, SMA dans leurs encoches.
2. Clipser le couvercle.
3. Visser les écrous des câbles SMA : ils plaquent le boîtier contre les embases.

## Réglages

Modifier les paramètres en tête de `make_enclosure.py`, puis :

```bash
pip install manifold3d numpy
python3 make_enclosure.py
```

- `FIT` (0,15 mm) : jeu de l'emboîtement. Passer à 0,2–0,25 si le couvercle force.
- `SMA_D` (6,8 mm) : à augmenter si les SMA frottent.
- `J5_SLOT` / `J6_SLOT` : mettre `False` pour fermer les fentes si J5/J6 ne sont pas montés.
- `ABOVE` (5,4 mm) : hauteur libre au-dessus du PCB. Le connecteur J5 monté (11,5 mm de haut)
  dépasse par sa fente.

Les positions des connecteurs viennent du PCB KiCad (repère : X = kx − 74,5, Y = 182,2 − ky).
La hauteur réelle des SMA et du réceptacle USB-C n'a pas été mesurée sur la carte : vérifier
avec un premier tirage.
