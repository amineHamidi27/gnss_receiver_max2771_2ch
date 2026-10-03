# hardware/

| Dossier | Contenu |
|---------|---------|
| `sdr_board_max2771/` | **Ma carte** SDR MAX2771 + USB (KiCad, Gerber) |
| `frontend_max2771/` | Carte d'évaluation MAX2771 : configuration des registres, schémas, photos du montage, vérification |
| `fx2lp_usb/` | Interface USB Cypress FX2LP : firmware utilisé, script de chargement, notes |
| `antenna/` | Antenne patch triangulaire GNSS (KiCad) + simulation de goniométrie MUSIC (Python) |

Le firmware FX2LP et les scripts d'origine viennent de
[jmfriedt/max2771_fx2lp](https://github.com/jmfriedt/max2771_fx2lp) (voir `third_party/`).
Ici on ne garde que **vos** modifications et vos notes.

## Projets KiCad

Un projet KiCad = un dossier, placé dans la carte concernée :

```
hardware/sdr_board_max2771/
└── kicad/
    ├── pcb.kicad_pro   ← à versionner
    ├── pcb.kicad_sch   ← à versionner
    ├── pcb.kicad_pcb   ← à versionner
    ├── sym-lib-table, fp-lib-table  ← à versionner
    ├── libs/                        ← symboles / empreintes / modèles 3D perso (à versionner)
    └── fabrication/                 ← Gerber, BOM, PDF du schéma (zip exclu de Git)
```

Exclus automatiquement par `.gitignore` : `*-backups/`, `*.kicad_prl`, `fp-info-cache`, `*.lck`.
Bonne pratique : exporter le schéma en PDF dans `fabrication/` pour qu'on puisse le lire sur GitHub sans KiCad.
