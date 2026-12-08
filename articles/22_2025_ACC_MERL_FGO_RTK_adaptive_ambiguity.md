# GNSS-RTK Factor Graph Optimization with Adaptive Ambiguity Noise

**Auteurs :** Yingjie Hu, Stefano Di Cairano, Karl Berntorp (MERL)
**Conférence :** American Control Conference (ACC) 2025 — MERL TR2025-102, 9 juil. 2025
**Lien :** https://merl.com/publications/docs/TR2025-102.pdf
**Statut :** PDF (9 pages, accès libre).

## Résumé
Optimisation par graphe de facteurs (FGO) en deux étapes pour le RTK. Étape 1 : solution flottante incluant les ambiguïtés entières, dont l'évolution temporelle suit un modèle adaptatif qui tolère les sauts de cycle (variance σ_jump lors d'un saut, σ_stay sinon ; règle empirique σ_jump ≈ amplitude maximale du saut, 0,01 < σ_stay < 0,4). Fixation par LAMBDA. Étape 2 : seconde optimisation avec ambiguïtés fixées pour obtenir position et vitesse.

## Résultats clés (simulation)
- 300 tirages Monte Carlo, pas de 0,1 s, 300 pas par simulation, fenêtre glissante T = 90 ; sauts de cycle simulés par marche aléatoire discrète.
- FGO sans modèle adaptatif : RMSE de position stabilisé vers 0,6 m, nettement pire que les deux méthodes à ambiguïté adaptative.
- La méthode proposée a la plus faible RMSE et converge plus vite que le filtre de Kalman à entiers mixtes (MIKF) ; le RMSE baisse quand la fenêtre passe de 50 à 70 puis 90.
- Résultats en simulation uniquement ; pas de données réelles.

## Pertinence pour le projet
- Traite exactement le cas des faux fix venant de sauts de cycle non signalés : au lieu de supposer l'ambiguïté constante, on la laisse évoluer avec une variance qui s'élargit quand un saut est détecté. C'est la suite logique du détecteur TDCP actuel : lui fournir le flag de saut pour ouvrir σ_jump.
- Dans RTKLIB 2.4.3, l équivalent serait de réinitialiser ou d élargir la variance de l ambiguïté sur flag de saut (paramètre exact à identifier dans le code) ; non testé ici.
- Coût de calcul élevé (CasADi/Ipopt sous Matlab) : retenir l'idée, pas l'implémentation.
