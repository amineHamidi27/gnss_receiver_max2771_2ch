# android_app/

Application Android **PocketSDR** (`pocketsdr-android/`) : le récepteur Pocket SDR complet tourne sur le
téléphone, la carte `hardware/sdr_board_max2771` est branchée en USB OTG.

Ajouts pour cette carte (2026-10-04) :
- confs `pocket_board_*.conf` dans `app/src/main/assets/conf/` (CH2 sur le LNA bande basse), conf par défaut
  `pocket_board_L1L1_24MHz.conf`
- réglages PLL / FLL large / FLL étroite / DLL + préréglage « This board » (20 / 20 / 10 / 0,5 Hz) :
  indispensable avec le TCXO instable de la carte
- onglet **Map** : trajectoire sur OpenStreetMap (osmdroid), distance, dispersion, export GPX

## Compiler

```bash
cd android_app/pocketsdr-android
export JAVA_HOME=$HOME/.jdks/jdk-17.0.20.1+1     # JDK complet (le Java 21 du système n'a pas jlink)
export ANDROID_HOME=$HOME/Android/Sdk            # SDK 34, NDK 26.3.11579264, CMake 3.22.1
./gradlew assembleDebug
# APK : app/build/outputs/apk/debug/app-debug.apk
```

## Installer

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
```
ou copier l'APK sur le téléphone et l'ouvrir (autoriser « installer des applis inconnues »).

## Utiliser

- Carte avec firmware en EEPROM (04b4:1004) : détectée directement.
- **Carte vierge (04b4:8613)** : l'application charge elle-même le firmware en RAM
  (`assets/firmware/my_fw.ihx`, requête Cypress 0xA0, comme `cycfx2prog`), puis la carte
  réapparaît en 04b4:1004. Deux autorisations USB sont demandées (FX2 vierge, puis carte).
  Après une modification du firmware : recopier `firmware/fx2lp_max2771/build/my_fw.ihx` dans
  `app/src/main/assets/firmware/` et recompiler l'APK.
