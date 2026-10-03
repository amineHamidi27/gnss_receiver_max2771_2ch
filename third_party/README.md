# third_party/

Projets externes, ajoutés en **sous-modules Git** (on référence leur dépôt au lieu de copier leur code) :

```bash
git submodule add https://github.com/tomojitakasu/PocketSDR.git third_party/PocketSDR
git submodule add https://github.com/jmfriedt/max2771_fx2lp.git third_party/max2771_fx2lp
```

| Projet | Rôle |
|--------|------|
| [PocketSDR](https://github.com/tomojitakasu/PocketSDR) (T. Takasu) | Récepteur GNSS logiciel complet (acquisition, tracking, PVT) |
| [max2771_fx2lp](https://github.com/jmfriedt/max2771_fx2lp) (J.-M. Friedt) | Firmware FX2LP + scripts d'acquisition MAX2771 |

Ne modifiez pas le code dans ces dossiers : mettez vos changements dans `software/` ou `hardware/`.
