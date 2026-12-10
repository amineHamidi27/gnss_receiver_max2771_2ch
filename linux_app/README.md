# EliseSDR pour Linux

Version de bureau de l'appli Android [EliseSDR](../android_app/) : **mêmes écrans, même design, mêmes
fonctions** (Device, Spectrum, Tracking, Position, Map, RTK, Settings, Lab, Iridium), avec la carte
MAX2771 + FX2LP branchée en USB sur le PC.

![EliseSDR sous Linux](elisesdr-desktop/packaging/elisesdr.png)

## Installer

```bash
sudo apt install ./elisesdr_0.1.0-1_amd64.deb          # installe dans /opt/elisesdr (Java inclus)
sudo cp elisesdr-desktop/packaging/99-elisesdr.rules /etc/udev/rules.d/
sudo udevadm control --reload && sudo udevadm trigger  # accès USB sans root
```

L'appli apparaît dans le menu (catégorie Science) ou se lance avec `/opt/elisesdr/bin/elisesdr`.

Pour une carte **sans firmware en EEPROM** (vue comme `04B4:8613`), l'appli charge le firmware toute
seule avec `cycfx2prog` ou `fxload` (à installer) ; la carte revient en `04B4:1004`.

## Fichiers

| Quoi | Où |
|---|---|
| Sorties (NMEA, RTCM, journaux, .pos, GPX, IF brut) | `~/EliseSDR/` (bouton « Share » = ouvre le dossier) |
| Réglages | `~/.config/elisesdr/settings.properties` |
| Cache des tuiles OpenStreetMap | `~/.cache/elisesdr/tiles/` |

## Développer : modifier, tester, puis empaqueter

Prérequis : Java 17 ou plus pour lancer Gradle, `cmake`, `gcc`/`g++` (libusb, RTKLIB, Pocket SDR sont fournis).
Le JDK 25 qui compile l'appli (Kotlin 2.4, Compose Multiplatform 1.12, Gradle 9.7) est téléchargé automatiquement
par Gradle la première fois (connexion internet nécessaire) ; `run-dev.sh` choisit le Java qui lance Gradle.

```bash
./run-dev.sh             # lance l'appli depuis les sources (recompile seulement ce qui a changé)
./run-dev.sh package     # une fois la modif validée : fait le .deb et le copie ici
```

Pendant le développement, **pas de .deb à refaire** : après une modification (Kotlin, écrans,
moteur C, configs dans `android_app/.../assets/conf`), fermer la fenêtre et relancer `./run-dev.sh`.
Ne pas lancer en même temps la version installée (`/opt/elisesdr`) : une seule appli peut utiliser
la carte USB.

## Architecture

L'appli est en **Compose Desktop** (Kotlin), la même technologie que l'appli Android (Jetpack Compose) :

- **Code partagé, compilé tel quel depuis `android_app/`** (`srcDir` dans `build.gradle.kts`) :
  tout `core/` (moteur récepteur, RTK + NTRIP, Iridium, interférences, Lab, réglage auto des boucles),
  les réglages, le thème, les composants et 8 écrans sur 9. Une modification de l'appli Android
  s'applique donc aussi à Linux.
- **Moteur natif** : `libpocketsdr_jni.so` (Pocket SDR + RTKLIB + JNI) compilé avec le **même
  `CMakeLists.txt`** que l'appli Android (AVX2 sur x86_64). Sur Linux, Pocket SDR ouvre la carte
  directement avec libusb.
- **Couche de compatibilité** `src/main/kotlin/compat/` : petites versions Linux des classes Android
  utilisées par le code partagé (`Context`, `SharedPreferences` → fichier, `Intent` « partager » →
  ouvre le dossier, `Log`, `Base64`, `Bitmap`, `BackHandler` → touche Échap…).
- **Spécifique Linux** `src/main/kotlin/com/hamidi/pocketsdr/` : fenêtre principale, détection USB
  par `/sys/bus/usb`, chargement du firmware, service récepteur, et la **carte** (osmdroid n'existe
  que sur Android : carte OpenStreetMap dessinée en Compose, glisser = déplacer, molette = zoom).

## Différences avec Android

- Pas de notification ni de service en arrière-plan : le récepteur tourne tant que la fenêtre est ouverte.
- « Garder l'écran allumé » est sans effet.
- La fenêtre passe automatiquement en disposition « paysage » (barre latérale) ou « portrait »
  (barre en bas) selon sa forme.

## Dépannage : antenne branchée sur CH2

Avec une conf où CH1 et CH2 ont le même LO (ex. `pocket_board_L1L1_24MHz.conf`), l'appli suit les signaux sur
**CH1** : si l'antenne est sur CH2, aucun satellite. En attendant le réglage « entrée antenne CH1 / CH2 »
(prévu), mettre dans **Réglages → Extra options** :

```
-RFCH L1CA:2 -RFCH E1B:2 -RFCH E1C:2 -RFCH L1CP:2
```

puis Stop / Start. (Avec cette conf, ne pas cocher B1I, hors fenêtre, ni B1CD, qui ne s'acquiert pas seul.)

