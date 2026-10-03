# software/

| Dossier | Contenu |
|---------|---------|
| `acquisition/` | Capture des échantillons IQ depuis le MAX2771 (flowgraphs GNU Radio, scripts USB) |
| `signal_processing/matlab/` | Détection de signal, acquisition, extraction des infos de navigation |
| `signal_processing/python/` | Équivalents Python (génération code C/A, corrélation, lecture SigMF) |
| `signal_processing/codes/` | Codes d'étalement pré-calculés (`.mat`) : GPS L1 C/A, Galileo E1B/E1C, E5a/E5b I/Q |
| `configs/gnss-sdr/` | Fichiers `.conf` GNSS-SDR |
| `configs/pocketsdr/` | Configuration PocketSDR (registres MAX2771, etc.) |

Les scripts lisent les enregistrements dans `../data/raw/` : ne jamais mettre de chemin absolu
du type `/home/amine/...` dans le code.

## Scripts

| Script | Rôle |
|--------|------|
| `acquisition/gnuradio/gnss_prn_scanner.grc` | Recherche des PRN GPS L1 visibles dans une capture Pocket SDR |
| `acquisition/gnuradio/gnss_gps_receiver.grc` | Récepteur GPS L1 C/A complet (PVT) sous GNU Radio |
| `acquisition/gnuradio/gnss_analyse.grc` | Analyse d'une capture |
| `signal_processing/python/diag_gnss.py` | Diagnostic d'une capture : acquisition par PRN, balayage de fs, mode I seul |
| `signal_processing/python/iridium_detect.py` | Détection des bursts Iridium (1621 MHz) |
| `signal_processing/python/live_spectrum.py` | Spectre en temps réel |
| `signal_processing/python/get_position.py` | Calcul de position à partir de la sortie Pocket SDR |
| `configs/pocketsdr/pocket_board_*.conf` | Registres MAX2771 de ma carte (TCXO 24 MHz) : L1/L1, L1/L5, Iridium |

⚠️ Chemins absolus encore présents : `PSDR` dans `get_position.py`, `capture_file` dans les `.grc`/`.py` GNU Radio
(à pointer vers `data/raw/`).
