# Labo : tests à l'oscilloscope et au générateur (carte MAX2771 + FX2LP)

Matériel : oscilloscope, générateur de fonctions (modèle : ________ , fréquence max : ________).
Photos de l'écran à chaque test, nommées `test<N>_<description>.jpg`, à mettre dans ce dossier.

## Sécurité
- J1 et J4 portent 5 V continu (bias-T antenne), sans fusible : ne pas court-circuiter avec la masse de la sonde.
- Le générateur va sur le scope, pas sur la carte (sauf test 5, après vérification du schéma).

## 1. Sauts du TCXO, par battement (priorité 1)
Générateur : sinus 24,000000 MHz, voie 1 = déclenchement. TCXO (J2) sur voie 2.
La voie 2 défile : vitesse de défilement = écart de fréquence (1 tour de 360° par seconde = 1 Hz).
Un saut de 13 ppb (20 Hz à L1) = 0,3 Hz à 24 MHz = changement de vitesse ou de sens du défilement.

| Situation | Défilement (lent, rapide, sauts ?) | Phase mesurée si possible |
|---|---|---|
| Carte branchée, au repos | | |
| Session EliseSDR active (USB) | | |
| Souffle sur la carte | | |
| Doigt près du TCXO (chaleur) | | |
| Tapotement de la carte | | |
| Antenne branchée / débranchée | | |

## 2. Alimentation du TCXO
Couplage AC, limite de bande 20 MHz, broche VCC du TCXO.

| Situation | Ondulation crête-à-crête | Pics synchronisés avec l'USB ? |
|---|---|---|
| Au repos | | |
| Session EliseSDR | | |

## 3. Horloge de l'ADC (IFCLK, sortie CLKOUT de CH1)
| Configuration | Fréquence | Rapport cyclique | Périodes (toutes égales ?) |
|---|---|---|---|
| L1L2 12 MHz | | | |
| L1L2 4 MHz (attendu : toutes à 250 ns) | | | |
| L1L1 4,092 MHz (attendu : mélange 250 / 292 ns) | | | |

Bonus : une ligne de données I/Q avec IFCLK, marge entre changement de donnée et front d'horloge : ______ ns.

## 4. Verrouillage des synthétiseurs (LD)
PD5 = LD CH1, PD4 = LD CH2 (inversées par rapport à Pocket SDR, d'après la doc hardware).
Déclenchement normal sur front descendant, session EliseSDR de 15-20 min.

| Voie | Niveau au repos | Nombre de déclenchements en ___ min | Heures |
|---|---|---|---|
| CH1 (PD5) | | | |
| CH2 (PD4) | | | |

## 5. Horloge externe sur J2 (seulement après vérification du schéma)
Ne jamais injecter le générateur dans J2 pendant que le TCXO pilote J2.

## 6. Contrôles de base
| Point | Mesure |
|---|---|
| 5 V J1 (CH1) | |
| 5 V J4 (CH2) | |
| 3,3 V | |
| 1,8 V | |
