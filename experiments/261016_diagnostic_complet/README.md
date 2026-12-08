# Campagne de Mesures et Diagnostic de la Carte MAX2771 — 16 Octobre 2026

## 1. Conditions Expérimentales et Environnement de Mesure

- **Date et heure** : 16 octobre 2026, entre 11h00 et 11h35 UTC (13h00–13h35 heure locale).
- **Lieu** : Besançon, France (mesures réalisées en environnement de laboratoire / extérieur immédiat).
- **Carte SDR** : `sdr_board_max2771` v2 (2× Maxim MAX2771 + Cypress FX2LP CY7C68013A en USB 2.0 High-Speed, oscillateur de référence TCXO 24,000 MHz).
- **Firmware FX2LP** : `firmware/fx2lp_max2771/build/my_fw.ihx` (mode bulk streaming synchrone 2 canaux, F_S = 24 MS/s par voie, format INT8X2).
- **Antennes** : **Deux antennes patch actives distinctes espacées d'environ 6 cm**, chacune avec son LNA intégré alimenté via le bias-T 5 V de la carte :
  - Antenne 1 connectée sur J1 (CH1).
  - Antenne 2 connectée sur J4 (CH2).
- **Alimentation du PC hôte** : PC portable sous Linux, testé dans un premier temps connecté à son **chargeur secteur**, puis dans un second temps sur **batterie seule** (chargeur physiquement débranché).
- **Outils de traitement** : PocketSDR v0.20 (Tomoji Takasu), Python 3.12 (NumPy, SciPy, Matplotlib).

---

## 2. Inventaire des Fichiers et Résultats de Mesure

Les fichiers d'échantillons bruts `.bin` (> 1,2 Go au total) sont ignorés par Git via la règle `*.bin`.

| Réf. | Fichiers bruts / Logs | Configuration PocketSDR | Figure générée | Description physique et analyse |
|:---:|---|---|---|---|
| **01** | `01_L1L2_3s_ch*.bin` | `pocket_board_L1L2_24MHz.conf`<br>(CH1=L1, CH2=L2, BW=4.2 MHz) | [01_spectre_L1L2.png](01_spectre_L1L2.png) | CH1 propre. CH2 présente une raie dominante à **−3,6 MHz** (harmonique $51 \times 24 = 1224\text{ MHz}$, soit $1224 - 1227,6 = -3,6\text{ MHz}$) et son image à +3,6 MHz. D'autres raies plus faibles (−3,2 et −2,75 MHz) ne s'expliquent pas par cette harmonique et restent à identifier. |
| **02** | `02_L1L5_3s_ch*.bin` | `pocket_board_L1L5_24MHz.conf`<br>(CH1=L1, CH2=L5, BW=16.4 MHz) | [02_spectre_L1L5.png](02_spectre_L1L5.png) | CH2 présente une raie parasite dominante à **−0,45 MHz** (harmonique $49 \times 24 = 1176\text{ MHz}$, soit $1176 - 1176,45 = -0,45\text{ MHz}$) et son image à +0,45 MHz. Le filtre large (16,4 MHz) donne un aspect plus plat qu'à 4,2 MHz. |
| **03** | `03_L1L1_3s_ch*.bin` | `pocket_board_L1L1_24MHz.conf`<br>(CH1=L1, CH2=L1, BW=4.2 MHz) | [03_spectre_L1L1.png](03_spectre_L1L1.png) | Les deux voies configurées en L1 (1575,42 MHz). Spectres très propres sur les deux canaux. CH2 avec son entrée LNA bande basse numérise L1 avec un excellent niveau et une bonne symétrie I/Q. |
| **04** | `03_L1L1_3s_ch*.bin` | Traitement `calibrate_phase.py` (réplique commune CH1) | [04_phase_calibration_ch1_ch2.png](04_phase_calibration_ch1_ch2.png) | **Comparaison de phase avec réplique unique (issue de CH1)** : l'artefact de rotation à 3600°/s causé par deux répliques indépendantes a disparu. L'écart-type résiduel est descendu à **6,8°–9,4°** (bruit thermique). Les déphasages moyens différents selon les satellites (−6,5°, −121°, +16°) résultent de la géométrie d'arrivée sur les deux antennes espacées de 6 cm. |
| **05** | `03_L1L1_3s_ch1.bin` | Traitement `phase_check.py` (sur secteur) | [05_tcxo_phase_stability_prn20.png](05_tcxo_phase_stability_prn20.png)<br>[05_tcxo_phase_stability_prn5.png](05_tcxo_phase_stability_prn5.png) | Phase porteuse en boucle ouverte : **6,9° RMS** (PRN 20) et **7,8° RMS** (PRN 05). Ce niveau correspond principalement au plancher de bruit thermique attendu (~5° à 46–50 dB-Hz). Le spectre met en évidence des raies à 50 Hz et harmoniques impaires (150, 250, 350 Hz). |
| **06** | Balayage temporel | `lo_sweep.py` (CH2, LNA=1, GAIN=40) | [06_ch2_lo_sweep.png](06_ch2_lo_sweep.png) | Balayage 1150–1620 MHz : tracé continu de $P(\|x\|=3)$ mesurant la réponse globale de l'antenne et de l'étage RF de CH2. Forte résonance à L2 ($P > 80\%$, saturation de l'ADC 2 bits au gain 40), résonance secondaire à L1 ($P \approx 30\%$) et creux hors-bande entre 1350 et 1530 MHz ($P < 1,5\%$). |
| **07** | `07_E5bL2_3s_ch*.bin` | `pocket_board_E5bL2_24MHz.conf`<br>(CH2 LO=1218 MHz, BW=36 MHz) | [07_spectre_E5bL2.png](07_spectre_E5bL2.png) | Raie dominante à **+6,0 MHz** ($51 \times 24 = 1224\text{ MHz}$, soit $1224 - 1218 = +6\text{ MHz}$). Raies secondaires à +6,4 et +6,9 MHz à investiguer. |
| **08** | `08_trk_live.log`<br>`08_trk_live.nmea` | `pocket_board_L1L2_24MHz.conf`<br>`pocket_trk_bw20.opt` | [08_tracking_cn0.png](08_tracking_cn0.png) | Poursuite temps réel (25 s) : 7 satellites verrouillés en continu sans décrochage (G20 à 49,9 dB-Hz, G05 à 46 dB-Hz, E04 à 44 dB-Hz). |
| **10** | `10_batterie_4s_ch*.bin` | `pocket_board_L1L2_24MHz.conf`<br>(Laptop sur **batterie seule**) | [10_tcxo_batterie_prn20.png](10_tcxo_batterie_prn20.png)<br>[10_tcxo_batterie_prn5.png](10_tcxo_batterie_prn5.png) | Phase porteuse sur batterie seule : RMS = **7,1°** (PRN 20) et **8,5°** (PRN 05), niveau identique au test sur secteur (bruit thermique). |
| **12** | Capture 3 s (effacée) | `pocket_board_L1_E5b_24MHz.conf`<br>(CH1=L1, CH2=E5b 1207,14 MHz, BW=16,4 MHz) | [12_spectre_E5b_centre.png](12_spectre_E5b_centre.png) | **CH2 centré sur Galileo E5b (1207,14 MHz)** : La raie parasite à +6,0 MHz du mode E5bL2 a disparu (repoussée à +16,86 MHz et éliminée par le filtre IF analogique à 16,4 MHz). L'harmonique 50 (1200 MHz) à −7,14 MHz est quasi indétectable (< 2 dB). Le spectre montre la pente d'entrée de bande de l'antenne active (qui résonne vers 1210–1255 MHz). |
| **13** | Capture 3 s (effacée) | `pocket_G1G3_24MHz.conf`<br>`pocket_board_L1_G3_24MHz.conf`<br>(CH2=GLONASS G3 1202,025 MHz, BW=16,4 MHz) | [13_spectre_G1G3.png](13_spectre_G1G3.png)<br>[13_spectre_L1G3.png](13_spectre_L1G3.png) | **CH2 calé sur GLONASS G3 (1202,025 MHz)** : Une raie parasite très intense (**+16,2 dB** au-dessus du plancher) apparaît **exactement à −2,025 MHz** ($50 \times 24 = 1200,000\text{ MHz}$, soit $1200 - 1202,025 = -2,025\text{ MHz}$). Preuve absolue et systématique du rayonnement des harmoniques du TCXO 24 MHz. |

---

## 3. Synthèse des Diagnostics Matériels et Pistes de Validation

1. **Parasites $n \times 24\text{ MHz}$ sur CH2 (Tableau Complet de Démonstration)** :
   Toutes les raies dominantes observées sur la voie 2 en bande basse tombent rigoureusement sur les harmoniques entières de l'horloge TCXO à 24,000 MHz rayonnées vers l'étage RF :

   | Signal / Test | Fréquence LO ($F_{\text{LO}}$) | Harmonique TCXO $n \times 24\text{ MHz}$ | Écart théorique ($F_{\text{harm}} - F_{\text{LO}}$) | Fréquence mesurée | Puissance mesurée |
   |:---|:---:|:---:|:---:|:---:|:---:|
   | **L5 / E5a (02)** | 1176,450 MHz | $49 \times 24 = 1176,000\text{ MHz}$ | **−0,450 MHz** | **−0,450 MHz** | +17 dB |
   | **GLONASS G3 (13)** | 1202,025 MHz | $50 \times 24 = 1200,000\text{ MHz}$ | **−2,025 MHz** | **−2,027 MHz** | **+16,2 dB** |
   | **E5b centré (12)** | 1207,140 MHz | $50 \times 24 = 1200\text{ MHz}$ / $51 \times 24 = 1224\text{ MHz}$ | −7,14 MHz / +16,86 MHz | Atténuée / Hors-bande | **Aucune raie > 6 dB** |
   | **E5b/L2 combiné (07)** | 1218,000 MHz | $51 \times 24 = 1224,000\text{ MHz}$ | **+6,000 MHz** | **+6,000 MHz** | +12 dB |
   | **GPS L2 (01)** | 1227,600 MHz | $51 \times 24 = 1224,000\text{ MHz}$ | **−3,600 MHz** | **−3,600 MHz** | +15 dB |
   | **GLONASS G1 (13 CH1)** | 1602,000 MHz | $67 \times 24 = 1608,000\text{ MHz}$ | **+6,000 MHz** | **+6,000 MHz** | +6 dB |

   L'origine matérielle est un couplage de piste ou de boîtier sur le PCB entre l'horloge TCXO/USB et l'entrée bande basse de U2. Le centrage propre sur E5b (1207,14 MHz) permet d'évacuer naturellement la raie parasite en dehors du filtre analogique.

2. **Origine des raies à 50 Hz et harmoniques (150, 250, 350 Hz)** :
   Le test comparatif direct secteur/batterie démontre que le chargeur du PC n'est pas la source de ces raies. L'hypothèse la plus probable est l'effet des transitions périodiques des bits de navigation LNAV (50 bits/s, soit une période de 20 ms). Toutefois, l'influence possible d'un champ magnétique ambiant à 50 Hz dans le laboratoire agissant directement sur le TCXO ou la carte ne peut être totalement exclue. Le test définitif consistera à effectuer l'analyse spectrale sur la voie pilote Galileo E1C (dépourvue de données) ou E1B (symboles à 250 Hz).

3. **Réponse combinée antenne et étage RF CH2** :
   Le balayage en fréquence montre une forte réponse à L2 (1210–1250 MHz) et L1 (1555–1600 MHz) avec un niveau atténué à L5 (1176 MHz). Cette mesure caractérise la chaîne globale (antenne active + adaptation d'entrée de CH2). Seul le test au générateur RF (protocole lab test 4) permettra d'isoler la réponse intrinsèque du récepteur de celle de l'antenne.

4. **Mesure de phase inter-voies (04)** :
   Le test avec réplique unique élimine l'artefact de battement numérique. Les déphasages moyens mesurés (−6,5°, −121°, +16°) reflètent la projection géométrique de la ligne de visée de chaque satellite sur la ligne de base reliant les deux antennes (espacées d'environ 6 cm), superposée au déphasage instrumental propre à la carte.
