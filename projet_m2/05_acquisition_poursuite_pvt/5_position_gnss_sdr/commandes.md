# Étape 5 — Position avec gnss-sdr (cours 5)

**But** : calculer une position avec gnss-sdr (v0.0.19, comme le prof), la comparer à notre chaîne, et
produire du RINEX pour RTKLIB.

## Configuration : celle du prof, adaptée à notre capture

Base : `third_party/max2771_fx2lp/gnss-sdr/File_GPS_L1_char.conf` (prof : échantillons **réels**,
8 MS/s, FI 2 MHz). Notre version : [`codes/File_GPS_L1_ibyte_12MHz.conf`](codes/File_GPS_L1_ibyte_12MHz.conf).

| Paramètre | Prof | Nous | Pourquoi |
|---|---|---|---|
| Format | `byte` réel, FI 2 MHz, filtre de translation | `ibyte` I/Q, zero-IF, `Ibyte_To_Complex` | notre capture est complexe (INT8X2) |
| Fréquence | 8 MS/s | 12 MS/s | notre conf `pocket_board_L1L2_12MHz.conf` |
| Spectre | — | Q changé de signe avant (`codes/conj_iq.py`) | MAX2771 inversé : Pocket SDR et nos codes lisent I − jQ, gnss-sdr lit I + jQ |
| Acquisition | `threshold=0.01`, Doppler ±35 kHz | `pfa=0.0001`, ±6 kHz, 12 voies | avec 0,01 : 7 faux satellites (PRN 1, 9, 11, 14–17) occupaient les 8 voies et les vrais G23, G25, G32 n'étaient jamais cherchés ; avec `pfa` : exactement les 6 vrais |
| Boucles | PLL 25 Hz, DLL 3 Hz, E/L 0,5 chip | identiques | — |
| PVT | `PPP_Static` | `Single` | PPP : il faut des heures et des corrections précises |

## Commandes

```bash
cd projet_m2/05_acquisition_poursuite_pvt/5_position_gnss_sdr
python3 codes/conj_iq.py ../../../data/acq_261012/ch1_L1_12MHz_60s.bin \
                         ../../../data/acq_261012/ch1_L1_12MHz_60s_conj.bin      # I, -Q
mkdir -p run && cd run && gnss-sdr -c ../codes/File_GPS_L1_ibyte_12MHz.conf > ../gnss_sdr_console.log 2>&1
```

## Résultat sur la capture de 60 s : pas de position, éphémérides incomplètes

gnss-sdr poursuit bien les 6 satellites (G10, G12, G13, G23, G25, G32, les mêmes que Pocket SDR et
notre code), mais il acquiert un satellite à la fois : G23, G25, G32 démarrent après le passage des
sous-trames 1–3 (éphémérides), émises entre ~13 et ~31 s dans cette capture.

| Satellite | Sous-trames décodées par gnss-sdr | Éphémérides (SF 1+2+3) |
|---|---|---|
| G10, G13 | 1 2 3 4 5 1 2 | oui |
| G12 | 2 3 4 5 1 2 | oui (fin de capture) |
| G23, G25 | 4 5 1 2 | non |
| G32 | 2 | non |

3 satellites avec éphémérides < 4 nécessaires : **pas de position**. C'est la raison de la consigne du
cours (« ≥ 5 min pour recevoir les éphémérides »). Notre `nav_l1ca.m`, qui démarre les 6 satellites au
début, a décodé les sous-trames 1–3 des 6 (étape 3b).

**À refaire** avec une capture de 3 à 5 min (L1 seul sur CH1, 12 MHz : 3 min = 4,3 Go).
