# stm32andmax2771 — récepteur GNSS minimal sur STM32F767ZI

Objectif : un récepteur GNSS autonome et minimal. Les flux I/Q des deux MAX2771 de la carte
arrivent directement sur un **STM32F767ZI**, qui calcule la position en temps réel, sans PC ni FX2LP.

Ce n'est pas un portage de Pocket SDR : c'est un récepteur réduit au strict nécessaire
(GPS L1 C/A d'abord), optimisé pour un microcontrôleur. Pocket SDR
([T. Takasu](https://github.com/tomojitakasu/PocketSDR)) sert de référence pour valider les résultats.

> État : conception. Rien n'est encore implémenté.

## Faisabilité

| | Pocket SDR sur PC | STM32F767ZI |
|---|---|---|
| CPU | x86, plusieurs GHz | Cortex-M7 216 MHz, FPU double, instructions DSP |
| RAM | Go | 512 Ko |
| Débit d'entrée | 24 MHz × 2 voies × 2 bits ≈ 12 Mo/s | **~4 MHz × 1 voie × 2 bits (I+Q sur 1 bit) ≈ 1 Mo/s** |

Le microcontrôleur ne peut pas suivre le format de Pocket SDR. Il peut traiter un signal réduit :

- **Poursuite** : corrélation bit à bit (Ledvina et al.). Les échantillons sur 1 bit sont rangés par 32
  dans un mot ; la corrélation se fait par XOR + comptage de bits, avec des tables pour la porteuse et le code.
  Une ms à 4 MHz tient en ~128 mots. Estimation : 50 à 100 MIPS pour 8 à 10 satellites.
  Le M7 n'ayant pas d'instruction de comptage de bits, on utilise une table de 256 octets.
- **Acquisition** : FFT avec CMSIS-DSP (`arm_cfft_f32`, 4096 points). Démarrage à froid en quelques secondes.
- **Position** : décodage des bits de navigation, pseudo-distances, moindres carrés : négligeable.
  Il faut ~30 s pour recevoir les éphémérides, comme n'importe quel GPS.

Ces chiffres sont des estimations, à mesurer sur la carte (étape 2).

## Interface matérielle

L'interface prévue est le **DCMI** (interface caméra parallèle) : bus 8 bits cadencé par une horloge
externe, transfert DMA en double tampon vers la RAM.

```
MAX2771 U1  I1 I0 Q1 Q0 ──► DCMI D0..D3
MAX2771 U2  I1 I0 Q1 Q0 ──► DCMI D4..D7
CLKOUT (U1)             ──► DCMI_PIXCLK
HSYNC / VSYNC           ──► niveau fixe (capture continue)
SCLK / SDATA / CSN_A / CSN_B ──► GPIO ou SPI (configuration des MAX2771)
```

- Les deux MAX2771 partagent le même TCXO 24 MHz : leurs échantillons restent synchrones.
- Fréquence d'échantillonnage : ramener 24 MHz à ~4 MHz avec le diviseur d'horloge ADC du MAX2771.
  Les valeurs possibles sont à vérifier dans la datasheet.
- Niveaux logiques : 3,3 V des deux côtés.
- Prototype : fils courts depuis la carte actuelle vers une Nucleo-F767ZI, le FX2LP ne pilotant pas les lignes.
- Le connecteur J5 donne SCLK, SDATA et PA7, mais pas CSN_A ni CSN_B : il faut les reprendre ailleurs sur la carte.
  Voir [hardware/](../hardware/).

## Choix d'algorithme : FLL + démodulation différentielle

Le TCXO de la carte dérive de ±15 à 20 Hz sur L1
(voir [l'article TCXO / PLL](../docs/reports/article_tcxo_pll_pocketsdr.md)) : il a fallu une PLL à 20 Hz dans Pocket SDR.
Sur le STM32, la phase n'est pas verrouillée :

- une **FLL seule** suit la fréquence porteuse ;
- les bits de navigation sont lus par **démodulation différentielle** (signe d'un bit comparé au précédent).

Plus simple, moins de calcul, robuste à un oscillateur instable, pour une perte de ~2 à 3 dB de sensibilité.
Piste ultérieure : un VCTCXO piloté par un DAC SPI sur J5, corrigé par le récepteur lui-même.

## Plan de travail

1. **Simulation sur PC (sans matériel)** : convertir les captures existantes au format du STM32
   (4 MHz, 1 bit) et écrire le récepteur minimal en C portable : acquisition, poursuite FLL bit à bit,
   décodage de la navigation, calcul de position. Comparer avec Pocket SDR sur la même capture.
2. **Mesure du temps de calcul** du corrélateur sur la Nucleo (cycles par ms et par satellite).
3. **Câblage DCMI**, configuration des MAX2771 depuis le STM32, capture.
4. **Temps réel sur le STM32** : 1 satellite, puis 8, puis la position.
5. **CH2** : deuxième antenne en L1, ou L5/L2 pour la bi-fréquence.

## Organisation prévue

```
stm32andmax2771/
├── README.md
├── sim/        # étape 1 : conversion des captures + récepteur C portable, testé sur PC
└── firmware/   # étapes 2 à 4 : projet STM32 (DCMI, DMA, CMSIS-DSP)
```

## Références

- T. Takasu, Pocket SDR — https://github.com/tomojitakasu/PocketSDR
- J.-M. Friedt, max2771_fx2lp — https://github.com/jmfriedt/max2771_fx2lp
- B. Ledvina, M. Psiaki, S. Powell, P. Kintner, *Bit-wise parallel algorithms for efficient software
  correlation applied to a GPS software receiver*, IEEE Trans. Wireless Communications, 2004
- STMicroelectronics, RM0410 (manuel de référence STM32F76x/77x), chapitre DCMI
- Analog Devices, datasheet MAX2771
