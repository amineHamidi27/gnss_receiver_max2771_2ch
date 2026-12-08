# A VIO-aided partial ambiguity resolution for RTK positioning in complex urban environments

**Auteurs :** (équipe Tsinghua / Sino) — voir article
**Revue :** GPS Solutions, vol. 30, article 34 (2026)
**Publié :** 5 décembre 2025 — Open access
**DOI :** https://doi.org/10.1007/s10291-025-01992-9
**Note :** PDF original bloqué par le challenge anti-robot de Springer ; ce fichier est l'extrait texte complet.

## Résumé
En milieu urbain, les erreurs GNSS (surtout sur les pseudodistances) rendent la **résolution partielle d'ambiguïté (PAR)** difficile : les métriques classiques (SNR, variance de l'ambiguïté flottante) perdent leur pouvoir discriminant et l'espace de recherche explose.

Proposition : une **PAR aidée par VIO** (vision + IMU), dans un cadre semi-tightly coupled :
- **classement des satellites** aidé par les prédictions VIO ;
- **lissage des pseudodistances double différence** ;
- **détection des faux fix** dans le domaine position (3 tests du chi²) ;
- **ISRP** (Iterative Satellite Remove Process) pour retirer les satellites douteux.

## Résultats clés
- Simulation (6 min) + réel (60 min en milieu urbain).
- Taux de fix **92,7 %** (contre 97,2 % pour FixPosition et 88,7 % pour Sino).
- RMS E/N de la solution fixe : **0,02 m / 0,03 m**.

## Pertinence pour le projet
La partie VIO est surdimensionnée pour une ligne de base de 6 cm, mais deux idées sont directement transposables au problème du **non-fix RTK A→B** :
1. **détection de faux fix dans le domaine position** (au lieu de se fier au seul ratio) ;
2. **classement/élimination itérative des satellites** avant de lever l'ambiguïté.
