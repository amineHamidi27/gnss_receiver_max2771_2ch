# Cours 1 — Introduction GNSS et SDR

PDF : `projetM1_FX2LP_1.pdf`

## Points clés
- **GNSS** = constellations d'horloges atomiques dans l'espace (GPS, Galileo, BeiDou, GLONASS) → PNT
  (Position, Navigation, Temps), omniprésent, fort impact économique si perturbé.
- **SDR** : idéalement antenne → ADC ; en pratique transposition RF → bande de base. Spectre asymétrique
  → échantillons **complexes I + jQ**. Détecteur I/Q matériel, ou FI + transposition logicielle.
- **GNSS sous le bruit thermique** → pas besoin d'ADC haute résolution : **2 bits suffisent**.
- **Pourquoi beaucoup de bande** : constellations et codages de plus en plus larges —
  GPS L1 C/A 2,046 MHz, Galileo E1 4 MHz, GPS L5 24 MHz, Galileo E5a 20,46 MHz.
- Chaîne : enregistrer I/Q → pseudo-distances (temps de vol) → positions des satellites (orbites)
  → position du récepteur (PVT par itération sur ≥ 4 pseudo-distances).

## Organisation du projet (rappel du prof)
- Travail continu sur 2 ans, 2 semaines avant/après vacances dédiées.
- Encadrant dispo 2 matinées par semaine dédiée. Un rapport par semestre, oral en fin d'année.
- **Garder trace des avancées** et penser à l'histoire qu'on veut raconter.

## Travail
Cours théorique, pas de code. Sert d'introduction au rapport (contexte, enjeux, principe SDR).
