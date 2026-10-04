# Récepteur GNSS basé sur le MAX2771

Récepteur GNSS logiciel (SDR) construit autour du front-end RF **Maxim MAX2771**,
de l'acquisition des échantillons IQ jusqu'au calcul de position, avec en parallèle
la conception d'un front-end GNSS intégré en technologie SkyWater 130 nm (chip **TO2725**).

Auteur : Mohamed Amine Hamidi Touati — Besançon

## Résultats

| Date | Jalon |
|------|-------|
| 2026-09-29 | Premier fix de position GPS + Galileo (PocketSDR, 5 satellites, Besançon) — voir [experiments/260929_first_fix_pocketsdr](experiments/260929_first_fix_pocketsdr/) |
| 2026-10-03 | Firmware FX2LP corrigé ; fix GPS + Galileo avec PLL 20 Hz (TCXO instable), 2,8 m rms ; U2 (CH2) défectueux remplacé → GPS L2C reçu — voir [experiments/261003_spectre_canaux](experiments/261003_spectre_canaux/) |

## Architecture

```
 Antenne ──► MAX2771 ──► FX2LP (USB) ──► PC
  (L1/E1,      (LNA, mixer,   (firmware     ├─ acquisition (GNU Radio, Python)
   L5/E5)       filtre, ADC)   bulk USB)     ├─ traitement (acquisition, tracking — MATLAB/Python)
                                             └─ PVT (PocketSDR, GNSS-SDR)
```

## Organisation du dépôt

| Dossier | Contenu |
|---------|---------|
| [docs/](docs/) | Rapports, notes, images, liste des références (les PDF ne sont pas versionnés) |
| [hardware/](hardware/) | Ma carte SDR 2×MAX2771 (KiCad), front-end d'évaluation, antenne patch / réseau d'antennes |
| [firmware/](firmware/) | Firmware FX2LP de la carte SDR (C / SDCC, compatible Pocket SDR) |
| [asic_to2725/](asic_to2725/) | Conception du chip TO2725 (sky130) : MATLAB, SPICE, xschem, magic, RTL |
| [software/](software/) | Acquisition, traitement du signal GNSS, fichiers de configuration |
| [experiments/](experiments/) | Une campagne de mesure = un dossier daté `AAMMJJ_nom` |
| [data/](data/) | Enregistrements IQ bruts (non versionnés, trop volumineux) |
| [third_party/](third_party/) | Projets externes utilisés (PocketSDR, max2771_fx2lp) en sous-modules Git |
| [tools/](tools/) | Scripts utilitaires (import des anciens dossiers, etc.) |

## Démarrage rapide

```bash
git clone --recursive https://github.com/amineHamidi27/gnss_receiver_max2771.git
cd gnss_receiver_max2771
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Outils utilisés

MATLAB, Python (NumPy, SigMF), GNU Radio, PocketSDR, GNSS-SDR, ngspice, xschem, magic, KiCad.

## Crédits et licence

Projet basé sur [Pocket SDR](https://github.com/tomojitakasu/PocketSDR) de **Tomoji Takasu** et sur
[max2771_fx2lp](https://github.com/jmfriedt/max2771_fx2lp) de **Jean-Michel Friedt**, mon professeur et encadrant.
Détail des travaux utilisés et de leurs licences : [CREDITS.md](CREDITS.md).

Code : BSD-2-Clause ([LICENSE](LICENSE)), sauf `firmware/` en GPL-3.0-or-later (dérivé de max2771_fx2lp).
