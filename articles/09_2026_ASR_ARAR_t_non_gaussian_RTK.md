# An advanced resilient ambiguity resolution strategy accounting for non-Gaussian distribution for urban GNSS real-time kinematic positioning

**Auteurs :** Wei Zhan, Xiufeng He, Yijie Huang, Hao Yang, Xinzhe Xu, Jinwen Zeng
**Revue :** Advances in Space Research, vol. 78, n° 3, pp. 2085–2099
**Parution :** 1er août 2026
**Lien :** https://www.sciencedirect.com/science/article/pii/S027311772600654X
**Note :** Article payant (Elsevier). Ce fichier contient le résumé et les résultats principaux.

## Résumé
La stratégie **RAR** (Resilient Ambiguity Resolution) existante fonctionne en environnement complexe mais ignore les hypothèses de distribution des erreurs d'observation. Les auteurs proposent une stratégie **ARAR-t** qui intègre des distributions à queues lourdes, en particulier la **distribution multivariée de Student (t)**, pour mieux représenter les erreurs GNSS. La stratégie adapte aussi les seuils aux différences de biais de cycle fractionnaire et au nombre de candidats selon la distribution.

## Résultats clés
- Milieu urbain moyen : par rapport à la solution **ILS**, amélioration de **51,4 % (E)**, **37,5 % (N)** et **60,6 % (U)**.
- Milieu urbain dense : gain vertical moyen de **53,4 % vs ILS** et **12,8 % vs TRAR**.
- Pire jeu de données : erreur verticale **0,656 m (ILS) → 0,510 m (TRAR) → 0,417 m (ARAR-t)**.
- La distribution de **Laplace** donne des résultats comparables à ARAR-t dans la plupart des cas ; la distribution **Minmax** est inadaptée.

## Pertinence pour le projet
Les résidus d'un récepteur bas coût en environnement masqué (ton cas : patch sans plan de masse, ciel partiellement obstrué) sont typiquement **non gaussiens à queues lourdes**. Un faux fix sur une base de 6 cm peut venir d'un seuil de validation calibré pour du bruit gaussien. Piste : remplacer le test de ratio classique par une validation robuste (t multivariée / Laplace) et étudier la distribution des résidus A–B.
