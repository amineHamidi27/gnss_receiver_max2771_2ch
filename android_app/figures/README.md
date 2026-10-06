# Captures d'écran — EliseSDR (Android)

Captures prises le 04/10/2026 avec la carte MAX2771 + FX2LP branchée en USB OTG
(conf `pocket_board_L1L2_8MHz.conf`, GPS L1 C/A + Galileo E1B sur CH1).

Par confidentialité, la position est masquée : coordonnées et altitude pixelisées,
fond de carte flouté (noms de rues illisibles).

| Écran | Fichiers | Contenu |
|---|---|---|
| Device | [device/](device/) | carte non détectée, au repos, récepteur en marche (débit USB, fs 8 MHz, LO 1573,42 MHz, signaux choisis) |
| Settings | [settings/](settings/) | front-end et conf écrite dans les MAX2771, Doppler max, masque d'élévation, boucles PLL 20 Hz / FLL 20-10 Hz / DLL 0,5 Hz (TCXO instable), thème clair |
| Spectrum | [spectrum/](spectrum/) | spectres CH1 et CH2 en dB, niveaux I/Q, gain AGC |
| Tracking | [tracking/](tracking/) | satellites poursuivis : C/N0, Doppler, durée de verrouillage (jusqu'à 11 voies GPS + Galileo) |
| Position | [position/](position/) | skyplot, solution SPP (8/8 et 9/10 satellites) |
| Map | [map/](map/) | position moyenne et dispersion N/E/U, suivi, trace exportable en GPX |

<p>
<img src="device/03_device_running.jpg" width="19%">
<img src="spectrum/01_spectre_ch1_ch2.jpg" width="19%">
<img src="tracking/03_tracking_10ch.jpg" width="19%">
<img src="position/02_position_fix_9sat.jpg" width="19%">
<img src="map/03_map_trace_gpx.jpg" width="19%">
</p>
