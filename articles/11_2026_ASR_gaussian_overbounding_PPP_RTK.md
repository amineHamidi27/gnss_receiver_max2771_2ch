# Investigation of performance improvement in GNSS PPP-RTK ambiguity resolution via Gaussian overbounding for heavy-tailed error modeling

**Auteurs :** Yuan Li, Penggao Yan, Li-Ta Hsu
**Revue :** Advances in Space Research, vol. 77, n° 7, pp. 7634–7649
**Parution :** 1er avril 2026
**Lien :** https://www.sciencedirect.com/science/article/pii/S0273117726001602
**Note :** Article payant (Elsevier). Ce fichier contient le résumé et les résultats principaux.

## Résumé
Les mesures GNSS présentent des distributions d'erreur à **queues lourdes** (kurtosis > 3) dues au multipath, au bruit coloré et aux erreurs systématiques résiduelles. Les modèles stochastiques classiques (gaussien, basé sur l'élévation ou le C/N0) sont mal spécifiés, ce qui provoque des **faux fix** (miss detection) même avec LAMBDA.

Proposition : utiliser le **Gaussian CDF overbounding** (méthode issue de l'intégrité aéronautique) pour modéliser séparément les erreurs de pseudodistance et de phase porteuse dans un cadre **PPP-RTK UDUC WLS simple époque**.

## Résultats clés
- Simulations Monte-Carlo : le modèle par overbound **réduit le taux de miss detection** et limite la dégradation de la fiabilité de l'AR sous erreurs à queues lourdes.
- Expériences réelles : le **RMSE 3D de la solution fixe diminue de 18,34 % en moyenne**.

## Pertinence pour le projet
C'est l'explication théorique la plus probable de ton **faux fix à 6 cm** : sous-estimation de l'incertitude des mesures → ambiguïté fixée à tort. L'overbounding est une alternative conservatrice au simple test de ratio, et se calcule à partir des résidus observés.
