# Étape 1 — Capture (diapo 3 du cours 5)

**But** : configurer le MAX2771 et enregistrer les échantillons I/Q bruts pour toutes les étapes suivantes.

## Différences avec le prof (et pourquoi)

| | Prof (diapo 3) | Nous |
|---|---|---|
| Conf | `pocket_L1L1_4MHz.conf` (4 MS/s, filtre 2,5 MHz) | `pocket_board_CH2_L1_12MHz.conf` (12 MS/s, filtre 4,2 MHz) |
| Voie | CH1 et CH2 | **CH2 seul** (antenne sur CH2) ; CH1 reste allumé car il fournit l'horloge ADC de CH2 |
| Durée | 300 s (2 × 2,3 Go) | **90 s** (2,16 Go) : 2 trames GPS complètes de 30 s, les éphémérides (sous-trames 1–3) sont dedans |

Notre conf 4,092 MHz marche mal sur cette carte (horloge FX2 hors spécification, spectre inversé :
`experiments/261011_ch1_check`) ; 12 MHz est une division entière du TCXO 24 MHz.

## Commandes (dans l'ordre, depuis la racine du dépôt)

```bash
B=third_party/PocketSDR-master/PocketSDR/bin
CONF=software/configs/pocketsdr/pocket_board_CH2_L1_12MHz.conf   # copie : ./pocket_board_CH2_L1_12MHz.conf

$B/pocket_conf $CONF                 # écrit les registres du MAX2771
$B/pocket_conf | head -5             # vérification (sortie : pocket_conf.log)
$B/pocket_dump -t 90 /dev/null data/cours5/ch2_L1_12MHz_90s.bin   # CH1 jeté, CH2 gardé (pocket_dump.log)

cd projet_m2/05_acquisition_poursuite_pvt/1_capture/codes
octave-cli --eval "fig_spectre"      # figure ../spectre_capture.png
```

## Résultats (2026-10-11, 16:52, antenne L1/L2 dehors sur CH2)

- `pocket_conf | head -5` : `[CH1] F_LO = 1575.420000 MHz, F_ADC = 12.000000 MHz (IQ) … BW_FILT = 4.2 MHz`,
  `[CH2] F_LO = 1575.420000 MHz, F_ADC = 0.000000 MHz (IQ)` : CH2 affiche 0 car il prend l'horloge de CH1
  (même affichage que sur la diapo du prof).
- `pocket_dump` : 90,0 s, 2 157 969 408 octets, **11 988 kS/s** (pas d'échantillon perdu).
- Fichier : `data/cours5/ch2_L1_12MHz_90s.bin` + `.tag` (FMT INT8X2, F_S 12, F_LO 1575.42) — hors Git.
- [Spectre](spectre_capture.png) : bande plate de ~4 MHz centrée sur L1 (filtre 4,2 MHz), **aucune raie
  parasite sur CH2** (CH1 en avait à 1572,0 / 1578,3 / 1578,85 MHz). Le signal GNSS est sous le bruit : il
  n'apparaît pas dans le spectre, seule l'acquisition (étape 2) le révèle.

## Codes utilisés (copiés dans `codes/`)
- `read_gnss.m` : lecture `.bin` + `.tag`, échantillons **I − jQ** (spectre du MAX2771 inversé, comme Pocket SDR).
- `plot_spectrum.m` : DSP (Welch) + spectrogramme.
- `fig_spectre.m` : script de cette étape.
