# Cours 2 — Communication USB FX2LP

PDF : `projetM1_FX2LP_2.pdf`

## Points clés
- **FX2LP (EZ-USB, cœur 8051)** : conversion flux parallèle → USB.
- **Transferts bulk** device↔host sur endpoints EP2/EP4/EP6/EP8 ; broches matérielles = sens du flux ;
  registres = configuration des endpoints ; ISR (callbacks) = gestion des événements USB.
- **Vendor requests** : `handle_vendorcommand(BYTE cmd)` pour lire/écrire des registres (EP0).
- **Bulk IN** : `EP6CFG = 0xE2` (bulk IN, 512 o, double buffer), remplissage de `EP6FIFOBUF` depuis
  les ports `IOB`/`IOD` (le flux I/Q du MAX2771).
- NB : chez Tomoji Takasu, RDY0/RDY1 (sens de communication) sont inversés.
- **Signaux rapides** : câbles courts, éviter les sondes, router le PCB contre la diaphonie
  (une onde carrée à X MHz s'étend à N·X MHz).

## Statut : déjà fait
Le firmware FX2LP est écrit et fonctionnel dans **`firmware/fx2lp_max2771/`**
(vendor requests, bulk IN, configuration MAX2771, boot EEPROM). Voir aussi `tools/fx2_i2c_test_fw/`.

## Travail
Rien de nouveau côté code (firmware terminé). Pour le rapport : décrire la chaîne USB et le débit.
Référence : `fx2lib/examples/bulkloop/bulkloop.c`.
