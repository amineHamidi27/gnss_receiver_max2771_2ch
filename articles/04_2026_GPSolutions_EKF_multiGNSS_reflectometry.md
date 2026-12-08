# Ground-based high-frequency sea level monitoring from multi-GNSS reflectometry using extended Kalman filtering

**Auteurs :** A. Pira, A. Santamaría-Gómez, G. Wöppelmann
**Revue :** GPS Solutions (2026)
**Publié :** 26 novembre 2025 — Open access (CC-BY-NC-ND)
**DOI :** https://doi.org/10.1007/s10291-025-01972-z
**Note :** PDF original bloqué par le challenge anti-robot de Springer ; ce fichier est l'extrait texte complet.

## Résumé
Mesure de niveau de mer par **GNSS-IR** (GNSS Interferometric Reflectometry) : on exploite les franges d'interférence entre le signal direct et le signal réfléchi par la surface, visibles dans le rapport C/N0. Le papier propose un **filtre de Kalman étendu (EKF)** qui estime continûment la hauteur de réflexion, avec une fréquence d'échantillonnage égale à celle des observations GNSS (20 à 30 s).

Pour éviter les décrochages en environnement dynamique :
- observations **multi-constellations** (redondance) ;
- intégration d'un **modèle de marée** comme contrainte.

## Résultats clés
- Trois sites côtiers : **Brest**, **Sète** (France) et **Cedar Key** (USA), au moins un an de données.
- RMSD ≈ **2,5 cm** par rapport aux marégraphes classiques.
- Cedar Key : événement de **baisse de 70 cm** pendant l'ouragan Milton (2024) résolu avec RMSD **2,0 cm**.
- Sur des échelles mensuelles : RMSD jusqu'à **1,6 cm**.

## Pertinence pour le projet
C'est le pendant « altimètre » de l'idée de radar passif : avec **2× MAX2771**, une antenne vers le ciel (direct) et une vers le sol/eau (réfléchi), on peut reproduire un GNSS-IR. Le papier donne la chaîne de traitement (EKF + modèle de marée) et des références de validation (Brest est proche de Besançon en termes de données IGS).
