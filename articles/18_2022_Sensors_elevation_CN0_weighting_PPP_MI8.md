# A Combined Elevation Angle and C/N0 Weighting Method for GNSS PPP on Xiaomi MI8 Smartphones

**Auteurs :** Yanjie Li, Changsheng Cai, Zhenyu Xu (Central South University)
**Revue :** Sensors 22(7):2804, 6 avr. 2022 — Open access (CC BY 4.0)
**DOI :** https://doi.org/10.3390/s22072804 — PMC9002817
**Lien :** https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9002817/
**Statut :** PDF (téléchargé via `mdpi-res.com`, 14 pages).

## Résumé
Pour un smartphone, ni l'élévation ni le C/N0 seuls ne décrivent bien le bruit de pseudodistance. La méthode normalise la variance dérivée du C/N0 à l'échelle de celle dérivée de l'élévation (polynôme du 2e ordre C/N0 = f(élévation), coefficients a = 35,0833 dB-Hz, b = 0,1365 dB-Hz/°, c = −0,0005 dB-Hz/°²). Pour L1/G1/B1/E1, la variance d'élévation domine et le C/N0 complète ; pour L5/E5a seul le C/N0 est utilisé. PPP non différencié non combiné, quatre constellations, Kalman, produits temps réel CNES.

## Résultats clés (RMS 3D, MI8, masque 10°)
| Test | Élévation seule | C/N0 seul | Combiné |
|---|---|---|---|
| Ciel dégagé (~24 min) | 2,11 m | 2,15 m | 1,63 m |
| Visibilité réduite (~30 min) | 5,23 m | 3,39 m | 2,51 m |

Gain du combiné : 22,7 % / 24,2 % (ciel dégagé) et 52,0 % / 26,0 % (visibilité réduite) face à élévation seule / C/N0 seul.

## Pertinence pour le projet
- Directement applicable : EliseSDR fournit le C/N0 par canal (Pocket SDR) et l'élévation vient des éphémérides. Une pondération combinée dans la matrice de variance de RTKLIB (ou en post-traitement) vise le multitrajet code de plusieurs mètres en SPP.
- Le gain est le plus fort quand la visibilité est mauvaise, ce qui correspond au cas de la base ENSMM.
- Les coefficients (a, b, c) sont ceux d'un MI8 ; ils doivent être réajustés pour la chaîne MAX2771 + patch avant usage. Seuils C/N0 de l'article : 25–45 dB-Hz (L1/E1), 20–40 (L5/E5a).
