# Simulations LTspice de la carte GNSS (2 x MAX2771 + FX2LP)

Dossier : `ltspice_simu/`. Outil : LTspice XVII sous Wine (Ubuntu). Toutes les valeurs de composants viennent de
`hardware/sdr_board_max2771/kicad/pcb.kicad_sch` / `pcb.kicad_pcb` (aucun fichier KiCad modifie). Les modeles
manquants (LNA, ferrites, TCXO, quartz) sont des **hypotheses** listees ci-dessous.

## 0. Constat important : ecart schema / PCB sur l'entree RF CH1

`INTENT : schema KiCad = C1 et L1 ont leurs deux broches sur le meme net /rf (C1 court-circuite par L1) /
PCB = J1 -> C1 470 pF (serie) -> noeud avec C2 1.7 pF vers GND -> L1 5.6 nH serie -> U1 LNAIN_HI (pin 19) /
datasheet MAX2771 = 5.6 nH serie + 1.7 pF shunt, avec condensateur de liaison ("Both inputs require AC coupling").`
Les simulations utilisent le **PCB** (correct). Le schema devrait etre corrige (netlist/BOM incoherents avec le PCB).
Je n'ai pas modifie les fichiers KiCad.

## 1. Contenu du dossier

| Fichier | Role |
|---|---|
| `sim1_rf_ch1_L1.asc` | CH1 : adaptation RF L1 (S11, transmission) + fuite RF dans le bias-tee 5 V + impedance de la self de choc |
| `sim1b_bias_dc.asc` | tension DC reellement fournie a l'antenne active (CH1 et CH2), 0-100 mA |
| `sim2_rf_ch2_L2L5.asc` | idem CH2 : L2 1227.60, L5 1176.45, E5b 1207.14, B3I 1268.52 MHz |
| `sim3_pll_loop.asc` | PLL : gain de boucle, marge de phase, boucle fermee, impedance du filtre (L1/L2, ICP 0/1) |
| `sim4_tcxo_distribution.asc` | horloge 24 MHz sur XTAL de U1/U2 (C8/C12), J2 ouvert/50 ohm, resistance serie 22 ohm |
| `sim5_fx2_crystal.asc` | oscillateur de Pierce du FX2LP : tirage en frequence selon la charge |
| `*.log` | resultats des `.meas` (cree par LTspice) ; `resultats.txt` = version decodee |
| `gen_*.py`, `ltasc.py` | generateurs des `.asc` (python3, `python3 gen_rf.py`...) ; `check_netlist.py` verifie fils/etiquettes |
| `run_one.sh`, `run_all.sh`, `ouvrir.sh`, `parse_logs.py`, `summarize.py` | scripts de lancement / decodage |

Lire un `.log` : LTspice affiche **toute mesure AC en "dB"** : `(46.46dB,0deg)` veut dire valeur reelle = 10^(dB/20).
Pour RL, transmission et fuite, j'ai construit les expressions pour que le nombre affiche soit directement en dB
(ex. `rl = 1/mag(2V(J1)-1)` affiche RL en dB). Pour les ohms, degres ou Hz, utiliser `resultats.txt` ou `parse_logs.py`.

## 2. Hypotheses (toutes)

* **Impedance du LNA** (non donnee par Maxim) : modele Rin + Lin + Cin en serie. Cas "parfait" : conjuguee de l'impedance de sortie du
  reseau a f0 (L1 : Rin = 29.15 ohm, Cin = 3.28 pF ; L2 : Rin = 42.2 ohm, Cin = 2.78 pF) = adaptation parfaite supposee.
  Or le datasheet donne seulement RL = 10 dB (HB) / 8 dB (LB) typiques : j'ajoute donc des cas de sensibilite :
  *cas 3* = Rin/Lin/Cin ajustes par moindres carres sur les courbes RL du datasheet (p.10, toc03 et toc07, que j'ai numerisees a la main, +-1 dB ;
  ecart residuel 1.8 a 2.1 dB rms ; seul le module est connu, pas la phase, donc ce modele n'est pas unique) ;
  *cas 4* CH1 = Rin augmente (x1.92) pour RL = 10 dB a f0 ; *cas 4* CH2 = adaptation centree sur 1176.45 MHz.
* **Parasites** (cas >= 2) : ESL 0.4 nH (C1/C3), 0.3 nH (C2/C4), Q = 35 pour L1/L3 (R serie 1.58 / 1.85 ohm), self 68 nH : R serie 2 ohm + Cp 0.1 pF (SRF ~ 1.9 GHz),
  decouplage : 100 pF (ESL 0.4 nH, ESR 0.15), 0.1 uF (0.6 nH, 0.05), 10 uF (1 nH, 0.01). Valeurs typiques 0402/0603/0805, **non issues d'un datasheet de la carte**.
* **Ferrites FB1/FB2** (references inconnues) : 0.2 ohm DC + (900 ohm || 1.4 uH || 0.15 pF) ~ 600 ohm a 100 MHz ; self 68 nH : Rdc 1.6 ohm (sim 1b).
* **TCXO** : sinusoide ecretee +-0.4 V (0.8 Vpp a vide) derriere Rtc = 50 ohm (sensibilite 100 ohm) ; entree XTAL du MAX2771 = 3 pF || 10 kohm (sensibilite 6 pF || 2 kohm) ; J2 ouvert = 1 pF.
* **Quartz FX2** : C0 = 3 pF, Cm = 10 fF, Rm = 40 ohm, Lm = 4.40 mH (calcule pour 24.000000 MHz a CL = 12 pF) ; ampli inverseur gm = 5 mS, Ro = 2 kohm.
* **PLL** : ICP non present dans `elise_L1L2_12MHz.conf` -> valeur par defaut de `pocket_default.conf` : ICP = 0 (0.5 mA). Kvco 70 / 76 MHz/V (datasheet), N = 26257 (L1) / 20460 (L2), R = 400, fcomp = 60 kHz.

## 3. Resultats

### Sim 1 / Sim 2 : entree RF (RL et perte de transmission vers le LNA)
Cas : 1 = passifs ideaux + adaptation parfaite ; 2 = + parasites ; 3 = + Zin ajustee sur le datasheet ; 4 = sensibilite (voir ci-dessus).
Transmission = puissance dans Rin / puissance disponible de la source 50 ohm (donc mismatch + pertes des composants).

| CH1 (f0 = 1575.42) | cas 1 | cas 2 | cas 3 | cas 4 |
|---|---|---|---|---|
| RL @ L1 1575.42 MHz (dB) | 28.6 | 46.5 | 12.2 | 10.4 |
| RL @ B1 1561.10 | 27.9 | 38.2 | 11.9 | 10.5 |
| RL @ G1 1602.0 | 27.6 | 32.8 | 12.7 | 10.2 |
| Transmission @ L1 (dB) | -0.01 | -0.23 | -0.45 | -0.54 |
| Transmission @ B1 / G1 (dB) | -0.01 / -0.01 | -0.23 / -0.23 | -0.47 / -0.42 | -0.53 / -0.56 |

| CH2 (f0 = 1227.60) | cas 1 | cas 2 | cas 3 | cas 4 |
|---|---|---|---|---|
| RL @ L2 1227.60 (dB) | 26.5 | 27.7 | 13.7 | 21.7 |
| RL @ L5 1176.45 | 28.2 | 31.9 | 15.9 | 27.1 |
| RL @ E5b 1207.14 | 28.3 | 30.8 | 14.6 | 23.5 |
| RL @ B3I 1268.52 | 22.4 | 22.8 | 12.3 | 18.9 |
| Transmission L2 / L5 (dB) | -0.01 / -0.01 | -0.20 / -0.19 | -0.40 / -0.33 | -0.22 / -0.19 |
| Transmission E5b / B3I (dB) | -0.01 / -0.03 | -0.19 / -0.21 | -0.37 / -0.48 | -0.21 / -0.24 |

**Que faut-il en retenir ?**
* **Adaptation L2 :** dans tous les cas la difference de transmission entre 1227.6 et 1176.45 MHz est <= 0.07 dB (cas 3, le plus realiste) ;
  la perte totale vers le LNA reste entre 0.2 et 0.5 dB. **Le reseau 8.4 nH / 1.1 pF ne peut pas expliquer "quelques dB" de moins en L2 qu'en L5.**
  Pour info la courbe du datasheet (toc07) a son meilleur RL (-22 dB) vers 1.10 GHz, -17.5 dB a 1176, -14 dB a 1227 : soit 0.08 dB vs 0.18 dB de perte de desadaptation.
  Cause a chercher ailleurs : antenne/ligne (gain et diagramme a 1227), filtre/LNA externe, AGC, ou impedance du LNA tres differente de mon modele (a mesurer : S11 de J4 au VNA entre 1.1 et 1.3 GHz ; RL < 6 dB confirmerait un probleme de montage/soudure).
* **CH1 :** l'adaptation est correcte sur L1/B1/G1 (RL 10-12 dB si l'on suit le datasheet, perte de desadaptation ~0.4 dB). Le PCB (C1 serie) fonctionne ; la version "schema" (C1 court-circuite) supprimerait le blocage DC du LNA : a corriger dans KiCad.
* L'ESL du condensateur 470 pF (+4 ohm a 1.5 GHz) et le Q fini des selfs d'adaptation coutent ~0.2 dB.
* **Bias-tee :** fuite RF vers le noeud de decouplage 5 V = -58 a -62 dB (cas 2-3), la self de choc presente 2.0 kohm a 1575 MHz (0.9 kohm a 1227 MHz) ;
  la self de choc ne degrade pas la transmission (-0.23 dB cas 2, -0.25 dB meme avec Cp = 0.4 pF, SRF ~ 0.97 GHz). Resonance propre de la self 68 nH : SRF = 1/(2 pi sqrt(L Cp)) = 2.73 / 1.93 / 1.37 / 0.97 GHz pour Cp = 0.05/0.1/0.2/0.4 pF ;
  pic simule 339 kohm a 1.93 GHz (Cp = 0.1 pF). Si le vrai Cp est grand (SRF < 1.3 GHz), |Z| tombe vers 0.4-1 kohm : la fuite monte a -48 dB mais reste sans effet pratique.

### Sim 1b : alimentation de l'antenne (VBUS 4.75 / 5.00 / 5.25 V)
| Courant antenne | 0 mA | 10 mA | 20 mA | 50 mA |
|---|---|---|---|---|
| Tension a l'antenne (VBUS = 5.00 V) | 5.000 V | 4.982 V | 4.964 V | 4.910 V |
| idem VBUS = 4.75 V | 4.750 | 4.732 | 4.714 | 4.660 |

Chute a 20 mA : 36 mV (ferrite 0.2 ohm + self 1.6 ohm), dissipation 0.64 mW dans la self. Aucun probleme pour une antenne active 3-5 V.
Attention : la protection de VBUS (fusible/limiteur) et un court-circuit d'antenne ne sont pas simules.

### Sim 3 : boucle PLL (fcomp = 60 kHz)
`G(s) = Icp*Kvco/N * Z(s)/s`, `Z(s) = (1+sR1C6)/(s(C6+C7)(1+sR1 C6C7/(C6+C7)))` (zero 14.1 kHz, pole 721 kHz). Le bloc Laplace donne exactement les memes valeurs que le circuit.

| Cas | Bande passante (gain unite) | Marge de phase | Pic boucle fermee | f(-3 dB) |
|---|---|---|---|---|
| L1, ICP = 0 (0.5 mA) | 7.0 kHz | 25.8 deg | 7.7 dB | 10.8 kHz |
| L1, ICP = 1 (1 mA) | 10.5 kHz | 35.7 deg | 5.5 dB | 15.8 kHz |
| L2, ICP = 0 | 8.5 kHz | 30.2 deg | 6.6 dB | 12.9 kHz |
| L2, ICP = 1 | 12.9 kHz | 41.3 deg | 4.6 dB | 19.3 kHz |
| Reference datasheet (L1, fcomp = 1.023 MHz, N = 1540, ICP = 0) | 54.8 kHz | 71.2 deg | 1.4 dB | 71.8 kHz |
| Proposition C6 = 4.7 nF, L1 ICP = 0 | 3.7 kHz | 58.4 deg | 2.7 dB | 5.2 kHz |
| Proposition C6 = 4.7 nF, L2 ICP = 0 | 4.9 kHz | 64.7 deg | 2.1 dB | 6.5 kHz |

Impedance du filtre (C7 || R1+C6) : 208.6 kohm a 1 kHz, 20.8 kohm a 14.1 kHz, 14.7 kohm a 100 kHz, 8.6 kohm a 1 MHz.

**Lecture :** le cas de reference du datasheet (56 kHz annonces) donne 54.8 kHz : le modele est valide. Mais C7/R1/C6 (15 pF, 15 k, 750 pF) sont calcules
pour fcomp = 1.023 MHz ; avec fcomp = 60 kHz et N = 26257 le gain de boucle est ~17 fois plus faible, la bande passante tombe a 7 kHz **sous le zero du filtre (14 kHz)**, donc la
marge de phase n'est que de 26-41 deg : boucle sous-amortie (pic 5-8 dB, accrochage plus lent, bruit de phase amplifie vers 10 kHz). Elle accroche quand meme (stable).
Une valeur C6 = 4.7 nF (avec R1 = 15 k, C7 = 15 pF inchanges) donnerait 58-65 deg. Les conf utilisent ICP = 0 ; passer ICP = 1 (+6 dB de gain) aide un peu (36-41 deg).
Ceci est une proposition a valider en mesure (bruit de phase, temps d'accrochage), pas une certitude.

### Sim 4 : horloge TCXO 24 MHz (Vpp aux broches XTAL ; critere datasheet : >= 0.5 Vpp)
| Cas | J2 | Rserie | Rtc | Vpp XTAL1 = XTAL2 | >= 0.5 V ? |
|---|---|---|---|---|---|
| 1 | ouvert | 0 | 50 | 0.792 V | oui |
| 2 | 50 ohm | 0 | 50 | 0.398 V | **non** |
| 3 | ouvert | 22 ohm | 50 | 0.788 V | oui |
| 4 | 50 ohm | 22 ohm | 50 | 0.326 V | **non** |
| 5 / 6 | ouvert / 50 ohm | 0 | 100 | 0.784 / 0.265 V | oui / non |
| 7 / 8 | ouvert / 50 ohm | 22 ohm | 100 | 0.781 / 0.231 V | oui / non |
| 9 / 10 | ouvert, XTAL 6 pF || 2 kohm | 0 / 22 | 50 | 0.761 / 0.746 V | oui |

* Les deux entrees XTAL recoivent le meme niveau (symetrie) ; C8/C12 (10 nF -> 0.66 ohm a 24 MHz) n'attenuent pas.
* Resistance serie 22 ohm : perte de 0.5-1 % seulement (J2 ouvert) : sans effet sur le niveau ; elle ne sert qu'a filtrer les harmoniques.
* **Brancher un instrument 50 ohm sur J2 divise le niveau par 2 a 3 et passe sous 0.5 Vpp** (sous l'hypothese Rtc >= 50 ohm). A faire avec une sonde 10x / 1 Mohm ou un tampon.
* Le resultat depend de l'impedance de sortie reelle du TCXO (a lire dans son datasheet : non fourni ici pour la reference exacte).

### Sim 5 : quartz 24 MHz du FX2LP
Charge effective CL = (12 pF + Cp)/2, Cp = capacite parasite par broche. Frequence d'oscillation (boucle de Pierce) :

| Cp | CL | f (MHz) | ecart simule | tirage analytique (sans ampli) | |T| demarrage |
|---|---|---|---|---|---|
| 0 pF | 6 pF | 24.00560 | +232 ppm | +222 ppm | 6.1 |
| 2 pF | 7 pF | 24.00420 | +175 ppm | +167 | 5.6 |
| 3 pF | 7.5 pF | 24.00360 | +151 ppm | +143 | 5.4 |
| 6 pF (= 3 pF "de Cstray" au sens CL = 6 + Cstray) | 9 pF | 24.00220 | +90 ppm | +83 | 4.8 |
| 10 pF (5 pF) | 11 pF | 24.00070 | +29 ppm | +24 | 4.1 |
| 12 pF | 12 pF | 24.00010 | +5 ppm | 0 (calibrage) | 3.7 |

Le quartz est donc trop haut en frequence de +30 a +230 ppm selon la parasite : c'est normal et sans importance pour l'USB (tolerance ~ +-2500 ppm).
**Coherence avec la mesure :** `tools/gen_elise_confs.py` indique que le quartz du FX2 tourne a 24.007949 MHz (+331 ppm, deduit des raies parasites).
C'est plus que mon modele meme avec 0 pF parasite (+232 ppm) : cela suggere un Cm plus grand (~14 fF) et/ou CL reel plus faible que 6 pF ; Cm n'est pas connu.
Les raies 1224.405 MHz (51 x FX2) dependent de cette frequence ; pas d'effet sur le TCXO.

## 4. Comment utiliser les fichiers de simulation (debutant, Ubuntu)

### 4.1 Ouvrir un schema
Dans un terminal :
```bash
cd /home/amine/Desktop/gnss_receiver_max2771/ltspice_simu
./ouvrir.sh sim2_rf_ch2_L2L5.asc        # sans argument : sim1
```
`ouvrir.sh` execute simplement :
`wine "$HOME/.wine/drive_c/Program Files/LTC/LTspiceXVII/XVIIx86.exe" /chemin/complet/sim2_rf_ch2_L2L5.asc`.
Alias optionnel : `echo "alias ltspice='/home/amine/Desktop/gnss_receiver_max2771/ltspice_simu/ouvrir.sh'" >> ~/.bashrc` puis `ltspice sim3_pll_loop.asc`.
(Dans LTspice, `File > Open` voit les disques Wine ; le dossier est dans `Z:\home\amine\Desktop\...`.)

### 4.2 Lancer la simulation et tracer
1. Cliquer sur le bonhomme qui court (**Run**) ou `Alt+R` (ou `Simulate > Run`). Les directives (`.step`, `.ac`, `.meas`...) sont les lignes de texte en bas du schema ; pour une analyse "case" pas a pas, LTspice calcule les 7 cas (`.step param case`).
2. Une fenetre vide de courbes s'ouvre. **Sonde de tension :** cliquer sur un fil du schema (le pointeur devient une sonde rouge) -> la courbe s'affiche. **Courant :** cliquer sur le corps d'un composant (pointeur = pince de courant).
3. **Courbes calculees :** clic droit dans la fenetre -> `Add Trace...` -> ecrire une expression, ex. `-20*log10(mag(2*V(j1)-1))` (= RL).
4. **Curseur :** clic gauche sur le nom d'une courbe (en haut de la fenetre) -> un curseur apparait avec frequence et valeur ; clic droit sur le nom -> deuxieme curseur ; la fenetre `Cursor` donne la difference. Pour les `.step`, `Plot Settings > Visible Traces` ou clic sur le nom pour choisir un cas.
5. **Resultats `.meas` :** menu `View > SPICE Error Log` (ou `Ctrl+L`) : le texte contient les `Measurement: ...` (c'est le meme contenu que le fichier `.log`). Rappel : valeurs AC affichees en dB (voir §1).
6. **Changer une valeur :** clic droit sur le composant (ou sur son texte de valeur) -> modifier -> OK, puis `Run` de nouveau. Pour un parametre (`{Rin}`, `{cpch}`...), modifier la ligne `.param ...` : clic droit sur la directive. Pour ne simuler qu'un cas, remplacer `.step param case 1 7 1` par `.param case=3` (retirer le `.step`).

### 4.3 Par simulation : quoi tracer en premier, quoi regarder
| Sim | Tracer | A regarder |
|---|---|---|
| 1 / 2 | `-20*log10(mag(2*V(j1)-1))` (RL ; `j4` pour la sim 2), puis `V(vb)/V(j1)` en dB (fuite), `V(zl)` (Z de la self) | RL a 1575.42 (sim 1) ou 1227.6 / 1176.45 MHz (sim 2) ; la transmission `tg_*` est dans le Error Log ; choisir un cas via `.step` |
| 1b | `V(antch1)` en fonction de `I(I1)` | tension a 20 mA : ~4.96 V |
| 3 | `V(phi)` (gain boucle ouverte, dB + phase) ; `V(phic)` (boucle fermee) ; `V(zlf)` | passage a 0 dB = bande passante ; marge = 180 deg + phase ; pic de `V(phic)` |
| 4 | `V(xtal1)`, `V(xtal2)`, `V(pllclk)` en temps (fin de simulation) | amplitude crete-a-crete >= 0.5 V ; comparer les cas |
| 5 | `V(xf)` : module et phase | frequence ou la phase passe par 0 deg = frequence d'oscillation ; module > 1 = demarrage |

### 4.4 Tout lancer en ligne de commande
```bash
cd /home/amine/Desktop/gnss_receiver_max2771/ltspice_simu
./run_all.sh            # ~1 min ; ecrit sim*.log et resultats.txt
./run_one.sh sim3_pll_loop.asc     # une seule simulation
```
`run_one.sh` fait : `wine .../XVIIx86.exe -netlist sim.asc` (cree `sim.net`) puis `wine .../XVIIx86.exe -b sim.net` (cree `sim.log` et `sim.raw`).
(Le `-b` direct sur `.asc` marchait au debut puis s'est bloque sous Wine ; la methode en deux temps est fiable.) Les `.log` contiennent les `Measurement:`.
Les `.raw` (waveforms, jusqu'a 70 Mo) sont recrees a chaque lancement. Regenerer les schemas : `python3 gen_rf.py; python3 gen_bias.py; python3 gen_pll.py; python3 gen_tcxo_fx2.py` (verification des connexions integree).

## 5. Limites
Je n'ai pas verifie visuellement les `.asc` dans l'interface graphique (batch uniquement) : la connectivite est verifiee par la netlist exportee de LTspice, mais le placement des textes peut necessiter un petit deplacement a la souris.
Les modeles de LNA/TCXO/quartz sont des hypotheses ; les mesures sur la carte (VNA, oscilloscope sonde 10x, analyseur de spectre) restent la reference.
