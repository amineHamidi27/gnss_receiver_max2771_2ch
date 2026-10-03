# Firmware FX2LP — carte SDR MAX2771

Firmware du Cypress CY7C68013A (FX2LP) de la carte [hardware/sdr_board_max2771](../../hardware/sdr_board_max2771/).
Écrit en C pour SDCC + [fx2lib](https://github.com/djmuhlestein/fx2lib), compatible avec le protocole USB
du firmware Pocket SDR de T. Takasu : `pocket_conf`, `pocket_dump` et `pocket_trk` fonctionnent sans modification.

## Architecture

| Fichier | Rôle |
|---------|------|
| `main.c` | Init CPU / FIFO esclave EP6, boucle USB, démarrage/arrêt du flux bulk |
| `board.c/.h` | Accès port A / port D, SPI bit-bang (PD2 = SCLK, PD3 = SDATA) |
| `max2771.c/.h` | Driver MAX2771 (handle par canal, lecture/écriture registres, presets par défaut) |
| `usb_vendor.c/.h` | Requêtes vendeur USB (0x40–0x50) |
| `eeprom_storage.c/.h` | Sauvegarde des registres CH1+CH2 dans l'AT24C128 (adresse 0x3F00) |
| `ad9851.c/.h` | DDS AD9851 optionnel sur le connecteur J5 (PA7 = FQ_UD, SCLK, SDATA) |
| `dscr.a51` | Descripteurs USB (VID 0x04B4, PID 0x1004, EP6 IN bulk 512 o) |

Brochage propre à cette carte : LD CH1 = PD5, LD CH2 = PD4 (inversés par rapport à Pocket SDR, géré dans `max2771.c`).
Côté USB, les registres sont échangés en big-endian (`BSWAP32`), comme l'attend `sdr_dev.c` de Pocket SDR
(le firmware Keil d'origine est big-endian, SDCC est little-endian).

## Requêtes USB

| Code | Requête | Données |
|------|---------|---------|
| 0x40 | État | version FW, F_TCXO (kHz), lock CH1, lock CH2, flux bulk actif |
| 0x41 / 0x42 | Lire / écrire un registre MAX2771 | wValue = canal << 8 \| adresse, 4 octets big-endian |
| 0x44 / 0x45 | Démarrer / arrêter le flux bulk EP6 | — |
| 0x46 | Reset logiciel (réinit + rechargement des registres) | — |
| 0x47 | Sauver les registres CH1+CH2 en EEPROM | — |
| 0x50 | Programmer l'AD9851 | 4 octets mot de fréquence + 1 octet de contrôle |

## Variantes

| Commande | Configuration par défaut | `.ihx` précompilé |
|----------|--------------------------|-------------------|
| `make` | CH1 L1 1575,42 MHz, CH2 L5 1176,45 MHz, registres chargés depuis l'EEPROM si valides | `prebuilt/my_fw_L1L5.ihx` |
| `make SDCCFLAGS=-DFW_L1L2 BUILDDIR=build_l1l2` | CH1 L1 (FI 3 MHz, I seul), CH2 L2 (FI 3 MHz) — ignore l'EEPROM | `prebuilt/my_fw_L1L2.ihx` |
| `make SDCCFLAGS=-DCH2_L2_TEST BUILDDIR=build_ch2_l2` | test CH2 sur L2 1227,60 MHz — ignore l'EEPROM | `prebuilt/my_fw_ch2_L2_test.ihx` |

Les `.ihx` de `prebuilt/` sont ceux compilés avant les corrections du 2026-10-03 (voir plus bas).

## Compiler et charger

```bash
git submodule update --init --recursive        # récupère fx2lib via third_party/max2771_fx2lp
make                                           # ou : make FX2LIBDIR=/chemin/vers/fx2lib/

# charger en RAM (perdu au débranchement)
cycfx2prog prg:build/my_fw.ihx run                      # carte vierge : 04b4:8613
cycfx2prog -id=04b4.1004 prg:build/my_fw.ihx run        # carte déjà sous ce firmware : 04b4:1004
lsusb | grep 04b4                                       # doit afficher 04b4:1004
pocket_conf                                             # relit les registres des 2 MAX2771
```

Chemin **relatif** : `prg:build/my_fw.ihx`, pas `prg:/build/...` (qui pointe vers la racine du disque).

Prérequis : SDCC ≥ 4.x (testé avec 4.5.0), `make`, `cycfx2prog` (ou `fxload`).

## Historique des corrections (2026-10-03)

- `VR_STAT` renvoie le vrai état du flux bulk (octet 5), au lieu de toujours 0
- La boucle principale efface `got_sud` *avant* `handle_setupdata()` : un SETUP reçu pendant le traitement n'est plus perdu
- EEPROM : les erreurs I2C sont remontées (`VR_SAVE` répond STALL en cas d'échec au lieu de prétendre avoir réussi),
  l'en-tête est invalidé avant l'écriture des registres puis réécrit, et le pointeur vers `header` n'est plus casté en `__xdata`
  (la variable est en mémoire DATA)
- CH1 par défaut : `PGAQEN=1` (registre 2, bit 12). Avant, `IQEN=1` avec le PGA Q éteint : la voie Q de CH1 ne sortait
  que du bruit tant qu'on n'appliquait pas un `.conf` avec `pocket_conf`. Vérifié sur la carte avec `pocket_conf`
- `Makefile` : chemin fx2lib relatif au dépôt au lieu de `/home/amine/...`
