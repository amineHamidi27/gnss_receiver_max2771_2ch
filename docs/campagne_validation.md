# Campagne de validation EliseSDR (avant le rapport final)

Objectif : des résultats propres et reproductibles, chaque chiffre du rapport adossé à une session enregistrée
et à ses figures générées par `tools/session_figs.py`.

## Réglages communs (à vérifier avant chaque session)
| Réglage | Valeur |
|---|---|
| Conf | elise_L1E1B1_L2E5bB2_24MHz |
| Boucles | DLL 0,25 Hz, PLL 10 Hz, FLL 10 / 5 Hz (auto loops off) |
| RTK | L1+L2, GPS+GAL+BDS, ratio 3, AR continu, TDCP on, Minimum ambiguities 8, C/N0 weighting on, Start-up guard off |
| Câble | câble USB validé (pas celui des erreurs -71) |

## Sessions
| # | Session | Durée | Antennes | Mode RTK | Ce qu'elle prouve |
|---|---|---|---|---|---|
| S1 | Statique longue | 60 min | immobiles | statique | taux de fix, faux fix, précision sur une durée significative |
| S2 | Démarrages répétés | 20 min | immobiles | statique | temps au 1er fix : 5 redémarrages RTK seul (récepteur en marche), 1 redémarrage à froid |
| S3 | Cinématique immobile | 15 min | immobiles | cinématique | fix et faux fix sans hypothèse d'immobilité |
| S4 | Déplacement contrôlé | 15 min | glisser 30 cm sans tourner, mesuré à la règle, 2 min immobile avant/après, pas de redémarrage | cinématique | le RTK mesure le déplacement réel |
| S5 | Position sans RTK | 15 min | immobiles | (RTK on ou off) | Position Kalman filter + Smoothing slip check on : erreur et sauts de la position simple |
| S6 | Ciel dégagé (si possible) | 15 min | loin des murs | statique | effet de l'environnement (comparer au rebord de fenêtre) |

## Pour chaque session
1. Lancer EliseSDR, puis la base :
   `./tools/enregistre_base.sh data/campagne_<date>_<Sx> <minutes>`
2. Noter l'heure de chaque action (redémarrage, déplacement).
3. À la fin : copier le `.rtcm3` de l'appli en `rover.rtcm3` dans le dossier, puis
   `python3 -I tools/session_figs.py data/campagne_<date>_<Sx> --log ~/EliseSDR/<session>.log --pos ~/EliseSDR/<rtk>.pos [...]`
   (référence auto = statique ; pour S4 donner `--ref` de la session S3 au même endroit, la référence auto suppose l'antenne immobile).
4. Les figures et `figures/resume.md` vont dans le rapport.
