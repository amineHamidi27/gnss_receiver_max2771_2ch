# Projet M2 — Récepteur GNSS SDR (FX2LP + MAX2771)

Cours de J.-M. Friedt (FEMTO-ST), un dossier par séance. Chaque dossier contient le **PDF** du cours,
un **README** (résumé + travail à faire) et le **code** (MATLAB/Octave ou Python) de traitement du signal.

PDF en ligne : http://jmfriedt.free.fr/projetM1_FX2LP_N.pdf (N = 1, 2, 3, 3b, 4, 4b, 4c, 5, 6)

| Dossier | Cours | Thème | Code |
|---|---|---|---|
| [01_intro_sdr_gnss](01_intro_sdr_gnss/) | 1 | GNSS, SDR, besoin de large bande | théorie |
| [02_usb_fx2lp](02_usb_fx2lp/) | 2 | Communication USB FX2LP (bulk, vendor) | **firmware déjà fait** |
| [03_max2771](03_max2771/) | 3 | Prise en main du MAX2771, PCB | **matériel déjà fait** |
| [03b_config_spectre](03b_config_spectre/) | 3b | Config LO/ADC, lecture du spectre | `lire_spectre.m` / `.py` |
| [04_codeless](04_codeless/) | 4 | Détection sans code (signal au carré) | `codeless_detect.m` |
| [04b_acquisition](04b_acquisition/) | 4b | Acquisition (carte fréquence-code), BOC | `gen_e1_boc.m` + acquisition partagée |
| [04c_lowbit_radar](04c_lowbit_radar/) | 4c | ADC faible résolution, compression d'impulsion | `pulse_compression_snr.m`, `budget_liaison.m` |
| [05_acquisition_poursuite_pvt](05_acquisition_poursuite_pvt/) | 5 | Acquisition → poursuite → position | à faire : `track_l1ca.m` |
| [06_doa_derive_rinex](06_doa_derive_rinex/) | 6 | Angle d'arrivée, dérive TCXO, RINEX, temps | à faire |

## Ce qui est déjà fait
- **Firmware FX2LP** (cours 1–2) : `firmware/fx2lp_max2771/`
- **Matériel / PCB** (cours 3) : `hardware/`
- **Chaîne de traitement maison** : `software/signal_processing/matlab/`
  (`gen_ca_code`, `read_gnss`, `plot_spectrum`, `acquire_l1ca`, `demo_acquisition`)
- **Récepteur C temps réel** (STM32) : `stm32andmax2771/`

## On se concentre sur le traitement du signal
Les cours 3b → 6 sont la chaîne de traitement. Code testé sous Octave (aucune toolbox requise),
compatible MATLAB. Les figures s'affichent sur une machine avec écran ou sous MATLAB.

## Reste à faire (priorité)
1. **Poursuite** `track_l1ca.m` (cours 5) : PLL `atan(Q/I)`, DLL early-late, fit parabolique.
2. **Navigation + PVT** : bits, éphémérides, moindres carrés.
3. **Cours 6** : DoA CH1/CH2, dérive TCXO vs température, RINEX, MDEV.
