# Effectiveness of observation-domain sidereal filtering for GPS precise point positioning

**Auteurs :** Chris Atkins, Marek Ziebart (UCL)
**Revue :** GPS Solutions 20(1):111–122 (en ligne 2015)
**DOI :** https://doi.org/10.1007/s10291-015-0473-1
**Lien :** https://discovery-pp.ucl.ac.uk/id/eprint/1470877 (version acceptée, accès libre)
**Statut :** PDF (25 pages, manuscrit auteur téléchargé sur UCL Discovery ; la page `discovery-pp` est bloquée par Cloudflare, le PDF vient de `discovery.ucl.ac.uk`).

## Résumé
Le filtrage sidéral exploite la répétition quasi sidérale de la géométrie GPS pour retirer d'un jour à l'autre le multitrajet d'un récepteur statique. Ici il est appliqué dans le domaine des observations (phase sans ionosphère, non différenciée, PPP 1 Hz) et non dans celui des positions, ce qui permet de tenir compte de la période de répétition propre à chaque satellite.

## Résultats clés
- Deux jeux de 8 h, deux récepteurs/antennes différents : série de positions 5–10 % plus stable (déviation d'Allan) que le filtre en domaine position pour la plupart des intervalles < ~200 s ; jusqu'à 16 % vers 100 s sur une station.
- Pour des intervalles plus longs (> ~1000 s dans ces cas), l'inverse : les corrections appliquées aux observations s'absorbent en partie dans les états lents (troposphère, ambiguïtés).
- Un troisième jeu avec deux épisodes de multitrajet haute fréquence illustre les limites du filtre sidéral.

## Pertinence pour le projet
- Idée applicable à une antenne fixe : la base ENSMM (et le point statique A–B) voit la même géométrie multitrajet chaque jour. Le multitrajet code de plusieurs mètres en SPP pourrait être estimé le jour J−1 et soustrait le jour J.
- Condition forte : environnement et antenne inchangés d'un jour à l'autre ; ne sert pas en mobile.
- Attention : l'article travaille en phase sans ionosphère GPS ; pour le code et un récepteur SDR à une seule fréquence par canal, il faudrait réadapter (non testé dans l'article). Période de répétition de Galileo différente de celle du GPS (non traité ici).
