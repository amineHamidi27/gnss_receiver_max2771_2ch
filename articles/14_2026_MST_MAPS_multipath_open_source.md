# MAPS: Open-source GNSS multipath analysis and processing software

**Auteurs :** Zhetao Zhang, Jingjing Yang, Haijun Yuan
**Revue :** Measurement Science and Technology, vol. 37, n° 4, 046306
**Publié :** 29 janvier 2026
**DOI :** https://doi.org/10.1088/1361-6501/ae2945
**Note :** Article payant (IOP). Ce fichier contient le résumé et les fonctionnalités principales.

## Résumé
**MAPS** est un logiciel open-source (MATLAB 2021a) qui intègre systématiquement l'analyse et le traitement du multipath GNSS. Il comporte deux modules :

1. **Analyse du multipath** : combinaison de multipath sur le code, trois méthodes d'estimation du multipath, et construction d'une **fonction template C/N0**.
2. **Traitement du multipath** : **sidereal filtering (SF)** et **multipath hemispherical map (MHM)**, avec **5 types de modèles MHM** et **2 types de modèles SF**, plus des stratégies raffinées.

Les résultats d'analyse et de modélisation peuvent être tracés directement.

## Résultats clés
- Expériences dédiées démontrant la précision et la fiabilité de MAPS pour l'analyse/traitement multi-GNSS du multipath.
- Comble un manque : peu d'outils open-source couvrent à la fois l'analyse et le traitement du multipath.

## Pertinence pour le projet
Référence directe pour `software/weak_signal_multipath/` et ton suivi MEDLL : MAPS fournit des implémentations de référence (MHM, SF, template C/N0) pour comparer tes résidus et modéliser le multipath de tes deux antennes.
