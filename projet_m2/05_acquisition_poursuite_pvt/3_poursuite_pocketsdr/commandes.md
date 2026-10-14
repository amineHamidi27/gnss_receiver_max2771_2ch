# Étape 3 — Poursuite avec Pocket SDR (diapo 4, et compromis PLL de la diapo 7)

**But** : une fois les satellites identifiés (étape 2), suivre en continu leur fréquence (PLL/FLL) et leur
retard de code (DLL), décoder le message de navigation (éphémérides), puis calculer la position.

## Commandes (depuis la racine du dépôt)

```bash
F=data/cours5/ch2_L1_12MHz_90s.bin
E=projet_m2/05_acquisition_poursuite_pvt/3_poursuite_pocketsdr

# 1) Outil du prof (diapo 4) : pocket_trk.py, différences -f 12 et -IQ
cd third_party/PocketSDR-master/PocketSDR/python
python3 pocket_trk.py -f 12 -IQ -sig L1CA -prn 1-32 -log $E/pocket_trk.log $F > $E/pocket_trk_console.txt
cd -

# 2) Même poursuite en C (pocket_trk, plus rapide, décode le message et sort la position en NMEA)
T=third_party/PocketSDR-master/PocketSDR/bin/pocket_trk
$T -fmt INT8X2 -f 12 -sig L1CA -prn 1-32 -log $E/pocket_trk_c.log -nmea $E/pocket_trk_c.nmea $F                  # PLL 5 Hz
$T -fmt INT8X2 -f 12 -sig L1CA -prn 1-32 -opt $E/codes/pll10.opt -log $E/pocket_trk_c_pll10.log -nmea $E/pocket_trk_c_pll10.nmea $F
$T -fmt INT8X2 -f 12 -sig L1CA -prn 1-32 -opt $E/codes/pll20.opt -log $E/pocket_trk_c_pll20.log -nmea $E/pocket_trk_c_pll20.nmea $F
# idem avec codes/pll25.opt et codes/pll30.opt (fichiers *_pll25.*, *_pll30.*)

# 3) Figures
cd $E && python3 codes/fig_poursuite.py      # cn0_selon_pll.png, positions_pll20.png
```

## Modification `MAX_DOP` / `DOP_STEP` du prof : pas nécessaire ici
Le prof passe `MAX_DOP` à 29500 Hz dans `PocketSDR/src/sdr_ch.c` car la plage Doppler par défaut ne
couvrait pas ses satellites. Chez nous `MAX_DOP = 5000 Hz` suffit : nos 8 satellites sont entre −3096 et
+3631 Hz (étape 2). Pocket SDR n'a donc pas été modifié.

## Résultats (capture du 2026-10-11, 90 s, CH2, 12 MHz, 8 satellites GPS)

**`pocket_trk.py` (outil du prof)** : 8 satellites accrochés pendant 89,9 s sans décrochage (PRN 10, 12,
13, 15, 23, 24, 25, 32 ; C/N0 35,8 à 43,8 dB-Hz). Cette version ne décode pas le message (`#NAV` = 0,
synchro bit `B` mais pas de synchro trame `F`) : pas de position. Durée : 2 min 39 s.

**`pocket_trk` (C), effet de la bande de la PLL** ([figure C/N0](cn0_selon_pll.png)) :

| PLL | Décrochages en 90 s | Positions | 1re position |
|---|---|---|---|
| 5 Hz (défaut Pocket SDR) | 45 | 0 | — |
| 10 Hz (`codes/pll10.opt`) | 18 | 9 | 14:53:30 GPST |
| **20 Hz** (`codes/pll20.opt`) | **0** | **38** | **14:53:01 GPST** (34 s après le début) |
| 25 Hz (`codes/pll25.opt`) | 0 | 50 | 14:52:49 GPST (22 s après le début) |
| 30 Hz (`codes/pll30.opt`, valeur du prof dans gnss-sdr) | 1 | 50 | 14:52:49 GPST |

**Effet d'une PLL plus large (25, 30 Hz)** : sur les 38 secondes communes, la précision est **identique**
(dispersion 2D 3,6 m, hauteur 7,7 m, 6 satellites dans la solution). 25 et 30 Hz donnent **12 positions de plus,
plus tôt** (la poursuite se stabilise plus vite après l'accrochage, la synchro des sous-trames arrive avant) ;
ces premières positions sont plus bruitées (dispersion 6,2 m sur l'ensemble des 50). À 30 Hz apparaît
**1 décrochage** : la gigue thermique de phase augmente avec la bande, σφ ≈ (180/π)·√(B/(C/N0)·(1 + 1/(2T·C/N0)))
(T = 1 ms) : 2,6° → 3,2° à 40 dB-Hz (sans effet), mais 9,9° → 12,2° à 30 dB-Hz, proche du seuil de
décrochage (~15°) : une bande trop large pénalise les satellites faibles.
Choix retenu : **20–25 Hz** (assez large pour notre TCXO, assez étroit pour les signaux faibles).

- Les décrochages à 5 Hz ont lieu **à fort C/N0** (ex. PRN 10 perdu à 42,6 dB-Hz) avec un indicateur de
  verrouillage de phase ≈ 0 : c'est la **PLL qui perd la phase**, pas un signal trop faible. C'est le
  compromis de la diapo 7 : bande étroite = moins de bruit, mais ne suit pas un oscillateur médiocre (notre
  TCXO 24 MHz bouge de quelques Hz à L1 ; voir `experiments/261010_tcxo_test`). À 20 Hz tout tient.
- À 5 Hz, chaque satellite décode quand même 3–4 sous-trames (`#NAV`), mais les pertes empêchent d'avoir
  4 satellites synchronisés en même temps : pas de position.
- Première position 34 s après le début : cohérent avec le calcul de l'étape 1 (sous-trames 1–3 en ≤ 48 s).
- [Positions PLL 20 Hz](positions_pll20.png) : **dispersion horizontale 3,6 m rms**, hauteur 7,7 m d'écart-type
  (L1 C/A seul, 8 satellites, sans correction différentielle). Coordonnées absolues volontairement non affichées.
- À noter : à 20 Hz, toutes les courbes s'interrompent ensemble ~2 s vers t ≈ 39 s sans décrochage
  signalé (lignes `$CH` absentes du journal) : à vérifier (trou dans la capture ou dans l'écriture du journal).

## Fichiers
- Journaux : `pocket_trk.log` (Python), `pocket_trk_c*.log` (C, lignes `$CH` = état de chaque canal chaque seconde,
  `$LOG … SIGNAL FOUND/LOST`), sorties console `*_console.txt`, positions `pocket_trk_c*.nmea`.
- `codes/pll10.opt`, `pll20.opt`, `pll25.opt`, `pll30.opt` : bandes des boucles (PLL, FLL large/étroite, DLL).
- `codes/fig_poursuite.py` : figures de cette étape.
