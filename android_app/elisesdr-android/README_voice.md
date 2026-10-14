# Iridium voice → WAV

Voice bursts (LCW frame type 0) are decoded to 8 kHz mono 16-bit WAV files, one file per call.
They show up in the Iridium messages list as `Voice` items. The file path is in the item's
content, which is shown when "show content" is on.

> **Licence and patents: read before shipping a build with this feature.**
> - The vocoder is [osmo-ir77](https://github.com/osmocom/osmo-ir77) (Sylvain Munaut), **AGPL-3.0-or-later**.
>   `IridiumVoiceChannel.kt`, `ir77_voice.c` and `native-lib.cpp` are ports of it or link to it, so they are AGPL too.
>   An APK containing `libir77voice.so` is therefore distributed under the AGPL, not under the app's BSD-2-Clause licence.
> - AMBE is a DVSI codec covered by patents in some countries. Decoding it without a DVSI licence may be restricted.
>
> For both reasons, check the licensing requirements before distributing a release build with this feature enabled.

## Pipeline

```
IridiumFrameParser  VOICE frame, AmbeFrame.hex = 312 payload bits (39 bytes)
   │
IridiumVoiceChannel (Kotlin, JVM-testable)          osmo-ir77 frame.c / ecc.c
   │  2 frames × 156 coded bits: de-interleave → Golay(24,12) → descramble (LCG seeded by it)
   │  → 3 × Golay(23,12) + 2 × Hamming(15,11) + 33 raw bits → 103 bits → de-prioritize
   │  frames with > 6 Golay(23,12) corrections → replaced by a silence frame (as osmo-ir77 does)
   ▼  List<LongArray>: 2 frames per burst, 103 bits MSB-first in 2 Longs
VoiceAssembler (Sink coroutine)
   │  groups bursts into calls: gap < 300 ms, same direction, frequency within 20 kHz
   │  on close: sort by time, concatenate, vocode, write WAV, emit IridiumMessageItem("Voice")
   ▼
AmbeDecoder.decodeAll(LongArray): ShortArray   (JNI, libir77voice.so)
      native-lib.cpp → ir77_voice.c → osmo-ir77 parameter decoding + synthesis, 360 samples/frame
```

While monitoring, detected voice frequencies appear as selectable channels in the Iridium screen.
Selecting a channel plays its decoded PCM through the phone audio output as bursts arrive; the
native decoder keeps state between bursts. Channels are separated by frequency and UL/DL direction,
but two TDMA calls sharing the same carrier can still be combined.

One burst holds 90 ms of speech in 2 AMBE frames of 45 ms each. **It does not** use mbelib, 4 × 48/49-bit
frames, or a convolutional code/Viterbi decoder. Iridium AMBE has its own frame format and quantization
tables, and mbelib only implements the DMR, D-STAR and P25 variants. The iridium-toolkit's own
`play-iridium-ambe` uses `ir77_ambe_decode` (osmo-ir77). Its `ambe_emu/` directory is not a readable
FEC: it is a TMS320C54x emulator that runs DSP firmware extracted from a 9601 modem image.

## Vendored source

osmo-ir77 `codec/` is already vendored, unmodified, in `app/src/main/cpp/third_party/osmo-ir77/`
(commit `6ac44638983f`, see `VENDORED.md` there). To update it:

```sh
git clone https://github.com/osmocom/osmo-ir77 /tmp/osmo-ir77
cp /tmp/osmo-ir77/codec/{ambe.c,ambe.h,compat_bits.h,ecc.c,ecc_tables.h,frame.c,math.c,private.h,synth.c,tables.c,tone.c} \
   app/src/main/cpp/third_party/osmo-ir77/codec/
```

Then update the commit hash in `VENDORED.md` and `THIRD_PARTY.md`, and run the tests.
`ir77_voice.c` re-implements the `static` function `ir77_ambe_decode_speech()` from `ambe.c`, so check that function for upstream changes.

**Upstream bug worked around in `ir77_voice.c`:** `synth.c` lines 209-210 read `sf->Vl[l]` for
`l < max(L_prev, L)` without the `l >= sf->L` guard that line 224 has. `ambe.c` leaves `sf[2]` uninitialized,
so upstream output depends on stack garbage whenever L < L_prev. `ir77_voice.c` zeroes `sf[]`
first, which means unvoiced beyond L, the same assumption line 224 makes.

## Build flag

| Build | `BuildConfig.IRIDIUM_VOICE` | CMake `IRIDIUM_VOICE` | `libir77voice.so` in APK |
|---|---|---|---|
| debug | `true` | ON (default) | yes |
| release | `true` | ON | yes |
| release with `-PiridiumVoice=false` | `false` | OFF | no |
| Linux desktop | `false` | not built (`make pocketsdr_jni`) | — |

```sh
./gradlew assembleDebug                           # voice on
./gradlew assembleRelease                         # voice on (licence and patents: see above)
./gradlew assembleRelease -PiridiumVoice=false    # voice off
```

When the flag is off, or the library fails to load (`AmbeDecoder.available == false`), the Sink does
not create a `VoiceAssembler`, and voice frames are only counted, as before.

WAV files go to `Android/data/com.hamidi.elisesdr/files/iridium/`
(`getExternalFilesDir("iridium")`, set in `MainViewModel.iridiumStart()`). Names look like
`iridium_voice_20261014_093012_345Z_DL_1621530kHz.wav` (UTC).

## Tests

```sh
cd android_app/elisesdr-android
./gradlew :app:testDebugUnitTest --tests '*IridiumVoiceChannelTest' --tests '*VoiceAssemblerTest'
```

The build needs a full JDK 17 (with `jlink`), e.g. `JAVA_HOME=~/.jdks/jdk-17.0.20.1+1`.

- `IridiumVoiceChannelTest`: 10 real VOC payloads from the toolkit's `rawall.parsed`, decoded by the
  osmo-ir77 C code. The Kotlin port must match the 103 bits, the 6 error counts and the frame type
  (speech, silence and tone frames, corrected errors, and a bad frame). The test also covers the
  interleaver permutation, encode → decode round trips (200 random frames), error correction at the
  limit of each code, and `packBits` bit order.
- `VoiceAssemblerTest`: RIFF/WAVE header (8 kHz, mono, 16-bit, sizes, little-endian samples), gap
  grouping, reordering of out-of-order bursts, and the direction/channel split. It uses a fake
  vocoder, so no native library is needed.

Also checked once on the host, not part of the Gradle tests: `ir77_voice_decode_all()` gives bit-exact
PCM against osmo-ir77's own `ir77_ambe_decode_superframe()` (with the same `sf[]` fix) on
1600 real bursts from `rawall.parsed`.

## Limitations

- Not yet tested on a phone with live signal.
- The toolkit splits ft=0 frames into VOC (AMBE), VOD/VO6/VOZ/VDA (data). The parser does not, so data
  frames reach the vocoder. Most fail the Golay check and become silence, but a few may produce
  short noises.
- Calls still open when the Iridium decoder is stopped are dropped (the Sink is discarded).
- The call key is direction + frequency (±20 kHz, follows Doppler). Two calls on the same channel and
  direction at the same time, which happens on different TDMA slots, would be mixed.
- Live channel playback has the same limitation: it selects by frequency and direction, not by TDMA slot.
