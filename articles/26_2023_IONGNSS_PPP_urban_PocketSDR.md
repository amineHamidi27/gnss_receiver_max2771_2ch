# Evaluation of Actual Performance of PPP in Urban Areas Using Pocket SDR

**Auteurs :** Tomohiro Ozeki, Nobuaki Kubo, Taro Suzuki, Takuji Ebinuma, Tomoji Takasu (TUMSAT, Chiba Inst. of Technology, Chubu Univ.)
**Conférence :** ION GNSS+ 2023 (présentation, 13 sept. 2023)
**Lien :** https://www.denshi.e.kaiyodai.ac.jp/wp-content/uploads/pdf/content/20230913_ION_GNSS+2023_ozeki.pdf
**Statut :** PDF (20 diapositives, accès libre). C'est un jeu de diapositives, pas un article : les résultats sont dans les figures, je n'ai pas pu en lire de valeurs numériques.

## Résumé
Les auteurs utilisent Pocket SDR (2 voies MAX2771 : L1 1525–1610 MHz, L2/L5/L6 1160–1290 MHz, TCXO 24 MHz) pour suivre le signal QZSS L6E, décoder les messages MADOCA-PPP (Compact SSR) et faire du PPP temps réel avec MADOCALIB (dérivé de RTKLIB 2.4.3 b34). Essais : ciel dégagé (6 juin 2023), multitrajet statique (27 juin) et cinématique (14 juin). Paramètres : masque 15°, C/N0 min 32 dB-Hz, 1 Hz, combinaison sans ionosphère, ZTD estimé, GPS/QZSS/Galileo/GLONASS.

## Résultats clés (conclusion des diapositives)
- Suivi de L6E, décodage du message MADOCA et PPP temps réel réalisés avec Pocket SDR.
- Ciel dégagé : performance de Pocket SDR jugée excellente.
- Multitrajet : problèmes tels que des re-poursuites ; précision MADOCA-PPP dégradée par rapport au ciel dégagé ; C/N0 plus bas qu'en ciel dégagé.
- À bas élévation (< 15°), C/N0 trop faible pour décoder les messages.

## Pertinence pour le projet
- Même matériel qu'EliseSDR (Pocket SDR, MAX2771, base RTKLIB 2.4.3) : confirme la faisabilité d'une chaîne PPP temps réel entièrement open source et donne les paramètres de masque/C/N0 utilisés (15°, 32 dB-Hz) comme point de départ.
- Les corrections viennent de QZSS L6E (fréquence 1278,75 MHz, valeur de mémoire, absente des diapositives lues) : hors de la bande de l'antenne J4 (1210–1250 MHz), donc inutilisable telle quelle pour EliseSDR. Pas de E6 ni de L6.
- La dégradation en multitrajet et les re-poursuites rappellent que le goulot d'étranglement reste la qualité du suivi, avant même le choix de l'algorithme.
