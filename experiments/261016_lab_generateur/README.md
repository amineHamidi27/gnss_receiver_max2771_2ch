# Lab : caractérisation de la carte MAX2771 au générateur RF

Protocole à suivre au lab, dans l'ordre. Les tests reprennent ceux du dépôt de J.-M. Friedt
(`third_party/max2771_fx2lp/verification`, `250610_power`, `250610_calibrate_phase`), adaptés à notre carte
`sdr_board_max2771` et à Pocket SDR.

| Test | Question | Durée |
|---|---|---|
| 0. Bruit | La carte marche-t-elle, quel est le plancher sans signal ? | 5 min |
| 1. Raie | Les deux voies reçoivent-elles une raie pure à la bonne fréquence ? De combien le TCXO est-il décalé ? | 10 min |
| 2. Puissance | La chaîne est-elle linéaire ? À quel niveau sature-t-elle ? Quel bruit propre ? | 20 min |
| 3. Phase | La phase entre CH1 et CH2 est-elle stable ? Reste-t-elle la même après un redémarrage ? | 20 min |
| 4. Bonus L2 / L5 | La voie CH2 reçoit-elle bien L2 et L5 ? (le L5 trop faible du 12/10 vient-il de l'antenne ou de la carte ?) | 15 min |

---

## ⚠️ Sécurité : à lire avant de brancher quoi que ce soit

1. **La carte envoie 5 V sur les deux entrées SMA (J1 et J4)** : bias-T pour les antennes actives, **sans fusible**
   (`hardware/sdr_board_max2771/README.md`). Brancher un générateur ou un séparateur sans précaution envoie ce 5 V
   dans le générateur, ou court-circuite le 5 V de l'USB.
   **→ un DC block sur CHAQUE entrée de la carte utilisée, collé au connecteur de la carte. Toujours.**
2. **Le LNA du MAX2771 sature vers −85 dBm.** Un générateur sort facilement 0 dBm.
   **→ au moins 30 dB d'atténuateur fixe en sortie du générateur**, et ne jamais dépasser **−60 dBm à l'entrée de la
   carte**. Toujours commencer bas (−120 dBm) et monter.
3. **Générateur en RF OFF** pendant qu'on branche ou débranche. On active RF ON seulement une fois tout serré.
4. Pas d'antenne branchée pendant les tests au générateur (sinon les satellites et le générateur se mélangent).

## Matériel à emporter / à demander au lab

- [ ] la carte, son câble **USB court**, le PC chargé, **au moins 10 Go libres** (24 Mo/s par voie à 12 MHz,
      environ 6 Go pour toute la séance)
- [ ] **générateur RF** couvrant 1,1 à 1,6 GHz, réglable jusqu'à −100 dBm au moins (demander au lab)
- [ ] si possible : **référence 10 MHz du lab** (ou générateur avec OCXO) pour le test 1, sinon la mesure du TCXO est
      limitée par la précision du générateur (souvent ±1 ppm = ±1,5 kHz à L1, pire que notre TCXO)
- [ ] **2 DC blocks** SMA (ex. Mini-Circuits BLK-89-S+)
- [ ] **atténuateurs fixes** : 30 dB au total (ex. 10 + 20 dB), SMA
- [ ] **séparateur 2 voies** 1,1–1,6 GHz (ex. Mini-Circuits ZAPD-2-21-3W-S+ ; un modèle « DC pass » impose les DC blocks
      sur les deux sorties, ce qu'on fait de toute façon)
- [ ] **2 câbles SMA de même longueur** (pour le test 3) + 1 câble générateur → atténuateur
- [ ] adaptateurs N → SMA (la plupart des générateurs sont en N)
- [ ] ce dépôt à jour sur le PC (les scripts sont dans `experiments/261016_lab_generateur/`)

## Avant de partir (à la maison, 5 min)

```bash
cd ~/Desktop/gnss_receiver_max2771
lsusb | grep 04b4                       # doit afficher 04b4:1004 (firmware chargé)
df -h .                                 # au moins 10 Go libres
experiments/261016_lab_generateur/enreg.sh essai 2
#   répondre : bruit / (vide) / (vide) / essai maison
python3 experiments/261016_lab_generateur/analyse.py raie essai
```
Si `pocket_dump` dit qu'il ne trouve pas la carte : **fermer l'appli EliseSDR** (une seule appli à la fois sur l'USB).
Supprimer ensuite l'essai : `rm -r data/lab_*` (les vrais fichiers seront créés au lab).

---

## Bilan de niveaux : que régler sur le générateur ?

**Niveau générateur = niveau voulu à la carte + atténuateurs + pertes.**
Pertes : séparateur ≈ 3,5 dB, câbles et DC blocks ≈ 1 dB (à 1,5 GHz).

| Montage | Pertes totales avec 30 dB d'atténuateur | Pour avoir −100 dBm à la carte, régler |
|---|---|---|
| A : une voie (sans séparateur) | 30 + 1 = **31 dB** | **−69 dBm** |
| B : deux voies (avec séparateur) | 30 + 3,5 + 1 = **34,5 dB** | **−65,5 dBm** |

Dans `enreg.sh`, **toujours donner le niveau à l'entrée de la carte** (après pertes), pas celui affiché sur le générateur.
Si le lab a un analyseur de spectre ou un wattmètre, mesurer une fois les pertes réelles à 1575 MHz et corriger.

## Réglage du générateur HP 8648C

(9 kHz – 3,2 GHz, sortie N « RF OUTPUT » en face avant. Les noms des touches peuvent légèrement varier.)

1. Allumer **20 à 30 min avant** (stabilisation en fréquence).
2. **RF ON/OFF** → sortie coupée pendant le branchement.
3. **FREQUENCY** → `1575.92` → **MHz**.
4. **AMPLITUDE** → `65.5` → **+/−** → touche **MHz / dB(m)** (c'est elle qui donne les dBm ; l'écran doit afficher
   −65.5 dBm, pas des mV ni des dBµV).
   ⚠️ Les touches **REF SET / REF ON/OFF** de la face avant sont le **mode relatif** (affichage en Δ), **pas** la référence
   10 MHz : les laisser sur OFF. Affichage « SEQ 5 REG -- » = mémoires du générateur, sans effet.
5. **MOD ON/OFF** → modulation **OFF** (aucun voyant AM / FM / ΦM allumé) : porteuse pure.
6. Vérifier DC blocks + atténuateur + câbles serrés, puis **RF ON/OFF** → sortie active.
7. Changer de niveau : **AMPLITUDE** → valeur → **dBm** (ou molette avec un pas réglé par **INCR SET**).

Niveau affiché = niveau voulu à la carte + 34,5 dB (montage B) ou + 31 dB (montage A) :

| À la carte | Montage B (séparateur) | Montage A (une voie) |
|---|---|---|
| −120 dBm | −85.5 dBm | −89 dBm |
| −100 dBm | −65.5 dBm | −69 dBm |
| −85 dBm | −50.5 dBm | −54 dBm |
| −60 dBm (maximum) | −25.5 dBm | −29 dBm |

**Référence 10 MHz** : la base de temps interne du 8648C est à ±1–2 ppm (1,5–3 kHz à L1), moins précise que notre TCXO
(~0,1 ppm). Pour mesurer le TCXO au test 1, brancher la **référence 10 MHz du lab sur REF INPUT** (face arrière) et
vérifier l'indication de référence externe ; le noter dans la remarque. Sans référence, le test 1 vérifie seulement la
présence de la raie.

Garder DC blocks et atténuateur de 30 dB même si le 8648C descend seul à −136 dBm : ils protègent contre le 5 V de la
carte et contre une erreur de saisie (+10 dBm au lieu de −100).

## Montages

```
Montage A (une voie)
  Générateur ──câble── [atténuateur 30 dB] ──câble── [DC block] ── J1 (CH1)   ou   J4 (CH2)

Montage B (deux voies, même signal)
                                                ┌──câble 1── [DC block] ── J1 (CH1)
  Générateur ── [atténuateur 30 dB] ── séparateur┤
                                                └──câble 2── [DC block] ── J4 (CH2)
```

## Comment on enregistre (pour tous les tests)

```bash
cd ~/Desktop/gnss_receiver_max2771
experiments/261016_lab_generateur/enreg.sh NOM [DUREE_s] [CONF | -]
```
Le script pose 4 questions (type de test, fréquence du générateur, **niveau à la carte**, remarque), enregistre les deux
voies dans `data/lab_AAMMJJ/NOM_ch1.bin` et `NOM_ch2.bin`, et ajoute une ligne à `data/lab_AAMMJJ/carnet.csv`.
- `DUREE` : 3 s par défaut.
- `CONF` : par défaut `pocket_board_L1L1_12MHz.conf` (les deux voies à 1575,42 MHz, 12 MHz). La carte est reconfigurée
  à chaque enregistrement. **`-` = ne pas reconfigurer** (utile au test 3).

L'analyse se fait avec `python3 experiments/261016_lab_generateur/analyse.py raie|puissance|phase …`
(figures dans `data/lab_AAMMJJ/figures/`).

---

## Test 0 : bruit, générateur en RF OFF (5 min)

Montage B, tout branché, **générateur en RF OFF**.
```bash
experiments/261016_lab_generateur/enreg.sh bruit0 3
#   bruit / (vide) / (vide) / montage B RF OFF
python3 experiments/261016_lab_generateur/analyse.py raie bruit0
```
**Attendu** : spectre plat (forme du filtre de 4,2 MHz), pas de raie forte, rms ≈ 1,5–2 sur les deux voies.
Une raie forte ici = parasite (USB, horloge, générateur mal éteint) : noter sa fréquence, elle reviendra dans les autres
mesures. Si une voie est à rms ≈ 0 : elle n'est pas configurée ou le câble est mal serré.

## Test 1 : raie de vérification (10 min)

Montage B. Générateur : **1575,92 MHz** (LO + 500 kHz), niveau **−100 dBm à la carte** (−65,5 dBm affiché avec 30 dB
d'atténuateur), **RF ON**.
```bash
experiments/261016_lab_generateur/enreg.sh raie1 3
#   raie / 1575.92 / -100 / montage B
python3 experiments/261016_lab_generateur/analyse.py raie raie1
```
**Attendu** :
- une raie à **±500 kHz** sur les deux voies (le signe peut être inversé si I et Q sont permutés : le script le détecte) ;
- SNR **≈ 60 à 70 dB-Hz** (−100 dBm − (−174 dBm/Hz + facteur de bruit)) ;
- **décalage du LO** : la veille, le GNSS donnait −104 ppb (LO ≈ 163 Hz trop bas). Si le générateur est calé sur la
  référence 10 MHz du lab, le script doit trouver la même chose à ~20 ppb près : c'est une mesure indépendante du TCXO ;
- CH2 passe par le LNA bande basse (adapté pour L2/L5) : son SNR à L1 peut être plus bas que CH1. **Noter l'écart.**

Refaire avec une raie de l'autre côté (contrôle du sens du spectre) :
```bash
# générateur : 1574.92 MHz (LO - 500 kHz), même niveau
experiments/261016_lab_generateur/enreg.sh raie2 3
#   raie / 1574.92 / -100 / montage B, raie à -500 kHz
python3 experiments/261016_lab_generateur/analyse.py raie raie2
```
**À noter dans le carnet de lab** : générateur sur référence externe ou non, modèle du générateur, pertes mesurées.

## Test 2 : linéarité et compression (20 min)

Montage B, générateur à **1575,92 MHz**. On monte le niveau par pas, **de −120 à −60 dBm à la carte** :
−120, −115, −110, −105, −100, −95, −90, −87, −85, −83, −80, −75, −70, −65, −60.
Pour chaque niveau (exemple pour −120 dBm à la carte, soit −85,5 dBm affiché) :
```bash
experiments/261016_lab_generateur/enreg.sh p-120 2
#   puissance / 1575.92 / -120 / (vide)
```
puis `p-115`, `p-110`… en changeant le niveau du générateur avant chaque commande. **Ne pas dépasser −60 dBm à la carte.**
À la fin :
```bash
python3 experiments/261016_lab_generateur/analyse.py puissance
```
**Attendu** :
- zone linéaire : SNR qui monte de 1 dB par dB (droite en tirets) ;
- le script donne le **bruit équivalent** et un **facteur de bruit approximatif** (inclut la perte de quantification de
  l'ADC 2-3 bits, donc un peu pessimiste) ;
- **compression** : le SNR décroche de la droite. La datasheet donne un P1dB du LNA vers −85 dBm ; l'AGC et l'ADC peu de
  bits peuvent la faire apparaître plus tôt. Le script affiche le niveau où l'écart dépasse 1 dB.
- La colonne `rms` montre l'AGC : elle reste constante tant que le bruit domine, puis bouge quand la raie domine.

## Test 3 : phase entre les deux voies (20 min)

Montage B, **les deux câbles de même longueur**, générateur à **1575,92 MHz**, **−100 dBm** à la carte.
C'est un vrai « zero baseline » : le même signal arrive sur les deux voies, toute variation de phase vient de la carte.

```bash
D=experiments/261016_lab_generateur
# 3a. stabilité dans un enregistrement long (avec configuration)
$D/enreg.sh ph01 30
#   phase / 1575.92 / -100 / 3a 30 s, avec config
# 3b. trois enregistrements SANS reconfigurer la carte
$D/enreg.sh ph02 5 -
$D/enreg.sh ph03 5 -
$D/enreg.sh ph04 5 -
#   phase / 1575.92 / -100 / 3b sans reconfig
# 3c. trois enregistrements AVEC reconfiguration (pocket_dump -c)
$D/enreg.sh ph05 5
$D/enreg.sh ph06 5
$D/enreg.sh ph07 5
#   phase / 1575.92 / -100 / 3c avec reconfig
# 3d. débrancher l'USB 5 s, rebrancher, attendre que lsusb montre 04b4:1004, puis :
$D/enreg.sh ph08 5
$D/enreg.sh ph09 5
#   phase / 1575.92 / -100 / 3d après coupure USB
# 3e. RF OFF, ÉCHANGER les deux câbles en sortie du séparateur (câble 1 sur J4, câble 2 sur J1), RF ON :
$D/enreg.sh ph10 5 -
#   phase / 1575.92 / -100 / 3e câbles échangés
```
Analyse :
```bash
python3 $D/analyse.py phase ph01                          # stabilité sur 30 s
python3 $D/analyse.py phase ph02 ph03 ph04 ph05 ph06 ph07 ph08 ph09 ph10
```
**Attendu** (d'après J.-M. Friedt sur sa carte) :
- 3a : phase stable dans l'enregistrement, écart-type de quelques degrés, dérive lente ;
- 3b : **même phase** d'un enregistrement à l'autre sans reconfiguration ;
- 3c : à vérifier sur notre carte (Friedt : gardée si on reprogramme dans la même bande) ;
- 3d : **phase différente** après coupure d'alimentation (les PLL des deux MAX2771 se verrouillent au hasard) ;
- 3e : la différence entre ph10 et ph04 = **2 × (déphasage des câbles)** ; ce qui reste = déphasage propre aux voies.

Pourquoi c'est utile : la veille, la phase entre les deux antennes avait une composante commune qui dérivait de
0,05 cycle (18°) en 7 min. Ce test dit si cette dérive vient de la carte (LO des deux MAX2771) ou des antennes.

## Test 4 (bonus) : réponse de CH2 en L1, L2 et L5 (15 min)

Montage A sur **J4 (CH2)** seulement (dans le terminal : `D=experiments/261016_lab_generateur`), **−100 dBm à la carte** (−69 dBm affiché avec 30 dB). Pour chaque bande, régler le
générateur à LO + 500 kHz :

| Bande | Générateur | Commande | Analyse |
|---|---|---|---|
| L1 | 1575,92 MHz | `$D/enreg.sh ch2_L1 3` | `python3 $D/analyse.py raie ch2_L1` |
| L2 | 1228,10 MHz | `$D/enreg.sh ch2_L2 3 software/configs/pocketsdr/pocket_board_L1L2_12MHz.conf` | `python3 $D/analyse.py raie ch2_L2 --flo 1227.6` |
| L5 | 1176,95 MHz | `$D/enreg.sh ch2_L5 3 software/configs/pocketsdr/pocket_board_L1L5_24MHz.conf` | `python3 $D/analyse.py raie ch2_L5 --flo 1176.45 --fs 24` |

(Ne regarder que la ligne **CH2** : CH1 n'a rien de branché.) Comparer le SNR de CH2 dans les trois bandes.
**Lecture** : le 12/10, avec l'antenne, L5 arrivait ~27 dB sous L2. Si au générateur CH2 voit L5 et L2 au même niveau
(à quelques dB), **la carte n'est pas en cause : c'est l'antenne** qui ne capte pas L5.

---

## Après la séance

```bash
cat data/lab_*/carnet.csv            # vérifier que tout est noté
ls data/lab_*/figures/               # figures pour le rapport
```
Les fichiers `.bin` sont gros (≈ 6 Go en tout) : les garder jusqu'à ce que l'analyse soit faite, puis les supprimer en
gardant `carnet.csv` et `figures/`. Le dossier `data/lab_*` est hors Git.

## En cas de problème

| Symptôme | Cause probable | Que faire |
|---|---|---|
| `pocket_dump` : pas de carte / erreur USB | appli EliseSDR ouverte, ou firmware non chargé | fermer l'appli ; `lsusb` doit montrer `04b4:1004` |
| pas de raie, spectre plat | générateur en RF OFF, mauvaise fréquence, câble desserré | vérifier RF ON, fréquence = LO ± 500 kHz, serrer les SMA |
| raie à −500 kHz au lieu de +500 | spectre inversé (I/Q) | normal, le script le corrige |
| raie présente mais SNR très bas sur une voie | DC block oublié et bias-T qui charge la ligne, ou voie mal configurée | vérifier le montage, refaire le test 0 |
| beaucoup de raies parasites | niveau trop fort (saturation, harmoniques) | baisser le niveau (−100 dBm) |
| `enreg.sh` : « existe déjà » | même NOM réutilisé | choisir un autre NOM (ex. `raie1b`) |

## Fichiers

- `enreg.sh` : enregistrement des deux voies + carnet
- `analyse.py` : analyses `raie`, `puissance`, `phase` (testé sur signal synthétique : retrouve le décalage du LO à
  0,1 Hz et la phase à 0,1° près)
