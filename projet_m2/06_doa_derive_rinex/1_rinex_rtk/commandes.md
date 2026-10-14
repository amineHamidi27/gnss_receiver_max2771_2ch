# Cours 6, RINEX et RTK en post-traitement (capture du 2026-10-12, 245 s, CH1 L1)

Toutes les sorties vont dans `data/acq_261012/rtk/` (hors Git : elles contiennent des coordonnées absolues).

## 1. RINEX de notre récepteur (Pocket SDR, GPS + Galileo)

```bash
cd ~/Desktop/gnss_receiver_max2771
F=data/acq_261012/ch1_L1_12MHz_245s.bin; O=data/acq_261012/rtk; P=third_party/PocketSDR-master/PocketSDR/bin
$P/pocket_trk -fmt INT8X2 -f 12 -sig L1CA -prn 1-32 -sig E1B -prn 1-36 \
  -opt projet_m2/05_acquisition_poursuite_pvt/3_poursuite_pocketsdr/codes/pll20_el5.opt \
  -log $O/pocket_gps_gal.log -rtcm $O/rover.rtcm3 $F
cd $O && ../../../$P/convbin -r rtcm3 -tr 2026/10/12 16:11:00 -v 3.04 -o rover.obs -n rover.nav rover.rtcm3
```
Résultat : 228 époques (1 s), C1C/L1C/D1C/S1C (GPS) et C1B/L1B/D1B/S1B (Galileo), 13 éphémérides.

## 2. Base : station permanente IGN (RGP) la plus proche

Coordonnées des stations : `https://rgpdata.ign.fr/pub/products/coordinates/weekly_rapid/2026/284/IGS14_262847.CRD`.
La plus proche est **BSCN** (0,4 km). Données à 1 s, RINEX 3 compressé Hatanaka, par tranches de 15 min :

```bash
U=https://rgpdata.ign.fr/pub/data_v3/2026/285/data_1
for h in 1600 1615; do for t in 01S_MO.crx GN.rnx EN.rnx; do curl -O $U/BSCN00FRA_R_2026285${h}_15M_$t.gz; done; done
gunzip -k *.gz
crx2rnx -f BSCN00FRA_R_20262851600_15M_01S_MO.crx   # RNXCMP 4.2.0 (GSI), compilé depuis la source
crx2rnx -f BSCN00FRA_R_20262851615_15M_01S_MO.crx
```

## 3. RTK (RTKLIB 2.4.3, `sudo apt install rtklib`)

```bash
B="X Y Z de BSCN (fichier CRD ci-dessus)"
rnx2rtkp -p 3 -m 5 -f 1 -sys G,E -h -e -r $B -o rtk_p3.pos rover.obs BSCN*_01S_MO.rnx rover.nav BSCN*_GN.rnx BSCN*_EN.rnx   # statique
rnx2rtkp -p 2 -m 5 -f 1 -sys G,E -h -e -r $B -o rtk_p2.pos rover.obs BSCN*_01S_MO.rnx rover.nav BSCN*_GN.rnx BSCN*_EN.rnx   # cinématique
```

## Résultats

- 222 solutions, toutes **float** (Q=2), aucune fix : ratio maximal 2,3 (seuil 3). Une seule fréquence, 4 min.
- 10 à 11 satellites par époque (GPS + Galileo).
- Statique : écart à la solution finale 2,7 m après 30 s, 1,2 m après 120 s, **0,5 m après 180 s**.
- Cinématique : dispersion 2,1 m 2D.
- Avec une base à 400 m, l'ionosphère et la troposphère s'annulent presque entièrement : la position RTK statique
  sert de référence pour nos autres solutions (`5b_position_maison/codes/pvt_maison.py --compare`).

| Solution (moyenne) | écart à la RTK, 2D | haut |
|---|---|---|
| Pocket SDR (GPS, masque 5°) | 1,1 m | −1,6 m |
| Notre calcul, Hatch + Klobuchar par défaut | 7,3 m | +9,1 m |
| Notre calcul, Hatch + L1/L2 sans ionosphère | **2,4 m** | +3,9 m |
| Notre calcul, Hatch + Klobuchar + hauteur RTK imposée | **1,7 m** | 0 |

## 4. RTK L1 + L2 (les deux voies dans un seul passage de Pocket SDR)

Pocket SDR ne lit qu'un fichier : `codes/to_raw8.py` recombine les deux captures INT8X2 en RAW8 (format 2 voies de
Pocket SDR : CH1 dans les bits 0-3, CH2 dans les bits 4-7) et l'écrit dans un tube nommé, sans fichier de 2,9 Go.
Une seule horloge de récepteur pour L1 et L2, ce qu'exige la RTK.

```bash
cd ~/Desktop/gnss_receiver_max2771; D=data/acq_261012; S=/tmp/raw8.fifo; mkfifo $S
python3 projet_m2/06_doa_derive_rinex/1_rinex_rtk/codes/to_raw8.py $D/ch1_L1_12MHz_245s.bin $D/ch2_L2_12MHz_245s.bin $S &
third_party/PocketSDR-master/PocketSDR/bin/pocket_trk -fmt RAW8 -f 12 -fo 1575.42,1227.6 \
  -sig L1CA -prn 1-32 -sig E1B -prn 1-36 -sig L2CM -prn 1-32 \
  -opt projet_m2/05_acquisition_poursuite_pvt/3_poursuite_pocketsdr/codes/pll10_el5.opt \
  -log $D/rtk/pocket_l1l2.log -rtcm $D/rtk/rover_l1l2.rtcm3 $S; rm $S
cd $D/rtk && ../../../third_party/PocketSDR-master/PocketSDR/bin/convbin -r rtcm3 -tr 2026/10/12 16:11:00 -v 3.04 \
  -o rover_l1l2.obs -n rover_l1l2.nav rover_l1l2.rtcm3
rnx2rtkp -p 3 -m 5 -f 2 -sys G,E -h -e -r $B -o rtk_l1l2_p3_f2.pos rover_l1l2.obs BSCN*_01S_MO.rnx rover_l1l2.nav BSCN*_GN.rnx BSCN*_EN.rnx
```

- **PLL à 10 Hz obligatoire** : L2CM intègre 20 ms, et Bn x T <= 0,25 impose Bn <= 12 Hz. Avec 20 Hz (Bn x T = 0,4),
  Pocket SDR perdait L2CM au bout de 2 à 3 s, à chaque tentative. À 10 Hz : 8 satellites L2CM suivis de 52 à 245 s
  (30 à 40 dB-Hz), un seul décrochage.
- RINEX : GPS C1C L1C + **C2S L2S** (L2CM), Galileo C1B L1B. La base BSCN n'a que L2 P(Y) (C2W L2W) ; RTKLIB
  fait la double différence L2S/L2W (le décalage de 1/4 de cycle est le même pour tous les satellites et s'annule).
- **Toujours pas de fix** : 198 solutions float, une seule époque fixée en cinématique (ratio 7,3). En statique, la
  solution L1 + L2 converge au même point que la solution L1 seule, à 0,5 m près (0,05 m d'écart à sa propre valeur
  finale après 180 s). Dispersion cinématique : 2,7 m (L1 + L2) contre 3,2 m (L1 seul, même passage).
- Ce qui manque pour fixer : plus de temps (4 min ici), du L2 sur Galileo (E5 non enregistré), et un ciel plus ouvert.
