# experiments/

Une campagne de mesure = un dossier `AAMMJJ_description` (même convention que max2771_fx2lp).
Copier `_TEMPLATE/` pour en commencer une nouvelle :

```bash
cp -r experiments/_TEMPLATE experiments/261003_test_L5
```

| Dossier | Résumé |
|---------|--------|
| [260617_gnuradio_prn_scan](260617_gnuradio_prn_scan/) | Scan PRN GPS sous GNU Radio |
| [260929_first_fix_pocketsdr](260929_first_fix_pocketsdr/) | Premier fix GPS+Galileo avec PocketSDR |
| [261003_spectre_canaux](261003_spectre_canaux/) | Spectre et acquisition des 2 canaux, firmware corrigé |

Les gros fichiers IQ vont dans `data/raw/`, pas ici : le README de l'expérience indique juste leur nom.
