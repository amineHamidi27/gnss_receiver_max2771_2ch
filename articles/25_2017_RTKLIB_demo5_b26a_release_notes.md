# RTKLIB demo5 b26a — notes de version (commit c9cc21c2)

**Auteur :** Tim Everett (branche demo5 de RTKLIB)
**Date :** 6 fév. 2017
**Lien :** https://gitlab.iri.upc.edu/labrobotica/algorithms/RTKLIB/-/commit/c9cc21c22adeaa1214771b86e3fe9b506bdf6174
**Statut :** RÉSUMÉ — message de commit lu en entier (page GitLab accessible). Pas de PDF : fichier `.md` uniquement.

## Contenu (message du commit, traduit)
- Nouvelle option `pos2-rcvstds` (on/off) : intègre les écarts-types de code et de phase estimés par le récepteur dans les variances de mesure.
- Encodage de ces écarts-types dans les RINEX d'observation harmonisé pour tous les récepteurs.
- Nouvelle option `pos2-mindropsats` : à chaque époque où le nombre de satellites dépasse une limite configurable, un seul satellite (différent à chaque époque) est exclu de la résolution d'ambiguïté ; s'il y a une amélioration significative du ratio AR, il est retiré de la liste utilisée pour l'AR.
- Mode static-start : retour en statique et réinitialisation de la position si le rover est resté inactif plus de 5 minutes.
- Nettoyage mineur.

## Pertinence pour le projet
- `pos2-mindropsats` vise exactement un ratio bloqué : un satellite multitrajet empêche le fix, son exclusion à l'AR peut relever le ratio. Même idée que l'élimination itérative des satellites de l'article #08 (ISRP). Risque : faux fix si le satellite retiré était le bon (à valider avec la détection de faux fix).
- `pos2-rcvstds` suppose que le récepteur fournit des écarts-types dans le RINEX ; Pocket SDR en fournit-il ? Non vérifié. Les options ne sont présentes que dans le fork demo5, pas dans RTKLIB 2.4.3 : à confirmer avant tout test (le projet utilise 2.4.3).
- Je n'ai pas lu le code du commit ; seul le message est cité.
