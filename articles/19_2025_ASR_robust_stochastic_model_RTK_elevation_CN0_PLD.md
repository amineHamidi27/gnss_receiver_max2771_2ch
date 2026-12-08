# A robust stochastic model for GNSS real-time kinematic positioning in challenging environments via combining elevation-angle, C/N0, and PLD

**Auteurs :** Dai et al. (premier auteur d'après une recherche web, non vérifié)
**Revue :** Advances in Space Research, 2025
**DOI :** 10.1016/j.asr.2025.09.039 (d'après une recherche web, non vérifié sur la page éditeur)
**Lien :** https://www.sciencedirect.com/science/article/abs/pii/S0273117725010324
**Statut :** RÉSUMÉ — page ScienceDirect inaccessible (403 / challenge). Seule la description issue d'une recherche web est archivée ; aucun résultat chiffré lu. Le sigle PLD n'est pas défini dans les extraits consultés.

## Résumé (selon l'extrait de recherche)
Les modèles stochastiques fondés sur un seul indicateur de qualité (élévation) sont inadaptés au RTK en environnement difficile. Les auteurs construisent une fonction gabarit du C/N0 en fonction de l'élévation, puis une fonction gabarit du PLD en fonction du C/N0 ; l'écart entre la mesure et le gabarit fixe le poids de l'observation. Une estimation robuste renforce la fiabilité du modèle. Essais : ciel dégagé, canyon urbain, mur-rideau en verre, zone sous arbres.

## Résultats clés
Non lus. À récupérer sur le texte intégral (taux de fix, précision par scénario).

## Pertinence pour le projet
- Même famille que l'article #18, mais appliquée au RTK : le ratio bloqué vers 3 peut venir d'une matrice de variance trop optimiste pour des mesures multitrajet. Un modèle élévation + C/N0 + robuste donne une piste pour pondérer les doubles différences.
- Dans RTKLIB, le point d'entrée est le calcul de variance des observations (`varerr`) ; une modification locale est possible mais non testée ici.
- À lire en entier avant de décider d'une implémentation (définition de PLD, coût de calcul).
