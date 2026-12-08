# 2026-10-15 : deux antennes sur la même carte (diagnostic matériel)

## Montage

- Deux antennes patch identiques (« T D002 ») côte à côte sur un rebord de balcon, environ 6 cm entre centres
  (à mesurer), mur et arbres d'un côté. Antenne A sur CH1, antenne B sur CH2 (LNA bande basse), **les deux voies en
  L1** (`software/configs/pocketsdr/pocket_board_L1L1_12MHz.conf`), même TCXO.
- Capture IF de 480 s (`pocket_dump`, INT8X2, 12 MHz, 2 x 11,5 Go, supprimée le 2026-10-15 ; RINEX et RTCM gardés dans `data/exp_261015_2ant/`), base Centipede
  ENSMM enregistrée en parallèle (`str2str`), début 16:16:55 UTC.
- Traitement : `traitement.sh` (pocket_trk PLL 20 Hz, convbin, rnx2rtkp L1 GPS + Galileo), puis `analyse.py`
  (résultats dans `resultats.txt`, figures dans `figures/`).

## Résultats

| Mesure | Résultat | Lecture |
|---|---|---|
| C/N0 B - A | +0,6 dB (écart-type 1,5 dB, 10 sat.) | CH2 (LNA bande basse) aussi bon que CH1 à L1 ; antennes équivalentes |
| C/N0 A - base ENSMM | -3,8 dB en moyenne ; -15 à -18 dB sur les satellites bas (G12, E25, G24) | patch sans plan de masse ; masquage mur/arbres |
| Satellites suivis | 10-11 (GPS + Galileo) | ciel en partie masqué |
| Bruit de phase double différence A-B | **3,0 mm** (1,7 à 2,7 mm sur les satellites forts) | phase de porteuse de bonne qualité |
| Dérive de phase entre LO CH1 et CH2 | 0,05 cycle sur 7 min | négligeable |
| Sauts de cycle | 1 à 3 par satellite en 8 min (dont le début d'arc) | peu |
| TCXO | -104 ppb (-163 Hz à L1) ; fluctuation 1 s : 17 ppb (27 Hz à L1) | majorant : inclut le bruit des pseudo-distances ; s'annule en double différence |
| RTK A/ENSMM | fix 9 à 11 % ; avant/arrière à 10 cm près | pas de fix fiable en 7 min |
| RTK B/ENSMM | avant/arrière à 2,6 m d'écart | faux fix |
| Ligne de base A-B (6 cm, même horloge) | **ne converge pas** : 0,4 à 3 m selon les réglages, faux fix dès la 1re époque (4 sat., ratio 3,5) | anormal vu les 3 mm de bruit de phase |

## Conclusion

Le matériel (antennes, deux voies du MAX2771, TCXO) mesure la phase de porteuse avec 2 à 3 mm de bruit et peu de
sauts de cycle : ce n'est pas lui qui empêche le fix. Les limites viennent de l'environnement (10-11 satellites, -15 dB
sur les satellites bas) et du traitement : RTKLIB 2.4.3 ne fixe même pas une ligne de base de 6 cm à horloge commune.

À faire : refaire le A-B avec RTKLIB demo5 ; vérifier la levée d'ambiguïté du demi-cycle L1CA dans Pocket SDR
(partie fractionnaire des différences simples entre 0,27 et 0,85 cycle, non concluant à cause de la géométrie de
6 cm) ; mesurer la distance réelle A-B ; refaire l'expérience en plein ciel.
