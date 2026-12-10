# Third-party components

| Component | Location | License | Version |
|---|---|---|---|
| Pocket SDR (T. Takasu) | `app/src/main/cpp/third_party/pocketsdr` | BSD-2-Clause | commit `03787da53c65` + `patches/0001-android-usb-fd.patch` |
| RTKLIB (T. Takasu) | `app/src/main/cpp/third_party/rtklib` | BSD-2-Clause | bundled with Pocket SDR |
| PocketFFT (M. Reinecke) | `app/src/main/cpp/third_party/pocketfft` | BSD-3-Clause | bundled with Pocket SDR |
| libusb | `app/src/main/cpp/third_party/libusb` | LGPL-2.1-or-later | v1.0.27 |
| Device config files | `app/src/main/assets/conf` | BSD-2-Clause | from Pocket SDR `conf/` |
| osmo-ir77 AMBE codec (S. Munaut) | `app/src/main/cpp/third_party/osmo-ir77` | AGPL-3.0-or-later | commit `6ac44638983f` — no longer compiled or shipped (Iridium voice removed from the app, 2026-12-09) |

libusb is linked statically. Its complete source is included in this repository
(`third_party/libusb`), so anyone can rebuild the app with a modified libusb,
as the LGPL requires.
