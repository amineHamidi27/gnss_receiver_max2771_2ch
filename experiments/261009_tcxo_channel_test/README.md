# RF channel and TCXO check

## RF sweeps

Both sweeps used the same antenna and an LO step of 5 MHz.

- CH1: 1450-1620 MHz, high LNA, PGA gain 40.
- CH2: 1150-1320 MHz, low LNA, PGA gain 10.
- The reported level is relative (`P(|x|=3)`); it is not a calibrated input-power measurement.

CH1 responds across the L1 region (12.3% at 1575 MHz), with a much stronger narrow response near 1485 MHz (34.3%). CH2 has a clear response over approximately 1210-1255 MHz, peaking at 1240 MHz (37.0%), and is at the measurement floor outside that region. These results show RF response on both paths, but the antenna, filters, and gain are part of the measurement; they do not isolate a faulty component.

See [ch1_sweep.log](./ch1_sweep.log), [ch1_sweep.png](./ch1_sweep.png), [ch2_sweep.log](./ch2_sweep.log), and [ch2_sweep.png](./ch2_sweep.png).

## CH2 low-band limits observed in this sweep

A broader CH2 sweep was made from 1050 to 1390 MHz in 10 MHz steps, then refined from 1200 to 1260 MHz in 1 MHz steps. The same indoor antenna setup was used, with low-band LNA selected and PGA gain 10.

- First clearly measurable response (at least 2% of samples at `|x|=3`): about **1208 MHz**.
- Last clearly measurable response at that threshold: about **1255 MHz**.
- Strongest response: **1243 MHz**, at 38.5% of samples at `|x|=3` (still below the script's clipping/saturation limit).
- Outside those edges, the measurement falls toward the ADC quantization floor; the broad scan stayed at the floor from 1050-1200 MHz and 1260-1390 MHz.

These are the **observed response limits with this antenna, location, gain, and 4.2 MHz filter**, not guaranteed absolute CH2 hardware tuning limits. The sweep measures total input response, not a calibrated signal generator, and the MAX2771 LO's tuning range is not itself verified by this antenna sweep. Near either edge, signal level rolls off gradually, so use approximately 1208-1255 MHz as the detectable range in this test, rather than treating the endpoints as exact cutoff frequencies.

See [ch2_sweep_limits_coarse.log](./ch2_sweep_limits_coarse.log), [ch2_sweep_limits_coarse.png](./ch2_sweep_limits_coarse.png), [ch2_sweep_limits_fine.log](./ch2_sweep_limits_fine.log), and [ch2_sweep_limits_fine.png](./ch2_sweep_limits_fine.png).

## CH2 sweep with higher gain and wider filter

At the user's request, CH2 was swept again at PGA gain 25 with the MAX2771's **8.7 MHz** IF filter (the nearest available setting to 8 MHz; exact 8 MHz is not a selectable filter bandwidth). The low-band LNA remained selected.

- Using the same 2% `|x|=3` detection threshold, the observed response extends from about **1198 to 1268 MHz**.
- The signal is strongly clipped across much of the central band: `P(|x|=3)` reaches 88.6%, beyond the script's reliable estimation range of 0.5-49.5%. Therefore this gain/filter combination is useful for seeing the weaker skirts but cannot accurately compare levels or identify a peak in the middle.
- The broadened filter and higher gain change the measured response; these are setup-specific detected limits, not the MAX2771's absolute tuning limits.

See [ch2_sweep_limits_gain25_bw8_7_coarse.log](./ch2_sweep_limits_gain25_bw8_7_coarse.log), [ch2_sweep_limits_gain25_bw8_7_coarse.png](./ch2_sweep_limits_gain25_bw8_7_coarse.png), [ch2_sweep_limits_gain25_bw8_7_fine.log](./ch2_sweep_limits_gain25_bw8_7_fine.log), and [ch2_sweep_limits_gain25_bw8_7_fine.png](./ch2_sweep_limits_gain25_bw8_7_fine.png).

## CH2 sweep at 1500-1650 MHz with L1/L1 configuration

After confirming the board setup, the 1500-1650 MHz range was swept using the explicit [L1/L1 configuration](../../software/configs/pocketsdr/pocket_board_L1L1_24MHz.conf), with CH2's wired low-band LNA path forced, PGA gain 25, and the 8.7 MHz IF filter. A first pass used 5 MHz steps; the response edges were then measured at 1 MHz steps.

- Using the same 2% `|x|=3` detection threshold, the observed response spans approximately **1551-1622 MHz**.
- At 1550 MHz the response is just below the threshold (1.9%); by 1551 MHz it is 3.1%. At the high edge it is 2.5% at 1622 MHz and falls to 1.4% at 1623 MHz.
- The strongest point in the fine sweep is 31.5% at 1609 and 1612 MHz, within the unsaturated measurement range.
- No clear response was measured at 1500-1548 MHz or 1625-1650 MHz.

This is the received-response range for the indoor antenna and current setup, not the absolute RF tuning limit of the MAX2771. The auto-selected high-band LNA path is not connected to CH2 on this board, which is why the CH2 low-band path was explicitly selected for this measurement.

See [ch2_sweep_1500_1650_L1L1_gain25_bw8_7.log](./ch2_sweep_1500_1650_L1L1_gain25_bw8_7.log), [ch2_sweep_1500_1650_L1L1_gain25_bw8_7.png](./ch2_sweep_1500_1650_L1L1_gain25_bw8_7.png), [the fine sweep log](./ch2_sweep_1500_1650_L1L1_gain25_bw8_7_fine.log), and [the fine sweep plot](./ch2_sweep_1500_1650_L1L1_gain25_bw8_7_fine.png).

## CH2 Iridium reception test

CH2 was configured for Iridium using [pocket_board_L1L1_CH2_IRIDIUM_24MHz.conf](../../software/configs/pocketsdr/pocket_board_L1L1_CH2_IRIDIUM_24MHz.conf): CH1 remains L1; CH2 uses the board's wired low-band LNA/mixer path, integer-N LO at 1621.25 MHz, 24 MHz IQ sampling, 16.4 MHz IF filter, and PGA gain 25. This filter covers the full Iridium downlink band (1616-1626.5 MHz).

A 14 MHz, 1 MHz-step LO scan gave a measurable response across the Iridium band; it was strongest toward the low side and rolled off at the high edge. On a separate 60-second CH2 capture, `iridium_detect.py` found 213 events with plausible 1-100 ms duration, spread over 39 frequency bins in the Iridium band (the configured local-floor threshold was +8 dB). The detector verdict was **Iridium probable**. These are received bursts, not a decoded Iridium message; a strong non-Iridium interferer cannot be ruled out solely by this detector.

See [ch2_iridium_band_sweep.log](./ch2_iridium_band_sweep.log), [the band sweep plot](./ch2_iridium_band_sweep.png), [the 60-second detector log](./ch2_iridium_detect_60s.log), and [the spectrogram](./ch2_iridium_detect_60s.png).

### CH1 confirmation attempt

A 30-second CH1 capture was made with the Iridium center LO at 1621.25 MHz and analyzed over 1616-1626.5 MHz. It contained no burst with a plausible Iridium duration (0 plausible bursts; one short event was rejected), so **Iridium reception on CH1 was not confirmed** in this test. This does not by itself prove the CH1 RF path cannot receive Iridium: the antenna, pointing/sky view, and CH1's frequency response affect the result. The capture used the Iridium profile's CH1 high-band LNA path.

See [ch1_iridium_detect_30s.log](./ch1_iridium_detect_30s.log) and [ch1_iridium_detect_30s.png](./ch1_iridium_detect_30s.png).

## CH1 tuning and response from 1560 to 1640 MHz

CH1 was swept across the requested range in 2 MHz steps using its high-band LNA input, 24 MHz sampling, and the 8.7 MHz IF filter. The LO was programmed throughout 1560-1640 MHz. At PGA gain 25 the ADC was heavily clipped from 1560 through approximately 1620 MHz, so that pass cannot be used to compare signal levels. At PGA gain 5 there was measurable response above the quantization floor mainly around 1576-1614 MHz; response dropped to the measurement floor above about 1616 MHz and was at the floor at 1640 MHz.

This establishes that the LO can be tuned over the requested range, but does **not** establish useful RF sensitivity over the whole range. With the current antenna/front-end, the usable response observed above the floor is concentrated near the GNSS L1 region, and the test provides no evidence of reception at 1640 MHz. CH1 should not be assumed suitable for signals above its measured response band without an appropriate antenna/front-end and calibrated RF source.

See [the gain-25 sweep log](./ch1_sweep_1560_1640_gain25_bw8_7.log), [gain-25 plot](./ch1_sweep_1560_1640_gain25_bw8_7.png), [the lower-gain sweep log](./ch1_sweep_1560_1640_gain5_bw8_7.log), and [lower-gain plot](./ch1_sweep_1560_1640_gain5_bw8_7.png).

## GPS L1 carrier-phase check

The simultaneous CH1/CH2 capture used `INT8X2`, 24 MHz, and 1575.42 MHz LO. Four seconds beginning one second into the capture were evaluated for each candidate:

| Channel | PRN | Prompt SNR (1 ms) | Residual phase RMS | 10 Hz PLI | Assessment |
|---|---:|---:|---:|---:|---|
| CH2 | 32 | 10.6 dB | 203.9 deg | 0.55 | Marginal signal; not phase-locked |
| CH2 | 31 | 8.2 dB | 336.2 deg | 0.13 | Not phase-locked |
| CH2 | 17 | 5.6 dB | 520.1 deg | 0.00 | Not phase-locked |
| CH1 | 32 | 5.9 dB | 517.0 deg | 0.01 | Not phase-locked |

The `+77.97 Hz/s` fit reported for CH2 PRN 32 is **not a valid TCXO drift estimate**: the phase residual is far beyond the script's lock range and the other candidates do not produce a consistent measurement. The PRN 31 and 17 drift fits are likewise invalid. No TCXO calibration or permanent frequency correction is justified by this capture.

See the `*_tcxo_phase_*.log` files and matching PNG plots in this folder.

## Warmed indoor repeat

The board was left powered for 20 minutes, then a second 10-second capture was made with the antenna still on CH2 indoors, pointing toward the sky. Over an 8-second phase check, PRN 32 measured 10.3 dB prompt SNR, 518.8 deg residual RMS, and 0.18 PLI. The carrier did not stay locked, so the fitted `+96.34 Hz/s` is also not a TCXO measurement. This confirms that detecting/acquiring a satellite indoors is not sufficient for a reliable carrier-phase stability test in this setup.

See [indoor_ch2_tcxo_phase_prn32.log](./indoor_ch2_tcxo_phase_prn32.log) and [indoor_ch2_tcxo_phase_prn32.png](./indoor_ch2_tcxo_phase_prn32.png).

## Next measurement

For a conclusive TCXO check, repeat with the antenna in a clear outdoor sky view if available, leave it on CH2, and keep the board and antenna stationary. The board is already warm; a useful result needs at least one strong, continuously tracked satellite and consistent drift across several satellites. Until then, the TCXO status remains undetermined.
