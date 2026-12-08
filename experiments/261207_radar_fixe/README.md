# 261207 — Radar passif GNSS sur une cible fixe

## Question
Les satellites GPS éclairent tout le sol. Un bâtiment fixe renvoie un écho, retardé par rapport au signal
direct. Avec deux voies cohérentes de la carte (même TCXO), peut-on voir cet écho ?

## Principe
- **CH1** : antenne vers le ciel, signal direct (référence).
- **CH2** : antenne vers la cible (surveillance).
- Pour une cible fixe à la distance d et à l'azimut az_t, l'écho d'un satellite (azimut az_s, élévation el)
  arrive avec un trajet supplémentaire

  **dR = d · (1 − cos el · cos(az_s − az_t))**

  et presque sans Doppler par rapport au trajet direct. Chaque satellite prédit donc **sa propre** distance
  d'écho : une vraie cible doit apparaître chez au moins deux satellites, chacun à sa distance prédite.

## Scripts
| Script | Rôle |
|---|---|
| `run.sh DIST AZ [DUREE=90] [REF=ch1\|ch2]` | capture (`radar_L1L1_12MHz.conf`, les deux voies en L1, LO RDIV 20), traitement, carte ; I/Q à la corbeille s'il y a au moins 2 satellites testables |
| `radar_fixe.py` | corrélation C/A par blocs de 1 s, retrait du trajet direct (profil de CH1 et ses dérivées, lobes secondaires compris), score z à la distance prédite pour chaque satellite, verdict |
| `sat_azel.py` | azimut et élévation des satellites à partir des éphémérides diffusées (RTCM 1019 de l'appli → `convbin` → RINEX nav) |
| `carte_radar.py` | carte HTML (fond satellite, ellipses de distance par satellite, clic = distance et azimut). **Fichier local seulement : il contient la position du récepteur.** |
| `synth_radar.py` | capture synthétique avec un écho connu, pour tester la chaîne |

## Résultats (07/12, cible cliquée sur la carte : 886 m, azimut 269°)

Deux captures de 90 s (15 h 35 et 16 h 10 GPST), 12 Méch/s.

| Satellite | Écho prédit | Résultat |
|---|---|---|
| G26, G31 | 362 m, 379 m | dans le lobe du trajet direct : non testables |
| G28 | 548 m | non testable ; une « bosse » à 575 m sur les deux captures |
| G25, G29 | 1543 m, 1191 m | testables par la géométrie, mais **non acquis sur l'antenne de référence** |

**Verdict : aucun satellite testable, aucun écho au-dessus du seuil (z > 5) aux distances prédites.**

- La bosse de G28 à 575 m revenait sur les deux captures malgré une géométrie différente : c'est le
  **lobe secondaire du code C/A de G28 lui-même** (−65/1023 à 2 bribes, soit 586 m), pas une cible.
  `radar_fixe.py` masque maintenant les lobes secondaires de chaque PRN (±2 bribes).
- Une première version extrapolait azimut et élévation depuis les lignes `$SAT` du journal de l'appli : c'était
  faux (élévation de G28 à 67° au lieu de 61,9°). Ils viennent maintenant des éphémérides.
- L'antenne de référence ne voyait pas les satellites de l'est (G25, G29), justement ceux qui auraient pu
  être testés. Le 08/12, on a trouvé que l'antenne 2 était mal orientée.
- La « cible confirmée » d'octobre (`radar_caf.py`) était une fausse alarme : maximum de toute la carte
  comparé à sa médiane, alors que le bruit seul donne déjà environ 12 dB sur environ 60 000 cases.

## Suite
- Refaire la capture avec l'antenne de référence bien orientée vers le ciel.
- Choisir une heure où des satellites passent près de l'azimut de la cible ±90°, avec une élévation
  modérée : les échos tombent alors hors du lobe du trajet direct.
