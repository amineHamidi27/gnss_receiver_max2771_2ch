# A Novel Method for Mitigating the GPS Multipath Effect Based on a Multi-Point Hemispherical Grid Model (MHGM)

**Auteurs :** Yawei Wang, Xuan Zou, Chenlong Deng, Weiming Tang, Yangyang Li, Yongfeng Zhang, Jin Feng (Wuhan University)
**Revue :** Remote Sensing 12(18):3045, 18 sept. 2020 — Open access
**DOI :** https://doi.org/10.3390/rs12183045
**Lien :** https://mdpi-res.com/d_attachment/remotesensing/remotesensing-12-03045/article_deploy/remotesensing-12-03045.pdf
**Statut :** PDF (18 pages).

## Résumé
L'hémisphère autour de la station est découpé en grille ; l'erreur de multitrajet est paramétrée aux points de la grille à partir des résidus observés-moins-calculés (OMC) en double différence des jours précédents. La méthode ne dépend pas du matériel ni du logiciel. Elle permet aussi de localiser en direction les sources de réflexion.

## Résultats clés
- Essais avec ou sans écran réfléchissant (multitrajet fort / faible).
- Avec les données de la veille : RMS des OMC DD réduit en moyenne de 63,3 % (MHGM) contre 63,0 % (filtre sidéral) ; meilleur que le modèle de site empirique (ESM).
- Avec plusieurs jours d'historique : environ 75,6 % d'amélioration dans un cas du tableau (stratégies M2–M7) ; peu de différence entre M2 et M7.
- Les résultats de positionnement cinématique suivent ceux des RMS OMC.

## Pertinence pour le projet
- Cible la phase (limite théorique λ/4, soit ~4,8 cm en L1), donc plus pertinent pour la qualité du fix RTK que pour les mètres de code.
- Applicable à la base et au rover statiques : les OMC DD de l'ensemble A–B, répétés d'un jour à l'autre, donneraient une carte de multitrajet. La carte des directions de réflexion aide aussi à choisir l'emplacement de l'antenne (J4).
- Hors calibrage d'un site fixe, pas d'usage en mobile.
