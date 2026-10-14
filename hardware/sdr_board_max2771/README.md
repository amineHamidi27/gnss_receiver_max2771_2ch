# Carte SDR MAX2771

Carte GNSS 2 canaux conçue sous KiCad autour de deux **MAX2771** et d'un **Cypress FX2LP** (USB 2.0).

- Partie RF : schéma d'application de la datasheet MAX2771, **une antenne par MAX2771**
  (CH1 : J1 → LNA HI, bande L1/E1 — CH2 : J4 → LNA LO, bande L2/L5/E5)
- Partie numérique : même brochage FX2LP ↔ MAX2771 que [Pocket SDR v2.3](https://github.com/tomojitakasu/PocketSDR)
  (T. Takasu), ce qui permet d'utiliser son firmware et ses logiciels
- Symboles et empreintes : bibliothèque Pocket SDR v2.3 importée d'Eagle

## Caractéristiques
- Front-end RF : MAX2771ETI+ (QFN-28)
- Interface USB : connecteur USB-C + CY7C68013A (FX2LP, QFN-56)
- EEPROM de configuration AT24C128C, oscillateur TSX-3225
- 2 entrées antenne SMA (J1, J4) avec bias-T 5 V pour antennes actives
- Sortie/entrée horloge de référence SMA (J2, TCXO 24 MHz)
- PCB 4 couches (F.Cu, In1.Cu, In2.Cu, B.Cu)

## Contenu

| Chemin | Rôle |
|--------|------|
| `kicad/pcb.kicad_pro` | Projet KiCad (ouvrir ce fichier) |
| `kicad/pcb.kicad_sch` / `kicad/pcb.kicad_pcb` | Schéma et routage |
| `kicad/symbol_footprint/` | Symboles et empreintes perso (MAX2771, bibliothèque Pocket SDR importée d'Eagle) |
| `kicad/3dModel/` | Modèles 3D STEP |
| `kicad/fabrication/gerber/` | Gerber + perçages envoyés au fabricant |
| `kicad/fabrication/*_report.txt` | Derniers rapports DRC / ERC |
| `enclosure/` | Boîtier imprimable 3D (STL + script paramétrique) |

Les chemins des modèles 3D utilisent `${KIPRJMOD}` : le projet s'ouvre depuis n'importe quel emplacement.

## Compatibilité avec le firmware Pocket SDR (FE_2CH)

Comparaison de la netlist avec `pocket_sdr_v2.3.kicad_sch` :

| Signal | Ma carte | Pocket SDR | OK ? |
|--------|----------|------------|------|
| CSN CH1 / CH2 | PD0 / PD1 | PD0 / PD1 | ✅ |
| SCLK / SDATA | PD2 / PD3 | PD2 / PD3 | ✅ |
| I/Q CH1 / CH2 | PB0-3 / PB4-7 | PB0-3 / PB4-7 | ✅ |
| IFCLK ← CLKOUT CH1 (+ ADC_CLKIN CH2) | oui | oui | ✅ |
| SLWR, FIFOADR0 à GND, FIFOADR1 pull-up | oui | oui | ✅ |
| EEPROM AT24C128C, TCXO 24 MHz | oui | oui | ✅ |
| LED PD6 / PD7 | oui | oui | ✅ |
| **LD (PLL lock) CH1 / CH2** | **PD5 / PD4** | PD4 / PD5 | ⚠️ inversé |

Conséquence : le firmware fonctionne tel quel, seul l'état « PLL lock » de `pocket_conf` est inversé
entre CH1 et CH2. Correction : échanger `STAT1` (4) et `STAT2` (5) dans le firmware, ou échanger les pistes.

## État
- ✅ Entrée CH2 vérifiée (schéma = PCB = Pocket SDR) : J4 → bias-T L2 68 nH → C3 470 pF → C4 1,1 pF // L3 8,4 nH → LNAIN_LO
- À vérifier : l'export netlist du schéma (`kicad-cli sch export netlist`) met C1 et L1 de l'entrée CH1 sur un seul net `/rf`, alors que le PCB a bien J1 → C1 → L1 → LNAIN_HI
- Pas de polyfuse sur l'alimentation des antennes (Pocket SDR a F1 250 mA) : un câble d'antenne en court-circuit tire directement sur le 5 V USB
- Le net de masse s'appelle `CPAD_2.2MM` au lieu de `GND` (cosmétique, vient de l'import Eagle)
- DRC du 2026-09-22 : 10 violations (relief thermique incomplet sur J7, etc.) — à corriger ou justifier
- [ ] Fabrication
- [ ] Assemblage et premier test
