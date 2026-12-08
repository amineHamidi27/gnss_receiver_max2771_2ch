# 261208 — Test du matériel avec la conf de l'appli

**État : en cours.** Les parties 1 à 3 sont faites. Le balayage en fréquence n'est fait que pour CH1 avec antenne
(gains 15 et 25) ; il reste CH1 aux gains 35 et 45, CH2, et toute la série sans antenne.

## Objectif
Vérifier la carte avec la conf utilisée par l'appli,
[`elise_L1E1B1_L2E5b_RDIV20_24MHz.conf`](../../software/configs/pocketsdr/elise_L1E1B1_L2E5b_RDIV20_24MHz.conf)
(CH1 : LO 1568,400 MHz, filtre 16,4 MHz ; CH2 : LO 1218,000 MHz, filtre 23,4 MHz ; PLL integer-N, RDIV 20) :
1. la conf est-elle bien appliquée ?
2. les deux voies sont-elles saines (niveaux, I/Q, filtre, raies, USB) ?
3. le TCXO et les PLL de LO : verrouillage, coups de phase ;
4. la plage de fréquence de chaque voie, au-delà de la fiche technique.

## Montage
- Carte `sdr_board_max2771`, USB 2.0 High-Speed, appli fermée.
- Antennes **à l'intérieur** : antenne L1 sur CH1 (J1), antenne L1/L2 sur CH2 (J4). Pas de satellite attendu.
- Début : 2026-12-08 07:49 UTC.

## Commandes (depuis la racine du dépôt)
```bash
B=third_party/PocketSDR-master/PocketSDR/bin
C=software/configs/pocketsdr/elise_L1E1B1_L2E5b_RDIV20_24MHz.conf
E=experiments/261208_test_materiel; D=data/exp_261208_materiel
$B/pocket_conf > $E/regs_au_branchement.txt              # relecture seule (l'EEPROM n'est écrite qu'avec -s)
$B/pocket_dump -t 20 -c $C $D/ch1.bin $D/ch2.bin > $E/pocket_dump.log
$B/pocket_conf > $E/regs_apres_conf.txt
cd $E
python3 verif_regs.py ../../$C regs_apres_conf.txt
python3 sante.py ../../$C ../../$D/ch1.bin ../../$D/ch2.bin 20
python3 tcxo_raies.py ../../$C ../../$D/ch1.bin ../../$D/ch2.bin
python3 balayage.py avec 15,25,35,45 1 2                  # antennes branchées
python3 balayage.py sans 45,60 1 2                        # antennes débranchées
python3 trace_balayage.py 45
```

| Script | Rôle |
|---|---|
| `commun.py` | lecture des confs, captures, puissance par les échantillons 2 bits |
| `verif_regs.py` | compare les registres relus à la conf, registre par registre |
| `sante.py` | niveaux, DC, I/Q, forme du filtre, raies identifiées (TCXO ou quartz du FX2), débit USB |
| `tcxo_raies.py` | suit en phase les raies internes : TCXO / PLL (fréquence exacte attendue) et quartz du FX2 |
| `balayage.py` | LO balayé de 1100 à 1700 MHz, gain fixe : puissance et verrouillage de la PLL à chaque point |
| `trace_balayage.py` | raccord des gains, courbes avec et sans antenne, apport de l'antenne, plage de verrouillage |

## Résultats

### 1. Conf appliquée
- Au branchement, la carte a ses réglages de démarrage (EEPROM) : CH1 avec un filtre passe-bande centré à
  6 MHz, CH2 en L5 (1176,45 MHz) (`regs_au_branchement.txt`). Il faut donc toujours passer `-c conf`.
- Après `-c` : **46 registres relus identiques à la conf, 0 différent** (`regs_apres_conf.txt`).

### 2. Santé des voies (`resultats_sante.txt`, `sante_dsp_niveaux.png`)
| | CH1 | CH2 |
|---|---|---|
| Débit USB | 23,96 Méch/s (958 Mo en 20 s) | idem |
| Niveaux ±3 (I / Q) | 17,0 % + 17,4 % / 16,9 % + 17,3 % | 16,4 % + 16,8 % / 16,5 % + 16,9 % |
| DC | I −0,039, Q +0,048 LSB | I +0,039, Q −0,010 LSB |
| Déséquilibre I/Q | +0,02 dB, −0,83° | −0,02 dB, +0,78° |
| Réjection d'image | 43 dB | 43 dB |

- Les niveaux suivent la cible de l'AGC (environ 17 % à ±3) ; I/Q bien en dessous de 0,5 dB et 3°.
- **CH1 : peigne de raies entre 1556 et 1563 MHz** (espacement d'environ 265 kHz, jusqu'à 13 dB au-dessus du
  bruit), qui n'est ni de la famille du TCXO ni de celle du FX2. Il n'était pas visible le 261205 (filtre de
  4,2 MHz, LO à 1575,42 MHz). Origine (carte ou source extérieure) à trancher par la capture sans antenne.
- CH2 : raie TCXO 51 × 24 = 1224,000 MHz (+13,8 dB), raie du FX2 à 1224,407 MHz, fuite du LO à 1218,000 MHz.
- Limite : avec des filtres de 16,4 et 23,4 MHz, la bande « hors filtre » utilisée comme plancher est encore
  dans la bande ; la forme du filtre se lit mieux sur le balayage à 4,2 MHz.

### 3. TCXO et PLL de LO, sans satellite (`resultats_tcxo.txt`, `tcxo_raies.png`, `tcxo_adev.png`)
| Raie | Écart à la fréquence exacte | Phase résiduelle | Blocs de 10 ms sous 50 % d'amplitude |
|---|---|---|---|
| CH1 TCXO 65 × 24 = 1560 MHz (SNR 36,7 dB) | **+0,003 Hz** | 6,1° rms | **0 / 1800** |
| CH2 TCXO 51 × 24 = 1224 MHz (SNR 48,1 dB) | **+0,005 Hz** | 2,2° rms | 2 / 1800 |

- **Les deux PLL de LO sont verrouillées sur le TCXO.** L'écart-type d'Allan de la raie par rapport au LO vaut
  1 à 2 × 10⁻¹¹ à 1 s : la PLL n'ajoute presque pas de bruit de fréquence.
- **Plus aucun coup de LO sur CH1** avec RDIV 20. En RDIV 400, ces coups causaient les sauts de phase et les faux
  fix RTK du 261205.
- Quartz du FX2 : les deux raies de CH2 (50,5× et 51×) donnent y = f_FX2/f_TCXO − 1 ≈ +331,85 ppm au départ
  (+330,6 ppm le 261205), avec une dérive de −25,7 ppb/s (le quartz chauffe après le branchement). La raie
  « 65× » de CH1 varie à l'opposé (corrélation −0,998) : ce n'est pas une harmonique directe du FX2. Résultat
  non conclusif pour CH1. Le FX2 n'horloge pas l'échantillonnage, donc ce n'est pas bloquant.
- Le bruit propre du TCXO et sa justesse absolue ne se voient pas ici : il faut une référence (GNSS dehors,
  ou 10 MHz du labo).

### 4. Plage de fréquence (partiel : CH1 avec antenne, gains 15 et 25, `balayage_avec.csv`)
**Verrouillage de la PLL de CH1** : la raie du TCXO tombe à sa fréquence exacte (0 Hz à 5 Hz près,
SNR 27 à 56 dB) sur des plages plus larges que celles de la fiche technique (MAX2771.pdf, « LO Frequency Range ») :

| Bande du LO | Fiche technique | Verrouillage mesuré (CH1) |
|---|---|---|
| LOBAND 1 | 1160–1290 MHz | **1129 à 1345 MHz** |
| LOBAND 0 | 1525–1610 MHz | **1440 à 1680 MHz** |

À 1105, 1369–1393, 1417, 1441 et 1681 MHz, la raie est trop faible (SNR < 15 dB) : on ne peut pas conclure,
ce qui ne veut pas dire que la PLL décroche. La fiche technique garantit sa plage sur toute la gamme de
température, alors que la mesure est faite à température ambiante.

**Réponse de CH1 (LNA haute bande)** : il voit les deux bandes de l'antenne, L2 (1225–1250 MHz, +1,0 dB au
gain 25) et L1 (1560–1620 MHz, +3,3 dB), soit L2 seulement environ 2 dB sous L1. Hors des bandes de
l'antenne, le bruit est sous le seuil de l'ADC aux gains 15 et 25 : les gains 35 et 45 restent à mesurer.

## Reste à faire
1. Finir le balayage avec antenne (CH1 aux gains 35 et 45, puis CH2), en accélérant le contrôle de la PLL
   (2,9 s par point au lieu de 0,7 s).
2. Antennes débranchées : capture de 5 s avec la conf (origine du peigne de CH1), puis balayage sans antenne.
3. `trace_balayage.py` : courbes et apport de l'antenne, puis compléter ce README.
4. Mettre la capture brute (`data/exp_261208_materiel/`, 1,9 Go) à la corbeille.
