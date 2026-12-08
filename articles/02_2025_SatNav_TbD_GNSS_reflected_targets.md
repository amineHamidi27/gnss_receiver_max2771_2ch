# An improved track-before-detect method for moving target detection using GNSS reflected signals

**Auteurs :** Zhenyu He, Yang Yang, Wu Chen, Yi Mao
**Revue :** Satellite Navigation, vol. 6, article 24 (2025)
**Publié :** 1er septembre 2025 — Open access (CC-BY)
**DOI :** https://doi.org/10.1186/s43020-025-00176-7
**Note :** PDF original bloqué par le challenge anti-robot de Springer ; ce fichier est l'extrait texte complet.

## Résumé
Les signaux réfléchis GNSS permettent de détecter des cibles mobiles par intégration longue. Mais sur un temps d'intégration long, le mouvement réel de la cible ne correspond plus au modèle de mouvement supposé, ce qui dégrade la détection. Les auteurs proposent une méthode **Track-before-Detect (TbD) à deux étages** :

1. **LTHI (Long-Time Hybrid Integration)** : corrige les migrations en distance et en Doppler dues au mouvement, et concentre l'énergie de la cible dans un scan.
2. **Traitement récursif multi-scans** : les listes de plots extraites de plusieurs scans sont traitées récursivement en exploitant les contraintes cinématiques de la cible, pour accumuler l'énergie.

## Résultats clés
- Performance de détection et précision d'estimation des paramètres de mouvement **comparables au DP-TbD**, mais **temps de calcul nettement plus faible**.
- Scénario à 3 cibles (manœuvrante + non manœuvrante) : RMSE inférieure à la résolution unitaire et au pas d'échantillonnage.
- Expérience réelle : navire de fret suivi avec **3 satellites GPS** ; trajectoire cohérente avec l'AIS, RMSE de vitesse **< 1 m/s**.

## Pertinence pour le projet
Répond directement aux limites de `radar_caf.py` :
- intégration cohérente de 1 s sans correction de migration range/Doppler ;
- détection mono-scan avec seuil fixe (13 dB) au lieu d'un TbD multi-scans ;
- une seule cible et un seul PRN.
À implémenter : LTHI (correction de migration) puis association multi-scans avec contraintes cinématiques.
