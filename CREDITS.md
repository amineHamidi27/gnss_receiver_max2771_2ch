# Crédits et licences

Ce projet est mon travail (Mohamed Amine Hamidi Touati). Il s'appuie sur des travaux open source
dont les auteurs sont remerciés ici.

## Travaux sur lesquels ce projet est basé

| Projet | Auteur | Licence | Ce que j'en utilise |
|---|---|---|---|
| [Pocket SDR](https://github.com/tomojitakasu/PocketSDR) | **Tomoji Takasu** | BSD-2-Clause | Récepteur GNSS logiciel (acquisition, poursuite, PVT) : cœur C de l'application Android, `pocket_dump` / `pocket_trk`, protocole USB du front-end, conception de référence FE 2CH v2.3 (brochage FX2LP ↔ MAX2771, bibliothèque de symboles et d'empreintes KiCad) |
| [max2771_fx2lp](https://github.com/jmfriedt/max2771_fx2lp) | **Jean-Michel Friedt**, mon professeur et encadrant (FEMTO-ST, Besançon) | GPL-3.0 | Firmware FX2LP sous SDCC (base de mon firmware), carte fille MAX2771 + FX2LP, scripts de vérification, commande AD9851 |

## Bibliothèques incluses

| Bibliothèque | Licence | Utilisée dans |
|---|---|---|
| [fx2lib](https://github.com/djmuhlestein/fx2lib) | LGPL-2.1 | firmware FX2LP |
| [libusb](https://libusb.info) | LGPL-2.1 | application Android |
| [RTKLIB](https://github.com/tomojitakasu/RTKLIB) (T. Takasu) | BSD-2-Clause | application Android (PVT, RTCM, NMEA) |
| [PocketFFT](https://gitlab.mpcdf.mpg.de/mtr/pocketfft) | BSD-3-Clause | application Android |
| [osmdroid](https://github.com/osmdroid/osmdroid) | Apache-2.0 | application Android (onglet Map) |
| Fonds de carte [OpenStreetMap](https://www.openstreetmap.org/copyright) | ODbL, © contributeurs OpenStreetMap | application Android (onglet Map) |

Le détail des composants de l'application Android est dans
[android_app/pocketsdr-android/THIRD_PARTY.md](android_app/pocketsdr-android/THIRD_PARTY.md).

## Licence de ce dépôt

| Partie | Licence |
|---|---|
| `firmware/`, `tools/fx2_i2c_test_fw/` | **GPL-3.0-or-later** (dérivés de max2771_fx2lp, GPL-3.0) |
| tout le reste de mon code (application Android, Python, MATLAB, scripts, conception matérielle) | **BSD-2-Clause** |
| `third_party/`, `android_app/.../cpp/third_party/` | licences de leurs auteurs, inchangées |

Chaque fichier source porte un en-tête `SPDX-License-Identifier` (ajouté par `tools/add_license_headers.py`).
