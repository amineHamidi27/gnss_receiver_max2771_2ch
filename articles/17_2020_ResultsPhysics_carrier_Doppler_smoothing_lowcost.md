# Assessment of the performance of carrier-phase and Doppler smoothing code for low-cost GNSS receiver positioning

**Auteurs :** Houxiang Zhou, Zishen Li, Cheng Liu, Jiajia Xu, Shuhui Li, Kai Zhou
**Revue :** Results in Physics, vol. 19, art. 103574, déc. 2020
**DOI :** https://doi.org/10.1016/j.rinp.2020.103574
**Lien (DOAJ) :** https://doaj.org/article/d2f823072e9d45e89cd210ebb85fdc4a
**Statut :** RÉSUMÉ — DOAJ, doi.org et ScienceDirect renvoient un challenge anti-robot ; les informations viennent du résumé relayé par une recherche web. DOI et volume non vérifiés directement sur la page éditeur.

## Résumé
Le bruit des pseudodistances limite le positionnement. Les auteurs comparent le lissage du code par la phase porteuse (Hatch) et par le Doppler. Ils déterminent d'abord la meilleure fenêtre de lissage pour chaque méthode, puis testent en statique et cinématique, ciel dégagé et obstrué, avec un récepteur bas coût.

## Résultats clés (selon le résumé)
- Les deux lissages amènent la précision au niveau métrique.
- Statique : lissage phase meilleur que Doppler en ciel dégagé, moins bon en environnement obstrué.
- Cinématique : lissage phase légèrement meilleur en ciel dégagé, nettement moins bon que le Doppler avec obstruction.
- Chiffres détaillés (RMS, fenêtres optimales) : non lus.

## Pertinence pour le projet
- Piste directe contre le multitrajet code de plusieurs mètres en SPP : lisser le code avant le calcul de position. Le lissage par la phase est sensible aux sauts de cycle : il doit être réinitialisé par le détecteur TDCP existant, sinon il propage l'erreur.
- Le résultat « Doppler plus robuste que la phase sous obstruction » est cohérent avec un signal bruité de SDR avec patch ; le Doppler est déjà fourni par Pocket SDR.
- À tester dans le pipeline : filtre de Hatch avec fenêtre ajustable et remise à zéro sur saut de cycle ; mesurer le RMS SPP avant/après sur les logs ENSMM.
