# EliseSDR pour Linux

Application desktop Linux Kotlin/JVM pour la carte SDR MAX2771. Elle réutilise le
cœur PocketSDR et le pont JNI de l’application Android ; la communication USB du
PC passe directement par libusb.

## Prérequis de compilation

- JDK 17 ou plus récent (avec interface graphique et en-têtes JNI)
- CMake, compilateur C/C++ et `make`
- Gradle est fourni par le wrapper de l’application Android

Exemple Debian/Ubuntu :

```bash
sudo apt install openjdk-17-jdk cmake build-essential
```

## Construire et lancer

Depuis le dépôt :

```bash
cd desktop_linux
../android_app/elisesdr-android/gradlew run
```

Gradle compile le pont natif Linux, copie les configurations MAX2771, puis lance
l’interface desktop. Le binaire natif est compilé pour l’architecture de la
machine ; les instructions AVX2 du cœur PocketSDR supposent un processeur x86-64
compatible.

Pour produire un répertoire installable :

```bash
../android_app/elisesdr-android/gradlew installDist
build/install/EliseSDR-Linux/bin/elisesdr-linux
```

Le chargement du cœur natif sans ouvrir l’interface peut être vérifié ainsi :

```bash
build/install/EliseSDR-Linux/bin/elisesdr-linux --native-info
```

## USB

La carte doit être programmée avec le firmware PocketSDR et être visible comme
`04b4:1004`. L’interface Android sait charger le firmware dans un FX2 vierge ;
le chargement RAM du firmware n’est pas encore proposé par l’application Linux.

Ajouter une règle udev, puis rebrancher la carte :

```bash
sudo cp udev/70-elisesdr.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
```

La règle donne accès à la carte au groupe `plugdev`. Si ce groupe n’existe pas,
adapter le groupe de la règle à celui de l’utilisateur. Ajouter l’utilisateur au
groupe choisi si nécessaire, puis fermer et rouvrir la session. Une
déconnexion/reconnexion de la carte peut aussi être nécessaire.

La configuration sélectionnée règle le MAX2771 et son oscillateur local. Pour
recevoir Iridium, sélectionner `pocket_board_IRIDIUM_24MHz.conf`; pour GNSS,
sélectionner une configuration GNSS adaptée à l’antenne et aux bandes utilisées.
La sortie NMEA est écrite dans `desktop_linux/output/`.

## Limitations actuelles

- Le MVP Linux fournit le démarrage/arrêt USB, le suivi des canaux GNSS, la position
  PVT, le spectre et une waterfall Iridium.
- Le réglage USB, le chargeur du firmware FX2 vierge, NTRIP/RTK, la carte, les
  outils de laboratoire et le décodage Iridium complet restent à porter depuis
  l’interface Android.
- L’accès à la carte dépend des permissions udev et de la compatibilité de la
  configuration RF choisie.
