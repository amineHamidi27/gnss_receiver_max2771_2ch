# Projet M2 — Session octobre (12–23 octobre 2026)

D'après **projetM1_FX2LP_5.pdf** (J.-M. Friedt) : *Software defined radio receiver for multi-band GNSS reception*.
Objectif de la session : de l'acquisition à la poursuite, puis à la position (PVT), sur la carte FX2LP + MAX2771.

PDF de référence : http://jmfriedt.free.fr/projetM1_FX2LP_5.pdf (version du **11 octobre 2026**, 13 pages,
copiée ici).

**Modifications du prof (version 11/10/2026 par rapport à celle de décembre 2025)** :
- **Calendrier 2026** : session 1 du 12 au 23 octobre (J.-M. Friedt le **12/10** et le **19/10**), session 2 du
  7 au 18 décembre (08/12 et 14/12). Fin de M2 : rapport + soutenance.
- **Poursuite « manuelle »** : nouvelle référence vers la fonction de poursuite de Pocket SDR,
  `src/sdr_ch.c` ligne 492, `void track_sig(...)` (modèle pour notre `track_l1ca.m`).
- **Nouvelles diapos 11–12 « Other signals in the L-band? »** : le satellite **NISAR** (NASA-ISRO, lancé en
  juillet 2025) émet en bande L à **1229 ± 10 MHz (bande GPS L2)** : radar passif (une antenne vers le
  satellite pour la référence, une vers les cibles pour les échos), matrice temps rapide × chirps. Démontré
  avec un B210 **et avec l'ADC 2 bits du MAX2771** ; code : https://github.com/jmfriedt/NISAR_pbr.
  Notre CH2 reçoit cette bande (vérifié le 11/10 : GPS L2C et GLONASS G2, `experiments/261011_ch1_check`).

## Objectif global
Partir des échantillons I/Q bruts de la carte et aller jusqu'à la position, en comprenant **chaque étape**
(acquisition → poursuite → navigation → PVT), avec trois niveaux d'outils : Pocket SDR, gnss-sdr, RTKLIB,
et notre propre chaîne (MATLAB / C).

## Matériel et format
- Carte FX2LP + MAX2771, LO 1575,42 MHz.
- Conf **4 MHz I/Q** (`pocket_L1L1_4MHz.conf` : F_LO 1575,420, F_ADC 4 MHz IQ, BW 2,5 MHz).
- ⚠️ **4 MS/s fonctionne, 8 MS/s échoue** (bruit excessif en bande de base) — rester à 4 MHz.
- **Sur notre carte (oct. 2026)** : 4,092 MHz marche mal et inverse le spectre ; on travaille à **12 MHz**
  (`pocket_board_CH2_L1_12MHz.conf`, antenne sur CH2), lecture des fichiers en **I − jQ** (`read_gnss.m`).
- Fichiers `pocket_dump` : ~2,3 Go pour 300 s à 4 MS/s.

## Tâches

### 1. Capture
- [ ] Appliquer la conf : `pocket_conf pocket_L1L1_4MHz.conf`
- [ ] Vérifier : `pocket_conf | head -5` (doit afficher F_ADC 4 MHz IQ, BW 2,5 MHz)
- [ ] Enregistrer **≥ 5 min** (pour recevoir les éphémérides) :
      `pocket_dump -t 300 capture.bin`
- [ ] Antenne dehors, ciel dégagé.

### 2. Acquisition (identifier les satellites visibles)
- [ ] Pocket SDR : `python3 pocket_acq.py -f 4 -d 15000 -sig L1CA -prn 1-32 capture.bin`
- [ ] Notre code : `demo_acquisition('capture.bin')` (dossier `software/signal_processing/matlab/`)
- [ ] Noter PRN, Doppler grossier, phase de code, C/N0 de chaque satellite.
- [ ] Recherche Doppler **large** si l'horloge dérive (le prof passe `MAX_DOP=29500`, `DOP_STEP=0.2`).

### 3. Poursuite (tracking)
- [ ] Pocket SDR : `python3 pocket_trk.py -f 4 -sig L1CA -prn 1-33 capture.bin`
- [x] Comprendre et implémenter nous-mêmes (notre `track_l1ca.m`, **fait 2026-10-12**, voir
      `3b_poursuite_maison/commandes.md` : même C/N0 et Doppler que Pocket SDR sur 6 satellites) :
  - [x] **PLL** (porteuse) : `φ = atan(Q/I)` mod π (insensible aux bits)
  - [x] **DLL** (délai) : discriminateur early-late `ε = (|E|−|L|)/(|E|+|L|)`, E/L à ±0,5 chip
  - [x] **Correction fine de fréquence** : maximiser la corrélation, condition `δf ≪ 1/durée_code`
  - [x] **Fit parabolique** du pic de corrélation (E=−1, P=max, L=+1) pour la position fine du pic
  - [x] **Bits de navigation** : `φ = atan2(Q,I)` mod 2π (sensible au signe)
- [ ] Compromis bande PLL/DLL : filtrage du bruit (bande étroite) vs suivi d'un oscillateur médiocre (bande large).

### 4. Navigation et éphémérides
- [x] Synchro bit (20 ms), synchro trame (préambule), parité : `nav_l1ca.m`, 6 satellites, 480/480 mots
      à parité juste, TOW vérifié (`3b_poursuite_maison/nav_maison.txt`).
- [ ] Chaque sous-trame = 30 s ; message complet 12,5 min, mais **éphémérides répétées** → ~5 min suffisent.

### 5. Position (PVT) et formats standard
- [ ] gnss-sdr : config `File_Signal_Source`, `item_type=ibyte`, `sampling_frequency=4000000`.
  - `Tracking_1C.early_late_space_chips=0.25`, `pll_bw_hz=30`, `dll_bw_hz=4`
- [ ] Obtenir une position, comparer avec notre chaîne.
- [ ] Produire du **RINEX** (voir session décembre) pour RTKLIB.

### 6. Théorie à maîtriser (pour le rapport)
- [ ] **SNR vs C/N0** (Shannon-Hartley : `Rbit/s < B·log2(1+SNR)`), `C/N0 = SNR·B` en dB.Hz.
- [ ] **Eb/N0** pour comparer des modulations.

## Livrables de la session
- [ ] Captures (4 MHz, ≥ 5 min) avec satellites et position.
- [ ] Résultats d'acquisition et de poursuite (Pocket SDR + notre code).
- [ ] Une position calculée (gnss-sdr ou notre chaîne).
- [ ] Notes pour le rapport (théorie SNR/C/N0, choix 4 MHz, Doppler large).

## Ce qu'on a déjà
- Acquisition maison validée : `software/signal_processing/matlab/` (`acquire_l1ca.m`, `demo_acquisition.m`).
- Chaîne C temps réel (STM32) : `stm32andmax2771/`.
- Confs carte : `software/configs/pocketsdr/`.

## Prochaine étape immédiate
Écrire `track_l1ca.m` (poursuite) en suivant la méthode du PDF : PLL `atan(Q/I)`, DLL early-late, fit parabolique.
