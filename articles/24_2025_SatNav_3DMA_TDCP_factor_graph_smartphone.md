# 3D map-aided smartphone GNSS positioning with TDCP-constrained clustering and factor graph optimization

**Auteurs :** équipes de China University of Mining and Technology et Shandong Jianzhu University (premier auteur « Liu » indiqué dans la demande, non confirmé) — le titre exact n'a pas été vérifié sur la page éditeur.
**Revue :** Satellite Navigation, 2025
**DOI :** https://doi.org/10.1186/s43020-025-00185-6
**Lien :** https://link.springer.com/article/10.1186/s43020-025-00185-6
**Statut :** RÉSUMÉ — la page Springer redirige vers une authentification (aucun PDF obtenu). Contenu tiré d'un communiqué de presse (Newswise / Chinese Academy of Sciences, 26 déc. 2025).

## Résumé (selon le communiqué)
Cadre d'optimisation par graphe de facteurs étroitement couplé qui fusionne une carte 3D de la ville avec pseudodistances, Doppler et différences de phase dans le temps (TDCP). Éléments : contraintes TDCP ajoutées au score de visibilité du « shadow matching » ; appariement probabiliste à la route ; regroupement par RANSAC pour choisir une solution quand les candidats sont multimodaux ; fusion sur époques consécutives avec contraintes d'horloge.

## Résultats clés (selon le communiqué)
- Campus dense, forte obstruction : erreur horizontale ≤ 3 m pour 76,7 % des époques, ≤ 5 m pour 93,1 %.
- Aucun gain chiffré face aux autres méthodes dans le communiqué (« nettement supérieur » seulement).

## Pertinence pour le projet
- Pas de carte 3D à la base ENSMM, donc la partie shadow matching est hors de portée. Ce qui reste utile : le TDCP comme contrainte entre époques et comme test de cohérence des candidats, proche du détecteur de sauts de cycle TDCP déjà en place.
- Les chiffres (3–5 m) correspondent à du smartphone en canyon urbain, très au-dessus des objectifs RTK d'EliseSDR : à lire comme référence de robustesse, pas comme cible.
- À relire sur le texte intégral avant toute décision (chiffres du communiqué seulement).
