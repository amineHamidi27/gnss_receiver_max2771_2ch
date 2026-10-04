# Quand l'horloge fait décrocher la PLL : diagnostic d'un TCXO instable dans un récepteur GNSS SDR à deux MAX2771

*Mohamed Amine Hamidi Touati — brouillon du 3 octobre 2026*

## Résumé

Avec l'antenne dehors, ma carte reçoit le GPS à 48,9 dB-Hz, et pourtant elle perd chaque satellite au bout de 2 à 3 secondes. Le logiciel (Pocket SDR 0.20) déclare la perte parce que l'indicateur de verrouillage de phase (PLI) tombe vers 0. Deux mesures simples, faites sur les échantillons bruts, localisent la cause. Les fluctuations de phase porteuse de trois satellites sont identiques (corrélation +1,000 entre G05 et G15) : elles viennent du récepteur. Une harmonique du quartz de référence, vue par le même LO, reste stable à 8° près : la PLL du MAX2771 suit fidèlement sa référence, c'est donc la référence 24 MHz elle-même qui dérive, de ±15 à 20 Hz ramenés à L1 en une seconde environ. La dérive augmente quand la carte est exposée à l'air extérieur (×8). En élargissant la boucle de poursuite de 5 à 20 Hz, on passe de 0 à 95 positions, avec une dispersion de 2,8 à 7,2 m.

## 1. Le symptôme

La carte est un récepteur à deux canaux : deux MAX2771 (U1, U2) et un CY7C68013A (FX2LP) en USB 2.0. Le brochage FX2LP ↔ MAX2771 reprend celui de Pocket SDR v2.3 [1], ce qui permet d'utiliser le logiciel de T. Takasu sans modification. Chaque MAX2771 a sa propre entrée antenne (J1, J4). Les deux puces partagent un TCXO 24 MHz, qui sert de référence aux deux PLL et, via la sortie CLKOUT de U1, d'horloge d'échantillonnage.

Le 3 octobre, antenne active L1/L2 dehors, `pocket_trk` donne ceci :

```
$LOG,2.856,L1CA,5,SIGNAL FOUND (48.9,-2104.1,0.1830833)
$LOG,5.856,L1CA,5,SIGNAL LOST (48.0,-0.01)
$LOG,9.497,L1CA,15,SIGNAL FOUND (47.9,2944.3,0.9193750)
$LOG,11.497,L1CA,15,SIGNAL LOST (47.2,0.14)
```

Le satellite G05 est perdu à 48,0 dB-Hz. Le second nombre entre parenthèses est le PLI, défini comme (I²−Q²)/(I²+Q²) sur le corrélateur prompt. Une boucle verrouillée en phase donne un PLI proche de 1 ; ici il vaut −0,01. Depuis juin 2026, Pocket SDR déclare un signal perdu quand le PLI reste sous 0,25 pendant quatre fenêtres de 0,5 s [2]. Sur 200 secondes, aucune position n'est calculée.

La version d'avril 2025 de Pocket SDR, qui ne regardait que le C/N0, garde les 14 satellites sans les perdre. Elle ne donne pas de position non plus : les bits de navigation arrivent faux (11 `GAL I/NAV FRAME ERROR`, aucune éphéméride complète). Le code est poursuivi, la phase porteuse ne l'est pas.

Cette même carte avait calculé 132 positions le 29 septembre. Quelque chose a changé, et la question est de savoir quoi.

## 2. Première mesure : la phase porteuse en boucle ouverte

Plutôt que d'interpréter les sorties d'une PLL qui décroche, j'ai mesuré la phase sans PLL. Le script `phase_check.py` lit 4 s d'échantillons I/Q (24 MS/s, 2 bits), fait une acquisition FFT locale, puis corrèle le code C/A toutes les millisecondes à Doppler fixe. Pour éliminer les bits de navigation (50 bit/s), il élève le corrélateur prompt au carré : la phase 2φ ne voit plus les inversions de signe. On retire ensuite une trajectoire lisse (polynôme d'ordre 3) et on regarde le résidu.

Sur G05, à 47 dB-Hz, le rapport signal sur bruit du prompt est de 18 dB par milliseconde, et il n'y a aucun saut de phase supérieur à 60° d'une milliseconde à l'autre. La phase est donc propre à court terme. Elle dérive pourtant de ±1000° sur des durées d'environ une seconde, soit une fréquence qui varie de ±15 à 20 Hz à L1 (figure `phase_G05.png`).

Un satellite GPS ne fait pas ça : son Doppler varie de l'ordre de 1 Hz/s, et régulièrement. Pour savoir si la dérive vient du ciel ou de la carte, il suffit de comparer plusieurs satellites :

| Paire | Corrélation des résidus de phase |
|---|---|
| G05 / G15 | +1,000 |
| G05 / G24 | +0,96 |

G05 et G15 ont des Doppler de signes opposés (−2414 Hz et +2706 Hz) et viennent de directions différentes. Leurs fluctuations sont pourtant identiques. Après différence entre satellites, il ne reste que 7,7° rms. La fluctuation est un mode commun : elle est dans le récepteur.

Cela exclut aussi deux autres explications. Des pertes d'échantillons USB produiraient des sauts de phase proportionnels au Doppler de chaque satellite, donc de signes opposés pour G05 et G15. Un mouvement de l'antenne se projetterait différemment sur chaque ligne de visée, et il faudrait ±57 cm d'amplitude par seconde.

## 3. Deuxième mesure : le TCXO ou la PLL du MAX2771 ?

Un mode commun dans le récepteur peut avoir deux origines : le TCXO 24 MHz, ou la PLL interne qui en dérive le LO à 1575 MHz (par exemple un VCO mal asservi). Les données GNSS ne permettent pas de les séparer, puisque les deux se retrouvent dans la phase porteuse.

La carte fournit elle-même un signal de test. Le 24 MHz rayonne des harmoniques, et la 66e (1584 MHz) tombe dans la bande L1. J'ai placé le LO de CH1 à 1582,8 MHz pour que cette raie apparaisse à 1,2 MHz du centre, puis j'ai suivi sa phase toutes les millisecondes.

Si le TCXO dérive, la raie (66 × f_TCXO) et le LO (≈ 65,95 × f_TCXO) bougent ensemble, et la raie reste immobile dans le spectre. Si c'est la PLL ou le VCO du MAX2771 qui dérive seul, la raie bouge de ±15 Hz comme les satellites.

| Mode de la PLL du MAX2771 | Phase résiduelle de la raie | Écart de fréquence (95 %) |
|---|---|---|
| Entière, RDIV = 400 (comparaison 60 kHz) | 7,7° | ±0,97 Hz |
| Entière, RDIV = 20 (comparaison 1,2 MHz) | 8,0° | ±0,89 Hz |
| Fractionnaire, RDIV = 1 (comparaison 24 MHz) | 8,7° | ±0,96 Hz |

La raie est stable à 8° près dans les trois modes (figure `test_harmonique_tcxo.png`). La PLL du MAX2771 suit donc fidèlement sa référence, quel que soit le réglage. Puisque le LO copie le 24 MHz et que les satellites voient ±1000°, la dérive vient du 24 MHz lui-même.

Deux essais confirment que ni le réglage ni le second canal ne sont en cause. À 8 MHz, I seul, PLL fractionnaire, la phase résiduelle reste à 483° et Pocket SDR perd 52 satellites sur 52 acquis. En éteignant complètement U2 (`CHIPEN=0`), la phase résiduelle de CH1 ne baisse pas (2360° contre 1909° avec U2 allumé, mesures faites l'une après l'autre).

## 4. L'environnement compte

La même mesure de phase sur G15 ou G23, à différents moments de la journée :

| Conditions | Phase résiduelle |
|---|---|
| Carte et antenne à l'intérieur | 220–250° |
| Carte dehors depuis environ 10 min | 480–600° |
| Carte dehors depuis environ 45 min | 1900–2400° |
| Carte dehors, à l'abri dans une boîte | 269° |

Exposée à l'air extérieur, la référence devient jusqu'à huit fois plus instable ; à l'abri, elle revient au niveau mesuré à l'intérieur. Le TCXO réagit aux variations de température. Le jour même, la zone située à 2 cm du TCXO a été retravaillée plusieurs fois au fer et à l'air chaud. Je ne peux pas dire si cela a dégradé sa compensation thermique.

Une carte de référence (même conception dérivée de Pocket SDR, autre exemplaire), mesurée le même jour avec la même antenne, donne 75 à 83°. Elle perd aussi des satellites avec la boucle à 5 Hz, mais plus tard (8,5 s pour G23 à 45 dB-Hz, 29 s pour E04). D'après la documentation de cette carte [3], sa référence peut être le quartz de la carte FX2LP plutôt qu'un TCXO, ce que je n'ai pas vérifié.

## 5. Contournement : élargir la boucle

Pocket SDR permet de régler les bandes passantes de ses boucles. Sur une capture de 10 s faite dehors, rejouée hors ligne avec neuf satellites :

| Bande de la PLL | Pertes en 10 s | Messages de navigation décodés |
|---|---|---|
| 5 Hz (défaut en ligne de commande) | 7 | 0 |
| 10 Hz | 10 | 0 |
| 15 Hz | 8 | 0 |
| 20 Hz | 0 | 3 |
| 30 Hz | 0 | 1 |

En direct, avec la PLL à 20 Hz (FLL 20/10 Hz, DLL 0,5 Hz) :

| Session | Durée de poursuite | Positions | Dispersion horizontale |
|---|---|---|---|
| CH1, L1, 6 min | 100–190 s par satellite | 24 | 2,8 m rms |
| CH2 en L1 (via son LNA bande basse), 3,3 min | 120–195 s | 95 (premier fix à 93 s) | 7,2 m rms |

Une boucle plus large suit la dérive, mais laisse passer plus de bruit thermique dans l'estimation de phase. Il reste quelques erreurs de parité sur les messages GPS, qui n'ont pas de code correcteur. Le contournement marche ; la vraie correction est une meilleure référence.

Un détail pratique explique peut-être le succès du 29 septembre : l'interface graphique de Pocket SDR règle la PLL à 10 Hz par défaut, la ligne de commande à 5 Hz. Avec l'interface et une configuration de Tomo à fréquence intermédiaire basse (LO à 1568 MHz), la carte a obtenu un fix en 94 s le 3 octobre.

## 6. Limites de ce travail

- Une seule journée, un seul exemplaire de TCXO, dont je ne connais pas encore la référence exacte.
- La « phase résiduelle » est le résidu d'un polynôme d'ordre 3 sur 4 s. Elle dépend de la fenêtre et ne remplace pas une variance d'Allan.
- La température n'a pas été mesurée, seulement les conditions (intérieur, dehors, à l'abri).
- La comparaison avec la carte de référence est limitée : deux satellites seulement étaient assez forts, et son oscillateur n'est pas identifié.

## 7. Ce qu'il faudrait pour un article publiable

1. **Identifier le TCXO monté** et comparer avec un Epson TG2520SMN, le modèle de la nomenclature Pocket SDR [4], sur la même carte.
2. **Contrôler la température** (enceinte, ou au minimum un thermocouple collé sur le TCXO) et relever la phase résiduelle en fonction de la température.
3. **Remplacer la métrique ad hoc** par une variance d'Allan de la fréquence de la référence, estimée à partir du mode commun des satellites, entre 1 ms et 10 s.
4. **Relier la stabilité mesurée au seuil de PLI** : prédire la bande de PLL minimale à partir de la variance d'Allan, puis vérifier que les pertes disparaissent au-dessus.
5. **Publier les scripts** (`phase_check.py`, test de l'harmonique) pour que d'autres utilisateurs de cartes MAX2771 puissent diagnostiquer leur oscillateur en quelques minutes, sans analyseur de phase.

Le dernier point est sans doute l'apport le plus utile : la méthode n'a besoin que du récepteur lui-même, d'une antenne et de dix secondes d'échantillons.

## Références

[1] T. Takasu, *Pocket SDR — An Open-Source GNSS SDR*, https://github.com/tomojitakasu/PocketSDR (version 0.20, août 2026).
[2] T. Takasu, *Improving Signal-Loss Decision in Pocket SDR*, `doc/update_lost_decision.md`, 15 juin 2026, dans [1].
[3] J.-M. Friedt, *MAX2771 multiband GNSS receiver for FX2LP*, https://github.com/jmfriedt/max2771_fx2lp.
[4] Pocket SDR FE 2CH v2.3, nomenclature `FE_2CH/HW/v2.3/pocket_sdr_v2.3_parts.xlsx`, dans [1] : TCXO Epson TG2520SMN 24.0000M-MCGNNM3.
[5] Analog Devices, *MAX2771 Multiband Universal GNSS Receiver*, fiche technique.

---

*Données, journaux et figures : `experiments/261003_spectre_canaux/` (parties 6 à 9 du README). Scripts : `software/signal_processing/python/phase_check.py`, `lo_sweep.py`, `check_spectrum.py`.*
