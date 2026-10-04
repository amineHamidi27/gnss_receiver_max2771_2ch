# PocketSDR Android

Android app that runs the [Pocket SDR](https://github.com/tomojitakasu/PocketSDR)
GNSS software receiver on a phone, with a Pocket SDR–compatible USB front-end
(MAX2771 + Cypress EZ-USB FX2LP/FX3) plugged in through USB OTG.

The full Pocket SDR C core (acquisition, tracking, navigation decoding, PVT)
runs natively on the phone with its NEON kernels. Kotlin/Jetpack Compose
provides the UI.

| Device | Spectrum | Tracking | Position | Settings |
|---|---|---|---|---|
| Front-end status, config file, signals, outputs, start/stop | PSD and I/Q histogram per RF channel, gain, USB rate, buffer | Locked channels: C/N0, Doppler, lock time | Skyplot, fix, lat/lon/height, share NMEA | Receiver and display options |

## Requirements

- Android 8.0+ phone, **arm64** (all recent phones), with USB host (OTG)
- A Pocket SDR–compatible front-end enumerating as `04B4:1004` (FX2LP) or
  `04B4:00F1` (FX3). Other VID/PIDs: edit `res/xml/device_filter.xml`,
  `UsbFrontEnd.kt` and `SDR_DEV_VID/PID` in `pocket_sdr.h`.
- Active GNSS antenna. The phone powers the front-end through OTG (≈500 mA
  max); use a Y-OTG cable with a power bank if the board resets.

## Build

### Android Studio
1. Open the project folder (Android Studio Koala or newer).
2. Let it install the SDK 34, NDK `26.3.11579264` and CMake `3.22.1` when asked.
3. Run on the phone (USB debugging or wireless debugging — the USB port is
   needed for the front-end, so **wireless debugging** is the practical choice).

### Command line
```sh
./gradlew assembleDebug
adb install app/build/outputs/apk/debug/app-debug.apk
```

### GitHub Actions
Every push to `main` builds the APK (`Actions` tab → latest run → artifact
`pocketsdr-android-debug`). A second job compiles the native core on Linux to
catch C errors fast.

## First test checklist

1. Plug the front-end with the OTG adapter → Android proposes to open
   PocketSDR (tick "always" to skip the permission prompt next time).
2. **Device** tab: the board appears as *Connected*. Pick a config file
   matching your board's bands, or *Keep front-end configuration* if the
   config is stored in the board's EEPROM.
3. Select the signals (they must match the configured bands), press
   **Start receiver**.
4. **Spectrum**: check the IF spectrum shape, the 2-bit I/Q levels
   (≈ 17/33/33/17 %) and that *Buffer* stays low.
5. **Tracking**: channels appear after acquisition (open sky, 30 s – 2 min).
6. **Position**: fix after ephemeris decoding (≈ 30–60 s of lock).

Logs are written to
`Android/data/com.hamidi.pocketsdr/files/PocketSDR/` (visible with a file
manager or `adb pull`).

### Debugging
All Pocket SDR messages (stderr) are forwarded to logcat:
```sh
adb logcat -s PocketSDR ReceiverEngine
```

## Architecture

```
Compose UI ── MainViewModel ── ReceiverService (foreground, wake lock)
                                   │
                               ReceiverEngine ── polls status every 500 ms
                                   │ JNI (NativeSdr.kt ⇄ pocketsdr_jni.c)
                               Pocket SDR core (sdr_rcv, sdr_ch, sdr_pvt, …)
                                   │
                               libusb ← fd from Android UsbManager
```

Android apps cannot enumerate `/dev/bus/usb` without root. The app opens the
device with `UsbManager`, and the core wraps the file descriptor with
`libusb_wrap_sys_device()`. This is the only change to Pocket SDR:
[`patches/0001-android-usb-fd.patch`](patches/0001-android-usb-fd.patch).

```
app/src/main/
├── cpp/
│   ├── CMakeLists.txt        native build (libusb, RTKLIB, PocketFFT, Pocket SDR, JNI)
│   ├── pocketsdr_jni.c       JNI bridge
│   └── third_party/          vendored sources (see THIRD_PARTY.md)
├── assets/conf/              Pocket SDR device config files
└── java/com/hamidi/pocketsdr/
    ├── core/                 NativeSdr, ReceiverEngine, models, signal catalogue
    ├── usb/                  front-end detection, permission
    ├── service/              foreground service
    ├── data/                 settings
    └── ui/                   activity, theme, components, 5 screens
```

## Updating the Pocket SDR core

```sh
git clone https://github.com/tomojitakasu/PocketSDR /tmp/PocketSDR
cp /tmp/PocketSDR/src/*.c /tmp/PocketSDR/src/pocket_sdr.h app/src/main/cpp/third_party/pocketsdr/src/
cd app/src/main/cpp/third_party/pocketsdr && patch -p1 < ../../../../../../patches/0001-android-usb-fd.patch
```
If upstream adds new source files, add them to `CMakeLists.txt`.

## Known limitations (v0.1)

- If the front-end was left streaming by a previous session, Pocket SDR
  resets it; on Android the reset re-enumerates the device and invalidates
  the file descriptor. Unplug/replug the board and start again.
- IF file replay and SoapySDR devices are not exposed in the UI yet.
- `-DPOCKETSDR_DOTPROD=ON` (CMake) enables faster ARMv8.2 dot-product
  correlators; leave it off unless every target phone supports it.

## License

App code: BSD-2-Clause (see `LICENSE`). Third-party components: see
[`THIRD_PARTY.md`](THIRD_PARTY.md).
