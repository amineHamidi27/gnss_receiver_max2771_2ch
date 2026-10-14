#!/bin/sh
# EliseSDR Linux en mode developpement : recompile seulement le code modifie (Kotlin + moteur C)
# et lance l'appli depuis les sources, sans paquet .deb.
#   ./run-dev.sh            lancer (fermer la fenetre puis relancer apres une modif)
#   ./run-dev.sh package    faire le .deb une fois la modif validee (copie dans linux_app/)
cd "$(dirname "$0")/elisesdr-desktop" || exit 1
[ -z "$JAVA_HOME" ] && [ -d "$HOME/.jdks/jdk-17.0.20.1+1" ] && export JAVA_HOME="$HOME/.jdks/jdk-17.0.20.1+1"
if [ "$1" = "package" ]; then
    ./gradlew packageDeb --console=plain -q && cp build/compose/binaries/main/deb/elisesdr_*.deb .. \
        && echo "Paquet : $(ls ../elisesdr_*.deb)  ->  sudo apt install ./$(basename ../elisesdr_*.deb)"
else
    exec ./gradlew run --console=plain -q
fi
