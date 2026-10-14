# Chaîne de traitement GNSS en MATLAB/Octave

Traitement du signal GNSS **avec nos propres codes**, sans Pocket SDR : lecture d'une capture,
spectre, génération du code C/A, et acquisition (la « signature » de chaque satellite).
Compatible **MATLAB** et **GNU Octave** (aucune toolbox requise).

## Fichiers

| Fichier | Rôle |
|---|---|
| `gen_ca_code.m` | Génère le code C/A GPS L1 d'un PRN (registres G1/G2, IS-GPS-200) |
| `read_gnss.m` | Lit une capture `pocket_dump` (`.bin` + `.tag`), I/Q (INT8X2) ou I seul (INT8) |
| `plot_spectrum.m` | DSP (Welch) + spectrogramme d'un signal I/Q |
| `gen_signal_demo.m` | Génère un signal GPS L1 C/A synthétique (pour tester sans matériel) |
| `acquire_l1ca.m` | Acquisition par recherche parallèle en phase de code (FFT) + balayage Doppler |
| `demo_acquisition.m` | Enchaîne tout : lecture/synthèse → spectre → acquisition → figures |

## Utilisation

Dans MATLAB ou Octave, depuis ce dossier :

```matlab
demo_acquisition                      % signal synthétique (PRN 5, 12, 20)
demo_acquisition('capture.bin')       % capture réelle pocket_dump
demo_acquisition('capture.bin', 1:32) % chercher tous les PRN
```

Briques séparées :

```matlab
code = gen_ca_code(5);                       % code C/A du PRN 5
[x, fs, fo] = read_gnss('capture.bin', 0.1); % 100 ms de capture
plot_spectrum(x, fs, fo);                    % spectre + spectrogramme
res = acquire_l1ca(x, fs, 1:32);             % acquisition
```

`res(k)` contient `prn`, `doppler` (Hz), `codephase` (chips), `metric` (pic/plancher),
`cn0` (dB-Hz) et `caf` (la carte d'ambiguïté Doppler × phase de code).

## Validation

Testé sous Octave sur un signal synthétique à 45 dB-Hz (PRN 5 @ +1200 Hz, PRN 12 @ −2500 Hz,
PRN 20 @ +3100 Hz) : les trois satellites sont détectés avec une métrique ~55 (bruit ~3,6),
le Doppler au pas de recherche près (±250 Hz), et la phase de code exacte (345,0 / 810,2 / 57,2
chips). Les PRN absents restent au niveau du bruit.

## Format des captures

`read_gnss` lit le format `pocket_dump` grâce au `.tag` associé (`F_S`, `F_LO`, `IQ`, `FMT`).
Pour enregistrer une capture depuis la carte :

```bash
pocket_dump -t 30 -c software/configs/pocketsdr/pocket_board_L1L1_24MHz.conf capture.bin
```

ou l'option « raw IF » de l'appli Android (sortie dans `Android/data/.../EliseSDR/`).

## Suite (à faire)

Étapes suivantes de la chaîne, dans l'ordre :

1. **Poursuite** (`track_l1ca.m`) : DLL (code) + FLL/PLL (porteuse) à partir du point d'acquisition,
   sortie des corrélateurs I_P/Q_P au fil du temps.
2. **Démodulation navigation** : synchro bit (20 ms), synchro trame (préambule), parité, éphémérides.
3. **Position** (`pvt.m`) : pseudo-distances, moindres carrés, WGS84.

La version C temps réel de cette même chaîne est dans [`stm32andmax2771/`](../../../stm32andmax2771/).
