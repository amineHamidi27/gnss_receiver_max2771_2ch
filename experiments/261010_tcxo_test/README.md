# 2026-10-10 — Test du TCXO après modification

## Contexte
Le TCXO 24 MHz de la carte a été modifié (matériel). Le 2026-10-09 ([261009_tcxo_channel_test](../261009_tcxo_channel_test/)),
aucun satellite ne gardait la phase porteuse (PLI d'une PLL idéale 10 Hz : 0,00 à 0,55) et, d'après
`pocket_trk_bw20.opt`, la PLL par défaut de 5 Hz décrochait en 2–3 s.

## Méthode
- Capture 20 s, `pocket_board_L1L1_24MHz.conf` (L1, 24 MS/s I/Q), **antenne sur CH2**
  (CH1 sans antenne, non analysé). Fichier `data/tcxo_261010/ch2.bin` supprimé après analyse (disque plein).
- Acquisition `pocket_acq` (10 ms, ±7 kHz) : **PRN 21** (38,3 dB-Hz, +2842 Hz) et **PRN 11**
  (35,7 dB-Hz, +573 Hz) ; le reste (≈ 33,8 dB-Hz) est du bruit.
- Phase porteuse en boucle ouverte, 8 s :
  `python3 software/signal_processing/python/phase_check.py data/tcxo_261010/ch2.bin --prn 21 --dop 2842 --toff 1 --dur 8`
- Poursuite réelle `pocket_trk -sig L1CA -prn 1-32` avec PLL 5 Hz (défaut Pocket SDR), 10 Hz et 20 Hz
  (FLL 5/2, 10/5, 20/10 Hz) : journaux `trk_pll5hz.log`, `trk_pll10hz.log`, `trk_pll20hz.log`.

## Résultats

### Phase porteuse (boucle ouverte)

| PRN | SNR prompt (1 ms) | PLI PLL idéale 10 Hz | Sauts > 60° en 1 ms | 2026-10-09 (même mesure) |
|---|---|---|---|---|
| 21 | 12,3 dB | **0,95** | 10 | — |
| 11 | 11,2 dB | **0,91** | 67 | — |
| meilleur du 09/10 (PRN 32) | 10,6 dB | 0,55 | — | non verrouillé |

La phase résiduelle (rms ≈ 550–600°, autour d'un polynôme d'ordre 3 sur 8 s) reflète surtout des
**dérives lentes** de fréquence de quelques Hz, que suit une PLL de 10–20 Hz ; on voit encore
**un saut d'environ 16 Hz vers t = 1,1 s** sur PRN 21 ([ch2_phase_prn21.png](ch2_phase_prn21.png)).

### Poursuite réelle

| PLL | PRN 21 | PRN 11 |
|---|---|---|
| **5 Hz** (défaut) | accroché à 7,0 s, **tenu jusqu'à la fin (13 s)** | accroché à 3,5 s, **perdu à 5,5 s** (C/N0 40,2, PLI 0,14), raccroché à 14,8 s |
| **10 Hz** | accroché à 7,3 s, tenu jusqu'à la fin | accroché à 3,7 s, **tenu jusqu'à la fin (16 s)** |
| **20 Hz** | accroché à 7,6 s, tenu jusqu'à la fin | accroché à 3,9 s, tenu jusqu'à la fin |

Aucune erreur de navigation dans les trois journaux ; C/N0 en poursuite 40–45 dB-Hz.

## Conclusion
- **Nette amélioration du TCXO** : PLI 0,91–0,95 (contre ≤ 0,55) et, à 5 Hz, un satellite tient
  13 s alors qu'avant la modification les satellites décrochaient en 2–3 s.
- **Pas encore parfait** : le satellite le plus faible décroche encore à 5 Hz (perte de phase, pas de
  signal), et un saut de fréquence de ~16 Hz reste visible.
- **Réglage conseillé : PLL 10 Hz** (FLL 10/5) : tout tient sur ce test, et pour L2CM (code 20 ms)
  Bn·T = 0,2, sous la limite de stabilité (0,4 à 20 Hz).

## À faire
- Refaire sur plusieurs minutes, antenne dehors, avec plus de satellites (test court, 2 satellites).
- Tester **L2CM** à PLL 10 Hz : il faut **L1CA sur CH1** pour l'acquisition assistée, donc une antenne
  (ou un séparateur) sur CH1 et CH2.
