# 2026-10-18 : balayage de CH2 avec et sans antenne (pourquoi pas de L5 ?)

## Question

Le L5 n'est reçu ni avec notre carte ni avec celle du prof (G32 à 44 dB-Hz en L1, rien en L5 jusqu'à 40 ms
d'intégration, soit au moins 14 dB perdus). Est-ce l'antenne ou l'entrée de CH2 ?

## Méthode

`software/signal_processing/python/lo_sweep.py` : LO de CH2 balayé de 1150 à 1620 MHz par pas de 10 MHz, AGC coupé,
gain PGA fixe, filtre 4,2 MHz, **LNA bande basse forcé** (`--lna 1` : seule entrée câblée sur U2), puissance estimée par
P(|x|=3) (valable entre 2 et 45 %).

- avec l'antenne sur J4 : gain 40 (`avec_antenne_gain40*.txt`) et gain 25 (bande L2, qui sature au gain 40)
- sans antenne (entrée ouverte, bruit propre de la carte) : gain 40 et 50
- tout est ramené au gain 40 avec ~1 dB par pas de gain ; « apport de l'antenne » = avec - sans

Commande : `PSDR=$PWD/third_party/PocketSDR-master/PocketSDR python3 software/signal_processing/python/lo_sweep.py --ch 2 --start 1150 --stop 1620 --step 10 --gain 40 --lna 1 --bw 4.2`

## Résultats ([apport_antenne_ch2.png](apport_antenne_ch2.png))

| Bande | Apport de l'antenne | Lecture |
|---|---|---|
| hors bande (1280-1340 MHz) | +11 à +13 dB | bruit large bande du LNA de l'antenne |
| **L5 / E5a (1160-1190 MHz)** | **+11 à +13 dB** | **pareil que hors bande : l'antenne n'a pas de bande L5** |
| E5b (1200 MHz) | +16 dB | flanc de la bande L2 de l'antenne |
| **L2 (1220-1250 MHz)** | **+26 à +31 dB** | bande de l'antenne (environ 18 dB au-dessus de son hors-bande) |

Sans antenne, le bruit propre de CH2 est **plat à 1 à 2 dB près de 1160 à 1340 MHz** : la chaîne LNA bande basse +
mélangeur + filtre a le même gain en L5 qu'en L2. Seules exceptions : les raies du TCXO à 1152 et 1272 MHz (48 et 53 x 24),
qui faussent les points 1150 et 1270.

## Conclusion

**Le L5 manque à cause de l'antenne**, pas de la carte : l'antenne « T D002 » amplifie fortement L2 (et L1) mais
n'apporte en L5 que son bruit large bande. C'est cohérent avec la carte du prof (même antennes, pas de L5).
Pour recevoir L5 / E5a / B2a : antenne L1/L2/L5 (ou L1/L5) sur J4.

Limite : l'entrée ouverte ne teste pas le réseau d'adaptation J4 -> LNA (C4 // L3). Une perte d'adaptation de
quelques dB en L5 reste possible, mais elle ne peut pas expliquer les ~18 dB d'écart entre L2 et L5.
