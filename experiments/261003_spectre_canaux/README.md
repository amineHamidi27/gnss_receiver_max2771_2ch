# 261003 — Vérification du spectre des 2 canaux (firmware FX2LP corrigé)

## Objectif
Vérifier que les deux MAX2771 sortent des échantillons sains après le chargement du firmware
`firmware/fx2lp_max2771` (CH1 = L1 via J1, CH2 = L5 via J4).

## Montage
- Carte : hardware/sdr_board_max2771, firmware chargé en RAM (`cycfx2prog`)
- Antennes : **à préciser** (branchées ? ciel visible ?)
- Analyse : `software/signal_processing/python/check_spectrum.py`

## Commandes
```bash
# 1) registres par défaut du firmware
pocket_dump -t 3 data/raw/261003_ch1.bin data/raw/261003_ch2.bin
# 2) avec la conf de la carte
pocket_dump -t 5 -c software/configs/pocketsdr/pocket_board_L1L5_24MHz.conf \
    data/raw/261003_conf_ch1.bin data/raw/261003_conf_ch2.bin
python3 software/signal_processing/python/check_spectrum.py data/raw/261003_conf_ch1.bin data/raw/261003_conf_ch2.bin
pocket_acq -sig L1CA -prn 1-32 -tint 10 -toff 1 -fmt INT8X2 -f 24 -fi 0 data/raw/261003_conf_ch1.bin
```

## Résultats

| | CH1 (L1, 1575,42 MHz) | CH2 (L5, 1176,45 MHz) |
|---|---|---|
| Débit | 24 MS/s IQ | 24 MS/s IQ |
| Histogramme 2 bits (±1 / ±3) | ~33 % / ~17 % ✅ | ~33 % / ~16 % ✅ |
| Déséquilibre Q/I | −0,16 dB ✅ | +0,17 dB ✅ |
| Corrélation I·Q | −0,004 ✅ | −0,10 ⚠️ |
| Bande passante visible | ±2,5 MHz, +15 dB au-dessus du plancher ✅ | ±8 MHz, seulement +2 à 3 dB ⚠️ |
| Raies parasites | +2,895 MHz (11 dB) | +0,451 MHz (34 dB), ±0,45, −5,55, +6,45 MHz |
| Acquisition GPS L1CA | les 32 PRN à 33 dB-Hz, Doppler aléatoire → **bruit, aucun satellite** | non testée |

![spectre](spectre_ch1_ch2_conf.png)

Avec les registres par défaut du firmware ([spectre_ch1_ch2.png](spectre_ch1_ch2.png)), le filtre de CH1 est un
passe-bande centré à 6 MHz (`FCENX=1`, `FCEN=94`, hérité des défauts de Pocket SDR) alors que le LO est en zero-IF :
L1 tombe ~13 dB sous la bande passante. **Toujours capturer avec `-c pocket_board_L1L5_24MHz.conf`.**

## Conclusion / suite
- Chaîne numérique OK (USB, FIFO, 2 bits, I/Q équilibrés) sur les deux canaux
- CH1 : la chaîne RF amplifie bien (bruit thermique 15 dB au-dessus de la quantification), mais aucun satellite →
  refaire la capture **antenne dehors, ciel dégagé** avant de conclure
- CH2 : gain RF apparent faible + raies fortes autour de +0,45 MHz → vérifier l'antenne sur J4, le bias-T L2/FB2,
  puis comparer avec J4 sans antenne (charge 50 Ω) pour savoir si les raies viennent de l'antenne ou de la carte
- Premier `pocket_dump` après rechargement du firmware : échec `libusb_submit_transfer error -1` + déconnexion,
  le second essai fonctionne — à surveiller

---

## Partie 2 — Antenne L1/L2 branchée sur CH2 (J4)

### Tests réalisés
1. Balayage du LO de CH2 de 1150 à 1620 MHz, gain PGA fixe (AGC coupé), LNA bande basse :
   `python3 software/signal_processing/python/lo_sweep.py --ch 2 --start 1150 --stop 1620 --step 10 --gain 50 --lna 1`
   → [sweep_ch2_antenne_L1L2.png](sweep_ch2_antenne_L1L2.png)
2. Verrouillage PLL de CH2 à chaque fréquence suspecte (`VR_STAT`) : **toujours verrouillé**
3. Capture CH2 en L2 (1227,60 MHz, conf `pocket_board_L1L2_24MHz.conf`) et en L1 via le LNA bande basse
   → [spectre_ch2_L2_L1.png](spectre_ch2_L2_L1.png)
4. Acquisition L1 C/A sur CH2@L1 : meilleur PRN 35 dB-Hz, Doppler aléatoire → bruit
5. Acquisition L2CM sur CH2@L2 : interrompue (trop lente, > 400 s pour 32 PRN)

### Constats
- **L'antenne est L1/L2 mais CH2 était réglé sur L5 (1176,45 MHz)** : bande non couverte par l'antenne.
  Nouvelle conf : `software/configs/pocketsdr/pocket_board_L1L2_24MHz.conf` (CH2 = L2, 1227,60 MHz)
- **Aucune trace de l'antenne dans le balayage** : niveau plat à −8,5 dB sur 1300–1620 MHz, y compris L1,
  et pas de bosse sur L2. Une antenne active (LNA ~25–30 dB) alimentée devrait faire monter le bruit
  de 10 dB ou plus dans ses bandes → antenne non alimentée, câble/connecteur ouvert, ou entrée CH2 coupée
- **Harmoniques du 24 MHz très fortes sur CH2** : pics à 1152, 1176, 1200, 1224, 1248, 1272, 1368, 1488 MHz
  (n × 24 MHz). En L2 : raie à 1224 MHz, **38 dB** au-dessus du plancher, + ses produits de quantification ;
  en L5 : 1176,000 MHz (la raie à 0,45 MHz du LO). Ces raies saturent l'ADC 2 bits / l'AGC et masquent les satellites
- Spectre inversé sur les deux canaux (une raie à f_LO + Δ apparaît à −Δ) : même convention que Pocket SDR
- Après le branchement de l'antenne à chaud, le FX2 ne streamait plus (0 octet) → recharger le firmware.
  **Débrancher l'USB avant de brancher/débrancher une antenne** (bias-T 5 V sur le connecteur)

### Tests suivants (besoin d'une action sur la carte)
1. USB débranché → retirer l'antenne de J4 (ou charge 50 Ω) → rebrancher → refaire le balayage :
   si identique à celui avec antenne, l'antenne n'apporte rien
2. Multimètre : tension DC sur l'âme de J4, antenne débranchée (attendu ≈ 5 V)
3. Antenne dehors, ciel dégagé, conf L1L2, puis acquisition L1 C/A + L2CM
4. Même balayage sur CH1 (J1) avec l'antenne, pour comparer les deux entrées

---

## Partie 3 — CH2 sans antenne + test LNA / mixer

- Balayage sans antenne ([sweep_ch2_sans_antenne.png](sweep_ch2_sans_antenne.png)) **identique à ±0,3 dB** au balayage avec antenne,
  raies n × 24 MHz comprises → les raies viennent de la carte, pas de l'antenne
- Puissance à gain fixe 60 (zone où l'estimateur 2 bits est fiable) :

| CH2, F_LO | LNA actif | LNA coupé | Mixer coupé |
|---|---|---|---|
| 1232,6 MHz | −0,94 dB | −0,90 dB | −8,31 dB |
| 1300 MHz | +0,88 dB | +1,05 dB | −8,34 dB |
| 1420 MHz | −4,29 dB | −4,28 dB | −8,32 dB |
| 1575,42 MHz | −4,74 dB | −4,73 dB | −8,32 dB |

  CH1 à titre de comparaison (1575,42 MHz) : LNA actif → ADC saturé même au gain 30 ; LNA coupé → −8,9 dB.

**Conclusion : le LNA bande basse de CH2 n'apporte rien au mixer.** Le mixer et la suite (filtre, PGA, ADC) fonctionnent.
Schéma et PCB sont cohérents pour ce chemin (DRC KiCad : 0 pad non connecté, aucune erreur sur U2/C20/C3/L3/C4)
→ défaut d'assemblage ou composant : C20 (470 pF, LNAOUT_LO → MIXIN_LO) absent/mal soudé, broches 20/23/26 de U2,
ou LNA de U2 endommagé.

À vérifier à la loupe / au multimètre :
1. C20 présent et soudé des deux côtés ; continuité broche 23 de U2 → pad C20 et pad C20 → broche 26
2. Soudure des broches 20, 22 (VCCRF), 23, 26 de U2 (QFN : vérifier le ménisque, refondre au besoin)
3. Continuité J4 → C3 → L3 → broche 20 ; C4 (1,1 pF) vers la masse
4. Si tout est bon : comparer avec U1 (C5) ; remplacer U2 si le LNA est mort

### Après reprise des soudures (12h30)
Test LNA actif / coupé refait au gain 60 : **inchangé** (−0,91 / +0,76 / −4,35 / −4,77 dB, LNA coupé identique à ±0,2 dB,
mixer coupé −8,3 dB). Le LNA bande basse de CH2 n'atteint toujours pas le mixer.
Prochaine étape : mesures DC sur U2 (broches 20, 22, 23, 26) avec LNA actif puis coupé, continuité de C20.

### 3e reprise
Niveau global plus élevé (gain 60 : +3,2 dB à 1232/1300 MHz au lieu de −0,9/+0,9 ; −2,9 dB à 1420 au lieu de −4,3),
mais **LNA actif = LNA coupé** (±0,1 dB). Quelque chose a changé à l'entrée du mixer, le LNA n'y arrive toujours pas.

### Retest après nouvelle intervention (~13h40), antenne sur J4
- PLL CH2 : **verrouillée partout** à nouveau (RDIV 20, 160, 240 ; 1176 à 1575 MHz)
- LNA (gain 50, L2) : LNA actif −2,31 dB, LNA coupé −1,76 dB, mixer coupé −8,20 dB → **le LNA n'apporte toujours rien**
- Spectre L2 ([spectre_ch2_L2_retest.png](spectre_ch2_L2_retest.png)) : la raie 1224 MHz (n×24 MHz) est revenue (34 dB) ;
  la capture « propre » de 13h26 (261003b) n'est pas reproduite → comportement instable / intermittent sur ce nœud

### Référence LNA sans antenne (CH1, J1 vide) — 14h10
`python3 software/signal_processing/python/lna_test.py --ch 1 --gain 50 --freqs 1575.6 1420.8`
- CH1 : LNA actif −5,02 / −1,94 dB, LNA coupé −8,49 / −8,56 dB → **+3,5 à +6,6 dB** grâce au seul bruit propre du LNA
- CH2 dans les mêmes conditions : **~0 dB** (−3,95 vs −4,25 dB à 1227,6 MHz)
- La saturation de CH1 au gain 30 ce matin venait de ce qui était branché sur J1 à ce moment-là
Script de test complet : `./tools/test_canaux.sh`

---

## Partie 4 — Test Iridium sur CH1 (14h20)
`pocket_dump -t 10 -c software/configs/pocketsdr/pocket_board_IRIDIUM_24MHz.conf ...` puis
`python3 software/signal_processing/python/iridium_detect.py data/raw/261003_iridium_ch1.bin --dur 10`
- CH1 à 1621,25 MHz, PLL verrouillée, filtre passe-bas 16,4 MHz, I/Q équilibrés (+0,04 dB)
- **Aucun burst** — attendu : l'antenne était sur J4 (CH2), J1 vide
- Pente de 15 dB à travers la bande Iridium ([iridium_ch1_psd.png](iridium_ch1_psd.png)) : l'adaptation d'entrée de CH1
  (L1 5,6 nH / C2 1,7 pF) est centrée sur L1, la sensibilité baisse vers 1626 MHz
- `iridium_detect.py` corrigé : traitement par blocs (10 s = 0,8 Go de RAM au lieu de > 14 Go), plancher par case de
  fréquence, correction de l'inversion du spectre (fréquences des bursts n'étaient pas les bonnes)

### Capture Iridium de 30 s faite par l'utilisateur (14h21) vs la mienne (14h14, J1 vide)
[iridium_comparaison.png](iridium_comparaison.png) : DSP **identiques** (écart moyen +0,01 dB, même pente 10,5 dB, même
taux d'échantillons ±3 : 32,96 % vs 33,02 %). 14 « bursts » < 1 ms en 30 s = pics de bruit (même taux que les 3 en 10 s).
→ pendant la capture de 30 s, rien de plus n'arrivait sur J1 que sans antenne : antenne pas sur J1, ou antenne qui
n'apporte rien (non alimentée / câble). Une antenne active alimentée changerait nettement la forme du spectre.

---

## Partie 5 — CH1 avec l'antenne L1/L2 sur J1 (14h40) : premiers satellites
- Test de présence : LNA actif → ADC saturé (96 % de ±3) au gain 50, contre −5 dB J1 vide → **antenne active alimentée et fonctionnelle**
- Capture 10 s conf L1L5 (`data/raw/261003_L1ant_ch1.bin`), I/Q parfaitement équilibrés (0,00 dB, corrélation −0,01)
- Acquisition (`pocket_acq`, plancher ≈ 33 dB-Hz) :

| Système | Signal | Satellites détectés (C/N0 dB-Hz) |
|---|---|---|
| GPS | L1 C/A | **G15 42,5 · G22 39,3 · G05 38,8 · G20 38,4** · G18 37,8 · G30 37,0 |
| Galileo | E1B | **E12 38,6 · E19 38,5 · E28 37,8** |
| BeiDou | B1C | C41 35,6 (faible, à confirmer) |
| QZSS | L1 C/A | aucun (non visible depuis l'Europe) |
| SBAS / EGNOS | L1 | aucun (PRN 120–138) |

C/N0 max 42,5 dB-Hz : antenne probablement à l'intérieur / près d'une fenêtre (dehors : 45–50 dB-Hz attendus).

### Positionnement temps réel (pocket_trk, 150 s, GPS L1CA + Galileo E1B sur CH1)
- 8 satellites poursuivis au moins une fois (G05, G15, G20, G30, E10, E12, E28, E29), mais perdus après 2 à 15 s
  (même à 40 dB-Hz) ; 1 seul message de navigation décodé (E12) → **pas de position**
- Le 29/09, la même carte avait sorti 132 positions avec des C/N0 comparables (35–41 dB-Hz)
- Test hors ligne fichier normal vs spectre ré-inversé (Q → −Q) : le fichier normal tient mieux (G15 8 s vs 3 s)
  → l'inversion du spectre n'est pas en cause, Pocket SDR gère cette convention
- Hypothèse restante : réception intérieure (multitrajets / masquage). Refaire antenne dehors

### GLONASS G1 et BeiDou B1I (confs `pocket_board_G1_24MHz.conf`, `pocket_board_B1I_24MHz.conf`)
- G1 (LO 1602 MHz) : FCN −7 à 37,0 dB-Hz (plancher 33,4) → possible, à confirmer dehors
- B1I (LO 1561,1 MHz, intégration 1 ms à cause du code NH) : plancher ~41,5 dB-Hz, rien au-dessus → non détecté

---

## Partie 6 — Antenne dehors : satellites forts mais pas de position → oscillateur de référence instable

### Poursuite
- pocket_trk 2026-08, dehors : G05 48,9 · G15 47,9 · G24 43 dB-Hz, mais **chaque satellite perdu après 2–3 s**, même à 48 dB-Hz.
  Second champ de `SIGNAL LOST` = PLI ≈ 0 (seuil 0,25) → la PLL porteuse ne se verrouille jamais en phase
- pocket_trk 2025-04 (celui du fix du 29/09, critère C/N0 seul) : 14 satellites suivis sans perte, mais
  `GAL I/NAV FRAME ERROR` ×11, aucune éphéméride → pas de position non plus

### Mesure directe de la phase porteuse (`software/signal_processing/python/phase_check.py`, capture `data/raw/261003_dehors_ch1.bin`)
- G05 : SNR 1 ms = 18 dB, aucun saut de phase, mais la phase dérive de ±1000° sur ~1 s ([phase_G05.png](phase_G05.png))
- **Corrélation des résidus de phase G05/G15 = +1,000, G05/G24 = +0,96** ([phase_3sat.png](phase_3sat.png)) :
  la fluctuation est commune à tous les satellites → elle vient du récepteur
- Écart de fréquence résiduel : **±15 à 20 Hz à L1 en ~1 s** (≈ ±10 ppb sur le TCXO 24 MHz)
- Mode commun retiré : 7,7° rms → les signaux satellites eux-mêmes sont propres
- PLL Pocket SDR : B_PLL = 5 Hz, FLL 2 Hz → incapable de suivre → PLI s'effondre / bits faux

### Câblage TCXO : identique à Pocket SDR (pin1 NC à la masse, pin4 3,3 V, sortie → C8/C12), sauf J2 (SMA sur la sortie)
Pocket SDR utilise un **Epson TG2520SMN 24.0000M-MCGNNM3** (TCXO GNSS). Pistes :
1. Référence du TCXO réellement monté (marquage) : un XO ou un TCXO à compensation numérique produit ce genre de sauts/dérives
2. Choc thermique : carte sortie dehors juste avant la mesure, vent → TCXO en compensation. Refaire après 10 min, carte abritée
3. Alimentation 3,3 V du TCXO partagée avec FX2/MAX2771 (pulling) ; J2 ouvert sur la ligne d'horloge

---

## Partie 7 — Contournement logiciel : PLL 20 Hz → **position obtenue** (13h26)
- Test hors ligne sur `261003_dehors_ch1.bin` (10 s) : B_PLL 5 Hz → 7 pertes, 0 NAV ; 10/15 Hz → 8-10 pertes ;
  **20 Hz → 0 perte, 3 NAV** ; 30 Hz → 0 perte, 1 NAV
- Options sauvées dans `software/configs/pocketsdr/pocket_trk_bw20.opt` (b_pll 20, b_fll_w 20, b_fll_n 10, b_dll 0,5)
- 8 MHz + PLL fractionnaire testé avant : 52 acquisitions / 52 pertes, même fluctuation de phase (483° rms) → ne résout rien
- Session live 6 min, antenne dehors, GPS L1CA + Galileo E1B :
  - satellites tenus 100 à 190 s (E10 191 s, G15 187 s, G23 172 s, E19 164 s, G05 158 s, G24 150 s)
  - 358 pages de navigation (Galileo surtout), 6 erreurs de parité GPS seulement
  - **24 positions** (`trk_bw20_6min.log`, `trk_bw20_6min.nmea`), 4 à 6 satellites
  - moyenne 47,xx9905 N, 5,xx2356 E, 362,8 m ; dispersion 2,8 m rms horizontal, 3,3 m vertical
  - écart avec le fix du 29/09 : 15,7 m horizontal, +20,8 m vertical (géométrie à 4-6 satellites, session courte)
- **Cause racine à corriger côté matériel** : instabilité du TCXO (vérifier la référence montée vs Epson TG2520SMN de Pocket SDR)

---

## Partie 8 — Pourquoi le fix du 29/09 marchait avec la PLL par défaut ?
Le 29/09 : CH1 seul (GPS L1CA/L1C + Galileo E1B/E1C), firmware `my_fw_ch1only.ihx` (compilé le 28/09), le matin (08h10).

Phase résiduelle rms (G15, `phase_check.py`, plus c'est grand plus le TCXO fluctue ; un bon TCXO < 10°) :

| Capture | Conditions | Phase résiduelle |
|---|---|---|
| 261003_L1ant (12h40) | carte et antenne à l'intérieur | 220–250° |
| 261003_dehors (12h59) | carte dehors depuis ~10 min | 480–600° |
| 8 MHz (13h11) | dehors, PLL fractionnaire | 483° |
| A/B (13h35) CH2 éteint (CHIPEN=0) | dehors depuis ~45 min | 2360° |
| A/B (13h35) CH2 allumé | idem | 1909° |

- Éteindre CH2 ne change rien → U2 ne perturbe pas la référence
- La fluctuation existe déjà à l'intérieur et **augmente avec le temps passé dehors** → TCXO sensible à la température
  (vent / soleil sur la carte). Le TCXO est à ~2 cm de la zone retravaillée au fer/air chaud aujourd'hui (U2, C20, R3) :
  un échauffement répété du TCXO est possible
- À tester : carte à l'abri (boîte), 10 min de stabilisation, puis pocket_trk **sans** `-opt` comme le 29/09

### Test carte à l'abri (≈13h50), pocket_trk SANS -opt (PLL 5 Hz), 190 s
- Phase résiduelle (G23) : **269°** — revenue au niveau intérieur (220–250°) contre 1900–2400° carte exposée → sensibilité thermique confirmée
- Mais seulement 4 satellites acquis (G15, G22, G23, E04), 34–40 dB-Hz (contre 8 satellites jusqu'à 48 dB-Hz à 13h00),
  tous perdus (8 FOUND / 8 LOST), 0 NAV, **pas de position** → réception dégradée (antenne déplacée/masquée ?)
  + TCXO encore trop instable pour la PLL 5 Hz

### Retest U2 (16h37) : LNA actif −4,60 dB / coupé −4,62 dB / mixer coupé −8,68 dB (L2, gain 50) → inchangé, raie 1224 MHz 37 dB

---

## Partie 9 — Carte de référence (carte du professeur, max2771_fx2lp + FX2LP AliExpress, firmware complete_fw en RAM) — 16h55
Sans antenne, même conf L1L2 et mêmes scripts :
- CH2 : raie 1224 MHz à **37,7 dB** (moi 37,3 dB) → l'harmonique n×24 MHz vient de la conception Pocket SDR v2.3, pas d'un défaut
- CH1 : LNA actif +2,8 dB à L1, saturé à 1420 MHz → LNA bande haute OK
- **CH2 gain 60 : LNA actif ≈ LNA coupé** (1300 : −1,68/−1,63 ; 1420 : −4,42/−4,36 ; 1575 : −4,97/−4,95 dB),
  exactement comme sur ma carte

**⚠️ CORRECTION : le test LNA actif/coupé ne discrimine pas sur la bande basse (CH2), même sur une carte saine.
Le diagnostic « LNA de U2 hors service » des parties 3 à 5 n'est PAS établi.** Il faut comparer avec de vrais signaux
(même antenne sur la carte de référence et sur la mienne).

### Carte de référence avec antenne sur J1 (≈17h05)
- Acquisition : G23 44,5 dB-Hz, G24 39,6 dB-Hz (2 satellites utilisables seulement)
- Phase résiduelle (`phase_check.py`) : **75–83°** (ma carte : 220–270° à l'intérieur/à l'abri, 480–2400° exposée)
- pocket_trk par défaut (PLL 5 Hz), 190 s : **perd aussi les satellites avec PLI ≈ 0**, mais tient plus longtemps
  (G23 à 45 dB-Hz : 8,5 s ; E04 : 29 s ; ma carte : 2–3 s). 12 NAV, pas de position (trop peu de satellites)
- Selon le README de max2771_fx2lp, cette carte peut être cadencée par le quartz de la carte FX2LP (pas un TCXO) :
  ce n'est donc pas une référence d'horloge parfaite non plus
- Conclusion : les deux cartes ont une fluctuation de phase de la référence, la mienne 3 à 30× plus forte.
  Hypothèse commune à tester : alimentation USB du PC (même portable, même hub) qui module l'oscillateur

---

## Partie 10 — U2 remplacé par un MAX2771 neuf (≈17h40) : **CH2 fonctionne**
- SPI écriture/relecture OK, PLL verrouillée de 1176 à 1575 MHz, I/Q +0,05 dB
- Spectre L2 sans changement de conf ([u2_ancien_vs_neuf.png](u2_ancien_vs_neuf.png)) : bande passante +14 dB (ancien +8 dB),
  raie 1224 MHz 30 dB (ancien 38 dB)
- **Balayage gain fixe 50, antenne L1/L2 sur J4** ([sweep_ch2_u2neuf_antenne.png](sweep_ch2_u2neuf_antenne.png)) :
  ADC saturé partout (50–97 % de ±3, contre 0,7 % avec l'ancien U2), maximum à L2 (1230 MHz : 97 %), second maximum
  à L1 (~80 %), creux entre les deux (1500–1530 MHz) = réponse d'une antenne L1/L2 → **le signal antenne traverse CH2**
- Satellites via CH2 : G10 en L1 C/A 39,7 dB-Hz (DOP −842 Hz) et **G10 en L2C (L2CM) 31,7 dB-Hz, DOP −653 Hz**
  (attendu −842 × 1227,60/1575,42 = −656 Hz → détection confirmée)
- Conclusion : l'ancien U2 était bien défectueux (LNA bande basse). Le bon test était le balayage avec/sans antenne
  (parties 2–3), pas le test LNA actif/coupé, qui ne discrimine pas en bande basse (partie 9)

### CH2 en L2 avec les confs de Tomo (≈18h10), antenne sur J4 seulement
- `pocket_L1L2L5L6_24MHz.conf` sur une carte 2 canaux : CH2 se retrouve à **1278,75 MHz (E6/L6)**, pas en L2
- `pocket_L1E1B1_L2G2_24MHz.conf` (CH2 LO 1238 MHz, filtre 23,4 MHz, L2 à −10,4 MHz du centre) : G10 L2CM non détecté,
  même en intégrant 0,5 s (pic/médiane 2,7 = bruit)
- Même méthode sur la capture de 17h45 (`pocket_board_L1L2_24MHz.conf`, CH2 centré sur 1227,6 MHz, filtre 4,2 MHz) :
  **G10 L2CM pic/médiane = 20** (témoin G07 : 2,6) → L2C bien reçu quand CH2 est centré sur L2

### Une seule antenne, sur J4 : CH2 réglé en L1 via le LNA bande basse (≈18h20)
Conf `software/configs/pocketsdr/pocket_board_CH2_L1_24MHz.conf`, signaux L1CA + E1B sur RF CH 2.
- PLL 10 Hz (défaut interface) : 10 satellites, jusqu'à 46 dB-Hz (G32), mais décrochages (PLI ≈ 0), 45 NAV, pas de position
- **PLL 20 Hz (`pocket_trk_bw20.opt`) : premier fix à 93 s, 95 positions**, 5 à 8 satellites, satellites tenus 120–195 s,
  448 pages de navigation ; moyenne 47,xx9924 N, 5,xx2356 E, 365 m ; dispersion 7,2 m rms (H), 4,8 m (V)
