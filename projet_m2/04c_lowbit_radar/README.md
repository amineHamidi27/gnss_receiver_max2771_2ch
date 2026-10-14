# Cours 4c — ADC faible résolution et compression d'impulsion

PDF : `projetM1_FX2LP_4c.pdf`

## Points clés
- **ADC faible résolution (1–2 bits, MAX2771)** : rapide (comparateur, pas d'approximations
  successives), communication et stockage efficaces (bits empaquetés), plusieurs sites de réception.
- **Bilan de liaison GNSS** : satellite 50 W (47 dBm) à 20 000 km → `FSPL = 20log₁₀(f)+20log₁₀(d)−147,55
  = 182 dB` à L1 → **puissance reçue ≈ −135 dBm** (+13 dB de gains d'antenne ≈ −122 dBm).
  Bruit `kB·T = −174 dBm/Hz × 2 MHz = −111 dBm` → **SNR ≈ −11 dB** (signal **sous** le bruit),
  C/N0 ≈ 52 dB-Hz.
- **Compression d'impulsion** : cross-corréler un motif connu de **N** éléments ±1 avec le signal
  bruité améliore le SNR de **10·log₁₀(N)**. C'est le principe de l'acquisition (code connu) et du
  RADAR passif/à bruit.
- **Cibles mobiles** : compenser le décalage de fréquence `xcorr(τ,f) = Σ pk·s_{k+n}·exp(−j2π·df·k)`.
- Application : **radar passif** (illuminateur DVB-T), radio-astronomie, stacking fréquentiel.

## Code
- **`pulse_compression_snr.m`** — démonstration du gain 10·log₁₀(N) :
  ```octave
  pulse_compression_snr(1023, -15)    % N chips, SNR entrée (dB)
  ```
  Valide : motif retrouvé sous −15 dB de SNR, gain mesuré ≈ 28 dB (théorie 30 dB).
- **`budget_liaison.m`** — bilan de liaison GNSS :
  ```octave
  budget_liaison()                    % GPS L1 par défaut
  ```
  Reproduit les chiffres du PDF : FSPL 182 dB, reçu −122 dBm, SNR −11 dB, C/N0 52 dB-Hz.

## Lien avec notre carte
Le MAX2771 échantillonne sur **2 bits** : c'est exactement ce cas. Le gain de corrélation (10·log₁₀(N),
N = 1023 chips/ms) est ce qui rend le GPS décodable malgré un SNR de −11 dB.
La **dérive de phase du LO** (2e partie du PDF) rejoint notre problème de TCXO (voir cours 6).
