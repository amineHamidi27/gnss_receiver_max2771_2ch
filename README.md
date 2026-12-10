# Récepteur GNSS basé sur le MAX2771

Récepteur GNSS logiciel (SDR) construit autour du front-end RF **Maxim MAX2771**,
de l'acquisition des échantillons IQ jusqu'au calcul de position.

Auteur :Hamidi Touati

## Résultats

| Date | Jalon |
|------|-------|
| 2026-09-29 | Premier fix de position GPS + Galileo (PocketSDR, 5 satellites, Besançon) — voir [experiments/260929_first_fix_pocketsdr](experiments/260929_first_fix_pocketsdr/) |
| 2026-10-03 | Firmware FX2LP corrigé ; fix GPS + Galileo avec PLL 20 Hz (TCXO instable), 2,8 m rms ; U2 (CH2) défectueux remplacé → GPS L2C reçu — voir [experiments/261003_spectre_canaux](experiments/261003_spectre_canaux/) |
| 2026-10-10 | TCXO modifié : la phase porteuse tient (PLI 0,91–0,95 contre ≤ 0,55 avant) — voir [experiments/261010_tcxo_test](experiments/261010_tcxo_test/) |
| 2026-10-12 | Double fréquence : 6 GPS reçus en L1 C/A et en L2CM, retards de code identiques à 0,1 µs — voir [experiments/261012_L1L2_12MHz](experiments/261012_L1L2_12MHz/) |
| 2026-10-15 | Deux antennes sur la même carte : bruit de phase en double différence de 3 mm, matériel hors de cause pour le RTK — voir [experiments/261015_deux_antennes](experiments/261015_deux_antennes/) |
| 2026-10-18 | L5 absent à cause de l'antenne (pas de bande L5), pas de la carte — voir [experiments/261018_sweep_ch2](experiments/261018_sweep_ch2/) |
| 2026-12-05 | **RTK centimétrique** : cause des faux fix trouvée (coups de phase du LO de CH1 en RDIV 400 + PLL trop large) ; en rejeu, 417 fix sur 417 justes, fix stable à 137 s — voir [experiments/261205_rtk_sauts_phase](experiments/261205_rtk_sauts_phase/) |
| 2026-12-05 → 07 | **Position par les satellites Iridium**, sans GPS : méthodes QDG et 2 étapes, 0,50 km d'erreur médiane sur 63 min dans l'appli ; **boussole par la phase (PDOA)** avec deux antennes — voir [experiments/261205_geoloc_qdg](experiments/261205_geoloc_qdg/) |
| 2026-12-06 | Brouillage GPS simulé (ajouté aux I/Q, sans émission radio) : GPS perdu dès J/N 15 dB — voir [experiments/261206_brouillage_gps](experiments/261206_brouillage_gps/) |
| 2026-12-07 | Radar passif sur cible fixe : pas de cible détectée ; l'« écho » de G28 est son lobe secondaire de code C/A — voir [experiments/261207_radar_fixe](experiments/261207_radar_fixe/) |
| 2026-12-08 | Test du matériel avec la conf de l'appli : registres conformes, PLL verrouillées sur le TCXO, plus de coups de LO sur CH1 (balayage en fréquence en cours) — voir [experiments/261208_test_materiel](experiments/261208_test_materiel/) |

Récapitulatif de toutes les campagnes : [experiments/README.md](experiments/README.md).

## Architecture

```
 Antenne ──► MAX2771 ──► FX2LP (USB) ──► PC
  (L1/E1,      (LNA, mixer,   (firmware     ├─ acquisition (GNU Radio, Python)
   L5/E5)       filtre, ADC)   bulk USB)     ├─ traitement (acquisition, tracking — MATLAB/Python)
                                             └─ PVT (PocketSDR, GNSS-SDR)
```

## Organisation du dépôt

| Dossier | Contenu |
|---------|---------|
| [docs/](docs/) | Rapports, notes, images, liste des références (les PDF ne sont pas versionnés) |
| [hardware/](hardware/) | Ma carte SDR 2×MAX2771 (KiCad), front-end d'évaluation, antenne patch / réseau d'antennes |
| [firmware/](firmware/) | Firmware FX2LP de la carte SDR (C / SDCC, compatible Pocket SDR) |
| [asic_to2725/](asic_to2725/) | Conception du chip TO2725 (sky130) : MATLAB, SPICE, xschem, magic, RTL |
| [software/](software/) | Acquisition, traitement du signal GNSS, fichiers de configuration |
| [experiments/](experiments/) | Une campagne de mesure = un dossier daté `AAMMJJ_nom` |
| [data/](data/) | Enregistrements IQ bruts (non versionnés, trop volumineux) |
| [third_party/](third_party/) | Projets externes utilisés (PocketSDR, max2771_fx2lp) en sous-modules Git |
| [tools/](tools/) | Scripts utilitaires (import des anciens dossiers, etc.) |

## Application EliseSDR (Android et Linux)

EliseSDR est le récepteur complet dans une seule appli : la carte MAX2771 + FX2LP est branchée en USB,
et l'appli fait l'acquisition, la poursuite, la position, le RTK (corrections NTRIP) et la réception
Iridium. Elle est basée sur [Pocket SDR](https://github.com/tomojitakasu/PocketSDR) (T. Takasu).

### Ce qu'il faut

| | Android | Linux |
|---|---|---|
| Système | Android 8.0 ou plus, processeur 64 bits ARM (arm64-v8a) | PC x86_64 sous Debian / Ubuntu |
| Liaison | adaptateur ou câble **USB OTG** | câble USB de données (pas « charge seule ») |
| Fichier | `EliseSDR-<version>.apk` | `elisesdr_<version>_amd64.deb` (Java inclus) |

Il faut aussi la carte [`hardware/sdr_board_max2771`](hardware/) et une **antenne GNSS active** :
la carte l'alimente en 5 V par le connecteur SMA. Branchez l'antenne L1 sur CH1 (J1) et, pour la
double fréquence, une antenne L1/L2 sur CH2 (J4). Les satellites ne se voient que dehors ou près
d'une fenêtre.

Les fichiers se téléchargent sur la page
[**Releases**](https://github.com/amineHamidi27/gnss_receiver_max2771_2ch/releases/latest).

### Installer sur Android

1. Téléchargez l'APK sur le téléphone.
2. Ouvrez-le. Android demande d'**autoriser l'installation d'applis inconnues** pour le navigateur
   ou le gestionnaire de fichiers : acceptez, puis installez.
3. Branchez la carte avec l'adaptateur OTG, puis acceptez l'autorisation USB proposée par EliseSDR.
   Une carte sans firmware en EEPROM demande deux autorisations : l'appli charge elle-même le
   firmware, puis la carte réapparaît.

Depuis un PC, on peut aussi installer l'APK avec `adb install -r EliseSDR-<version>.apk`.

### Installer sur Linux

```bash
sudo apt install ./elisesdr_<version>_amd64.deb      # installe dans /opt/elisesdr
# accès à la carte USB sans root (règle fournie dans le dépôt, pas dans le .deb)
wget https://raw.githubusercontent.com/amineHamidi27/gnss_receiver_max2771_2ch/main/linux_app/elisesdr-desktop/packaging/99-elisesdr.rules
sudo cp 99-elisesdr.rules /etc/udev/rules.d/
sudo udevadm control --reload && sudo udevadm trigger
```

L'appli est dans le menu (catégorie Science), ou se lance avec `/opt/elisesdr/bin/elisesdr`.
Pour une carte sans firmware en EEPROM (vue comme `04b4:8613`), installez aussi `cycfx2prog` ou
`fxload` : l'appli s'en sert pour charger le firmware.

### Premier lancement

1. Écran **Device** → *Configuration* : `elise_L1E1B1_L2E5b_RDIV20_24MHz.conf`
   (CH1 en L1/E1/B1, CH2 en L2/E5b). La carte est reconfigurée à chaque démarrage ; l'EEPROM
   n'est jamais modifiée.
2. Écran **Device** → *Signals* : `L1CA`, `E1B`, `L2CM` (plus `B1I` si vous le voulez).
3. **Start**. Les satellites apparaissent dans *Tracking*, puis la position dans *Position* et *Map*
   au bout de 30 à 60 s dehors.
4. **RTK** (facultatif) : écran *RTK* → *Setup*. Par défaut, le réseau gratuit
   [Centipede](https://centipede.fr) (`caster.centipede.fr:2101`, utilisateur et mot de passe
   `centipede`) ; choisissez une base proche (moins de 10–15 km). Pour Galileo en RTK, gardez **E1B**
   et pas E1C : les bases Centipede diffusent L1X, qui n'a pas la même référence de phase qu'E1C.
5. **Iridium** (facultatif, antenne bande L, ciel dégagé), écran *Settings* → *Iridium* :

   | Configuration | Montage | Ce que l'appli fait |
   |---|---|---|
   | `elise_IRIDIUM_24MHz.conf` | antenne Iridium sur CH1, antenne L1 sur CH2 | position par le Doppler Iridium (**QDG** et **2 étapes**), comparée au fix GPS de CH2 |
   | `elise_IRIDIUM2_24MHz.conf` | une antenne Iridium sur **chaque** voie, 20 à 50 cm d'écart | en plus : **boussole par la phase (PDOA)**, orientation de la base d'antennes |

   Les orbites (TLE) sont téléchargées sur Internet au démarrage. Méthodes et résultats :
   [experiments/261205_geoloc_qdg](experiments/261205_geoloc_qdg/README.md).
6. **Inmarsat** (facultatif) : `elise_INMARSAT_24MHz.conf` (Inmarsat sur CH1, L1 sur CH2), écran *Settings* → *Inmarsat*.

Les sorties (NMEA, RTCM, journaux, `.pos`, GPX) vont dans le dossier `EliseSDR/` :
`Android/data/com.hamidi.elisesdr/files/EliseSDR/` sur le téléphone, `~/EliseSDR/` sous Linux
(fichiers Iridium dans `~/EliseSDR/iridium/` sous Linux).

### Si ça ne marche pas

| Symptôme | À vérifier |
|---|---|
| La carte n'est pas détectée | câble de données, autre port USB (le hub doit fournir assez de courant pour la carte et les antennes), règle udev sous Linux |
| Aucun satellite | antenne dehors, bonne voie (L1 sur CH1), bon fichier de configuration |
| L'appli Linux ne trouve pas la carte | une seule appli peut l'utiliser à la fois : fermez `pocket_dump`, `pocket_trk` ou une autre EliseSDR |
| L'appli Linux plante au *Start* (`SIGILL`, `Illegal instruction`, `hs_err_pid*.log` dans `sdr_func_init`) | processeur sans AVX2 (Intel avant Haswell 2013, AMD avant Excavator 2015) : vérifiez avec `grep -c avx2 /proc/cpuinfo` (0 = pas d'AVX2). Le `.deb` est compilé avec l'AVX2 : compilez depuis les sources (voir plus bas), le moteur détecte alors le processeur |

### Compiler l'appli soi-même

- **Android** (JDK 17, Android SDK 34, NDK 26.3.11579264, CMake 3.22.1) :
  ```bash
  cd android_app/elisesdr-android
  ./gradlew assembleRelease     # APK : app/build/outputs/apk/release/
  ```
  Sans `keystore.properties`, l'APK est signé avec la clé de débogage. Il s'installe quand même,
  mais il ne peut pas remplacer un APK officiel déjà installé : désinstallez d'abord celui-ci.
- **Linux** (Java 17 ou plus pour lancer Gradle, `cmake`, `gcc`/`g++` ; libusb, RTKLIB et Pocket SDR sont fournis dans le dépôt).
  Le JDK 25 qui compile l'appli (Kotlin 2.4, Compose Multiplatform 1.12, Gradle 9.7) est téléchargé
  automatiquement par Gradle la première fois (connexion internet nécessaire) :
  ```bash
  linux_app/run-dev.sh            # lance l'appli depuis les sources
  linux_app/run-dev.sh package    # fabrique le .deb dans linux_app/
  ```
  Le moteur Pocket SDR n'utilise l'**AVX2** que si le processeur qui compile l'a. Sinon, il garde le
  code C générique : plus lent, mais il marche aussi sur les anciens processeurs (testé sur un i5-3610ME).
  Pour forcer ce choix, par exemple pour fabriquer un `.deb` destiné à d'autres PC (le réglage reste
  dans le cache de CMake pour les compilations suivantes) :
  ```bash
  rm -rf linux_app/elisesdr-desktop/build/native
  cmake -S android_app/elisesdr-android/app/src/main/cpp -B linux_app/elisesdr-desktop/build/native \
        -DCMAKE_BUILD_TYPE=Release -DPOCKETSDR_AVX2=OFF
  linux_app/run-dev.sh package
  ```

Détails : [android_app/elisesdr-android/README.md](android_app/elisesdr-android/README.md) et
[linux_app/README.md](linux_app/README.md).

## Démarrage rapide

```bash
git clone --recursive https://github.com/amineHamidi27/gnss_receiver_max2771_2ch.git
cd gnss_receiver_max2771_2ch
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Outils utilisés

MATLAB, Python (NumPy, SigMF), GNU Radio, PocketSDR, GNSS-SDR, ngspice, xschem, magic, KiCad.

## Crédits et licence

Projet basé sur [Pocket SDR](https://github.com/tomojitakasu/PocketSDR) de **Tomoji Takasu** et sur
[max2771_fx2lp](https://github.com/jmfriedt/max2771_fx2lp) de **Jean-Michel Friedt**.
Détail des travaux utilisés et de leurs licences : [CREDITS.md](CREDITS.md).

Code : BSD-2-Clause ([LICENSE](LICENSE)), sauf `firmware/` en GPL-3.0-or-later (dérivé de max2771_fx2lp).
