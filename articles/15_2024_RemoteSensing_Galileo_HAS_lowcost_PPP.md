# Affordable Real-Time PPP — Combining Low-Cost GNSS Receivers with Galileo HAS Corrections in Static, Pseudo-Kinematic, and UAV Experiments

**Auteurs :** Grzegorz Marut, Tomasz Hadas, Kamil Kazmierski, Jaroslaw Bosy (Univ. Wrocław)
**Revue :** Remote Sensing 16(21):4008, 2024 — Open access
**DOI :** https://doi.org/10.3390/rs16214008
**Lien :** https://www.mdpi.com/2072-4292/16/21/4008
**Note :** PDF téléchargé via `mdpi-res.com` (la page MDPI renvoie « Access Denied » à curl). Le titre demandé en tâche correspond au résumé EGU25-8972 (« Advancing Real-Time GNSS Applications: Performance of Galileo HAS in Precision Navigation and Low-Cost Receiver Integration », Marut, Hadas, Kazmierski, Kudłacik, Bosy) ; le résumé EGU n'a pas de PDF, le contenu ci-dessous vient de l'article MDPI.

## Résumé
Le service Galileo HAS (gratuit) vise en PPP temps réel 20 cm (H) et 40 cm (V) à 95 % en 300 s. L'article teste HAS avec des récepteurs bas coût (u-blox ZED-F9P + antennes ArduSimple trois bandes, GPS L1/L2 + Galileo E1/E5b) et les compare à des récepteurs géodésiques colocalisés : statique, pseudo-cinématique, puis drone (Seagull #GPK2).

## Résultats clés (lus dans le PDF)
- Précision statique centimétrique, comparable au géodésique ; en pseudo-cinématique, dégradation de précision jusqu'à 30 % pour le bas coût, mais restant décimétrique.
- Temps de convergence moyens en statique : 16 min (N), 30 min (E), 14 min (U) pour atteindre 20/20/40 cm ; jamais < 300 s comme annoncé. En pseudo-cinématique, +10 à +40 min.
- 5 cm atteints après plus de 1 h 40 (N), 4 h 18 (E) ; 10 cm (U) après 1 h 13.
- Altitude du drone : écart-type vs tachéomètre < 45 mm ; biais dû à l'absence de modèle PCO/PCV de l'antenne bas coût et au décalage du repère HAS.
- Résumé EGU25-8972 : précision < 10 cm pour les deux types de récepteurs ; HAS en retrait sur la précision verticale par rapport à d'autres flux de corrections.

## Pertinence pour le projet
- Donne un ordre de grandeur réaliste du PPP avec matériel bas coût : décimétrique en cinématique, convergence de dizaines de minutes. Utile pour fixer l'attente d'un mode « sans base » d'EliseSDR (SPP corrigé / PPP), pas pour remplacer le RTK à ~200 m de l'ENSMM.
- Les corrections HAS sont diffusées sur Galileo E6-B (diffusion internet à vérifier). L'antenne J4 (1210–1250 MHz) ne couvre pas E6 : il faudrait une source de corrections externe (non vérifié dans l'article).
- Confirme que l'absence de PCO/PCV d'antenne limite surtout la composante verticale : à garder en tête pour le patch utilisé.
