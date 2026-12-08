# Open-Source Factor Graph Optimization Package for GNSS: Examples and Applications

**Auteur :** Taro Suzuki (Chiba Institute of Technology)
**Publication :** arXiv:2502.08158 [cs.RO], 12 fév. 2025
**Lien :** https://arxiv.org/pdf/2502.08158
**Statut :** PDF (9 pages).

## Résumé
Présente `gtsam_gnss`, bibliothèque open source de FGO pour le GNSS, reposant sur GTSAM et MatRTKLIB (du même auteur). Elle sépare le prétraitement des observations de l'optimisation et décrit les facteurs GNSS simplement (pseudodistance, double différence de phase, Doppler, TDCP, horloge, mouvement). Trois exemples sont fournis.

## Résultats clés (lus dans le PDF)
- Exemple 1 (urbain, jeu PPC, rejet < 35 dB-Hz ou élévation < 15°) : l'estimateur robuste de Huber réduit nettement les grosses erreurs dues au multitrajet NLOS par rapport au seuillage seul (courbes de distribution cumulée, pas de valeur chiffrée dans le texte).
- Exemple 2 (résolution d'ambiguïté, LAMBDA, seuil de ratio 2,0) : taux de fix 40,8 % pour le modèle 1 (DD code + phase), 51,4 % pour le modèle 2 (ajout du Doppler et d'une contrainte de mouvement).
- Exemple 3 : positionnement smartphone (Smartphone Decimeter Challenge 2023), précision décimétrique ; l'auteur cite 1re place 2021 et 2022, 2e place 2023.
- Le facteur TDCP est précis mais exige un bon traitement des sauts de cycle (la disponibilité est inférieure à celle du Doppler).

## Pertinence pour le projet
- L'exemple 2 est un cas voisin du ratio bloqué : l'ajout du Doppler améliore le flottant et donc le ratio. Piste pour EliseSDR : utiliser le Doppler/TDCP de Pocket SDR comme contrainte de mouvement avant de lever l'ambiguïté.
- Exemple 1 : le Huber appliqué au code est une alternative au seuillage C/N0/élévation pour les mètres de multitrajet en SPP.
- Le code peut servir de banc d'essai hors ligne à partir de fichiers RINEX ; la compatibilité avec les RINEX de Pocket SDR n'est pas vérifiée.
