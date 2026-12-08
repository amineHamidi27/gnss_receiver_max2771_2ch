# Galileo HAS: A Performance Assessment in Urban Driving Environments

**Auteurs :** Ding Yi, Sunil Bisnath (York University), Nacer Naciri (JPL), F. Javier de Blas (EUSPA), Roberto Capua (Sogei)
**Publication :** Inside GNSS, 7 décembre 2023 (article de magazine, accès libre)
**Lien :** https://insidegnss.com/galileo-has-a-performance-assessment-in-urban-driving-environments/
**Statut :** RÉSUMÉ — la page est lisible mais je n'ai obtenu qu'une synthèse automatique ; les tableaux (ex. Table 4) ne sont pas reproduits. Les chiffres ci-dessous sont ceux rapportés par cette synthèse.

## Résumé
Évaluation de HAS en PPP lors de quatre essais véhicule près de York University (Toronto), sur trajets similaires avec profils de multitrajet différents. Deux chaînes : géodésique (NovAtel SPAN OEM7) et bas coût (Septentrio mosaic-X5, antenne patch Tallysman, IMU Xsens MTi-7). Référence : base NovAtel OEM7 à moins de 5 km, traitement Inertial Explorer.

## Résultats clés
- Disponibilité des corrections (22–29 juil. 2023) : orbite Galileo ~100 %, GPS ~98 % ; horloge Galileo 99 %, GPS 92 %.
- SISRE vs CODE : orbite ~11 cm, horloge ~16 cm. Biais de phase non disponibles : pas de PPP-AR.
- HAS PPP plus précis et stable que le SPP (meilleurs percentiles 68/95 % et RMS).
- HAS vs CNES ultra-rapide (flottant, seuil 50 cm) : CNES 95 % = 0,8 m, RMS 0,6 m ; HAS 95 % = 1,1 m, RMS 0,7 m.
- Couplage serré IMU : RMS horizontal 0,5 m pour HAS et CNES ; amélioration RMS 67 % (CNES) et 75 % (HAS) sur le jeu 1.
- Temps de convergence : non mesurés dans l'article (cibles de conception : 300 s en SL1, < 100 s PPP-RTK SL2).

## Pertinence pour le projet
- Chiffre de comparaison pour l'urbain : même avec un récepteur multifréquence correct, le PPP-HAS reste à ~0,5–1 m en conduite urbaine. Cela relativise l'espoir d'un PPP « sans base » pour résoudre les mètres de multitrajet code d'EliseSDR en SPP.
- L'effet de l'IMU est fort mais EliseSDR n'a pas d'IMU ; le TDCP déjà utilisé pour détecter les sauts de cycle joue un rôle voisin (contrainte de mouvement entre époques).
- Corrections HAS en E6 : hors bande de l'antenne J4.
