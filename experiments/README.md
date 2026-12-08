# experiments/

Une campagne de mesure = un dossier `AAMMJJ_description` (même convention que max2771_fx2lp).
Copier `_TEMPLATE/` pour en commencer une nouvelle :

```bash
cp -r experiments/_TEMPLATE experiments/261003_test_L5
```

## Toutes les campagnes

### Carte et matériel
| Dossier | Ce qu'on a trouvé | Ce que ça apporte | Où ça sert |
|---|---|---|---|
| [260617_gnuradio_prn_scan](260617_gnuradio_prn_scan/) | Acquisition bloquée à −5000 Hz de Doppler ; le signe du Doppler était inversé (voir 261011) | Premier outil d'acquisition | Historique |
| [260929_first_fix_pocketsdr](260929_first_fix_pocketsdr/) | 4 GPS + 1 Galileo poursuivis, C/N0 34–41 dB-Hz, première position | La chaîne MAX2771 → FX2LP → Pocket SDR fonctionne | Premier jalon |
| [261003_spectre_canaux](261003_spectre_canaux/) | Partie numérique saine ; avec les registres de démarrage, le filtre de CH1 est centré à 6 MHz et L1 arrive 13 dB trop bas | Règle : toujours passer `-c conf` | Chaque capture, l'appli |
| [261009_tcxo_channel_test](261009_tcxo_channel_test/), [261010_tcxo_test](261010_tcxo_test/) | Avant la modification du TCXO : PLI ≤ 0,55, décrochage en 2–3 s ; après : PLI 0,91–0,95, poursuite stable avec une PLL de 10 Hz | La phase porteuse devient utilisable, donc le RTK | Réglage des PLL |
| [261010_sweep_ch2](261010_sweep_ch2/), [261011_ch1_check](261011_ch1_check/) | CH2 voit la bande L2 de l'antenne (+29 dB) ; L2C et GLONASS G2 reçus ensemble ; spectre du MAX2771 inversé (I − jQ) | CH2 exploitable en L2 ; signe du Doppler corrigé | Confs L1/L2, scripts |
| [261012_L1L2_12MHz](261012_L1L2_12MHz/) | 6 GPS en L1 et en L2CM, retards de code identiques à 0,1 µs ; 60 s sans perte à 12 Méch/s | Double fréquence démontrée, deux fois moins de données | Ionosphère, RTK double fréquence |
| [261015_deux_antennes](261015_deux_antennes/) | Bruit de phase en double différence de 3 mm ; dérive entre les LO de 0,05 cycle en 7 min ; TCXO à −104 ppb | Le matériel mesure bien la phase | Interférométrie, PDOA |
| [261016_diagnostic_complet](261016_diagnostic_complet/) | Raies internes : famille du TCXO (n × 24 MHz) et du quartz du FX2 (+331 ppm) ; PLL fractionnaire sur CH2 : rien reçu | Règle : PLL integer-N dans toutes les confs | Écriture des confs |
| [261016_lab_generateur](261016_lab_generateur/) | Protocole prêt (bruit, raie pure, linéarité, phase CH1/CH2) | — | À faire au labo |
| [261018_sweep_ch2](261018_sweep_ch2/) | Le L5 manque à cause de l'antenne (pas de bande L5), pas de la carte | Pas de défaut de carte à chercher | Choix d'une antenne L1/L2/L5 |
| [261205_banc_interieur](261205_banc_interieur/) | I/Q équilibrés (0,01 dB, −0,5°), bande ±2,2 MHz, 24 Méch/s sans perte ; raies : perte de C/N0 < 0,1 dB | Mesures de référence de la carte | À refaire avant chaque campagne |
| [261208_test_materiel](261208_test_materiel/) | Conf de l'appli bien appliquée (46/46 registres) ; PLL verrouillées sur le TCXO ; plus de coups de LO sur CH1 ; PLL de CH1 verrouillée de 1129 à 1345 et de 1440 à 1680 MHz | État de la carte avec la conf actuelle | En cours (balayage) |

### GNSS et RTK
| Dossier | Ce qu'on a trouvé | Ce que ça apporte | Où ça sert |
|---|---|---|---|
| [261205_dehors](261205_dehors/) | 6 GPS en L1, 3 Galileo en E1B, 6 GPS en L2CM ; RTK temps réel à 8 % de fix, tous faux | Problème localisé | — |
| [261205_rtk_sauts_phase](261205_rtk_sauts_phase/) | Cause des faux fix : coups de phase du LO de CH1 (RDIV 400) et PLL trop large ; PLL 5 Hz + DLL 0,1 : 417 fix sur 417 justes, fix stable à 137 s ; RDIV 20 : plus de coups | **RTK centimétrique validé** | Conf RDIV 20, `pocket_trk_rtk.opt`, moteur RTK de l'appli |

### Iridium, Inmarsat, brouillage, radar
| Dossier | Ce qu'on a trouvé | Ce que ça apporte | Où ça sert |
|---|---|---|---|
| [261205_geoloc_qdg](261205_geoloc_qdg/) | Position par le Doppler Iridium : 0,50 km d'erreur médiane sur 63 min (QDG), 0,45 km (2 étapes) ; en simulation, la QDG tient jusqu'à 15 dB-Hz contre 25 dB-Hz ; boussole par la phase (PDOA) : l'échange des antennes fait tourner l'azimut de 169° (180° attendus) | Position et cap sans GPS | Secours en cas de brouillage, localisation d'émetteur |
| [261206_brouillage_gps](261206_brouillage_gps/) | Brouillage numérique : GPS perdu dès J/N 15 dB ; sur 4 min, TCXO libre 1,1 ppb, discipliné par Iridium 2,0 ppb (calibré par satellite) | Robustesse chiffrée | Iridium ne remplace pas encore le GPS sur une coupure courte |
| [261207_radar_fixe](261207_radar_fixe/) | Aucune cible détectée ; l'« écho » de G28 est son lobe secondaire de code C/A ; la « cible » d'octobre était une fausse alarme | Chaîne de traitement sans faux positifs | Base pour le radar passif |

La réception Inmarsat (porteuse vers 1554,90 MHz, 9 dB au-dessus du bruit, le 07/12) et la réception de la
voix Iridium sont dans l'appli EliseSDR (écrans *Settings* → *Inmarsat* et *Iridium*).

### Ce qui sert le plus
1. **Pour l'appli** : `-c conf` à chaque lancement, PLL integer-N, LO de CH1 en RDIV 20, PLL étroite pour le RTK,
   Galileo E1B (pas E1C) avec les bases Centipede.
2. **Résultats solides** : RTK centimétrique en rejeu (417 fix sur 417), position Iridium à 0,5 km.
3. **Limites** : pas de L5 (antenne), Iridium pas encore utile contre un brouillage court, pas de cible radar.

Les gros fichiers IQ vont dans `data/raw/`, pas ici : le README de l'expérience indique juste leur nom.
