# Projet M2 — Session décembre (08–19 décembre)

D'après **projetM1_FX2LP_6.pdf** (J.-M. Friedt, 9 décembre 2025). Suite de la session d'octobre :
angle d'arrivée (anti-spoofing), dérive de l'oscillateur, RINEX, GNSS brut Android, transfert de temps.

PDF de référence : http://jmfriedt.free.fr/projetM1_FX2LP_6.pdf
Fin de M2 : **rapport + présentation orale**.

## Tâches

### 1. Angle d'arrivée (DoA) — anti-brouillage / anti-spoofing
- [ ] Deux antennes (CH1 et CH2) avec **la même horloge** → comparer les **phases** entre voies.
- [ ] En déduire la direction d'arrivée du signal (détection d'un leurre / brouilleur).
- [ ] Tenir compte de la **PLL interne** de chaque MAX2771 (24 MHz → LO) qui ajoute une phase propre.
- [ ] Côté Android : indicateurs de spoofing/jamming via variations d'**AGC et de SNR** (une antenne).
- Lien : objectif concret pour CH2 ; rejoint la CRPA (Controlled Radiation Pattern Antenna).

### 2. Dérive de l'oscillateur local (notre problème de TCXO)
- [ ] Reproduire la mesure **phase vs température** du prof (dépôt `max2771_fx2lp/250610_calibrate_phase`).
- [ ] Observer la dérive à la chauffe de la PLL et avec la température (ses courbes : 28 → 54 °C).
- [ ] Mettre en place une **recalibration de phase** (solution de fond, au lieu de la PLL 20 Hz actuelle).
- Lien : explique nos décrochages par vent / froid. Piste matérielle : TCXO plus stable (Epson TG2520SMN).

### 3. Format RINEX
- [ ] Comprendre le format (header + observations : pseudo-distance, phase, Doppler, C/N0).
- [ ] Générer du RINEX : `convbin -od -os file.ubx` (depuis un U-blox ZED-F9P de référence).
- [ ] Produire du RINEX **depuis notre chaîne** pour alimenter RTKLIB.

### 4. GNSS brut depuis Android
- [ ] Utiliser **Google GNSSLogger** (pseudo-distance, C/N0, Doppler bruts des satellites visibles).
- [ ] Convertir en RINEX avec **geagnss** (`raw_android_to_rinex`).
- [ ] Comparer mono- et bi-fréquence (smartphones L1/L5 : Xiaomi, Ulefone…).
- Lien : voie de données parallèle à l'appli EliseSDR.

### 5. Transfert de temps : cross-corrélation manuelle vs gnss-sdr
- [ ] **Acquisition** : Doppler grossier des satellites visibles.
- [ ] **GPS L1** : cross-corréler des **blocs de 1 ms**, suréchantillonner **×3 (zero-padding)**,
      **fit parabolique** du pic de corrélation.
- [ ] **Moyenne glissante sur 1000 estimations** (≈ 1 s).
- [ ] **Retirer l'ajustement parabolique** de la trajectoire du satellite.
- [ ] Comparer aux pseudo-distances **gnss-sdr** du même satellite (×1/(3·10⁸)·10⁹ ns).
- [ ] Évaluer la stabilité avec la **MDEV** (déviation d'Allan modifiée).
- Réglages gnss-sdr : `GPS_L1_CA_DLL_PLL_Tracking`, `pll_bw_hz=30`, `dll_bw_hz=4`, `order=3`, `early_late=0.5`.

### 6. Mélange de constellations
- [ ] **GGTO** (décalage temps Galileo↔GPS, diffusé à < 5 ns) → **mélanger pseudo-distances GPS + Galileo**
      dans le calcul de position.

### 7. Ouverture
- [ ] LuGRE : GNSS en orbite / surface lunaire (données `NavsasPolito/LuNART`, Zenodo 16411687).

## Livrables de la session
- [ ] Mesure de DoA / phase différentielle CH1–CH2.
- [ ] Courbe de dérive de phase vs température de notre carte.
- [ ] Fichier RINEX produit depuis notre chaîne ou GNSSLogger.
- [ ] Comparaison cross-corrélation manuelle vs gnss-sdr (+ MDEV).
- [ ] **Rapport final + support de présentation orale.**

## Ce qu'on a déjà (utile ici)
- Deux voies CH1/CH2 sur la carte (pour la DoA).
- Acquisition maison : `software/signal_processing/matlab/`.
- Confs carte : `software/configs/pocketsdr/`.
- Article TCXO/PLL : `docs/reports/` (base pour la partie dérive d'oscillateur).
