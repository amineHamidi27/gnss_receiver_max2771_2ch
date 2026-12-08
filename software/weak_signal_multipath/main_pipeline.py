#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - Weak Signal & Multipath Mitigation Lab

"""
Complete Post-Processing GNSS Weak Signal Acquisition & Multipath Mitigation Pipeline
Executes long coherent acquisition, MEDLL multi-correlator tracking, and outputs
clean pseudoranges, carrier phases, and multipath mitigation metrics.
"""

import argparse
import os
import sys
import time
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ca_code import C_LIGHT, CHIP_RATE, F_L1, CODE_LENGTH
from acquisition import WeakSignalAcquisitionEngine, AcquisitionResult
from tracking import SatelliteTracker, TrackingEpochData
from pvt import PvtSolver, PseudorangeMeasurement

def load_gnss_raw_samples(file_path: str,
                          num_samples: int,
                          offset_samples: int = 0,
                          fmt: str = "int8x2") -> np.ndarray:
    """
    Loads raw GNSS samples from disk into a 1D complex64 NumPy array.
    Supports:
    - 'int8x2' : Interleaved signed 8-bit I and Q (PocketSDR/MAX2771 standard: I - j*Q)
    - 'int8'   : Real-sampling signed 8-bit
    - 'uint8'  : Unsigned 8-bit I and Q (RTL-SDR: I, Q in [0, 255])
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Recording file not found: {file_path}")

    if fmt == "int8x2":
        bytes_per_sample = 2
        offset_bytes = offset_samples * bytes_per_sample
        raw = np.fromfile(file_path, dtype=np.int8, count=2 * num_samples, offset=offset_bytes)
        if len(raw) < 2 * num_samples:
            num_samples = len(raw) // 2
            raw = raw[:2 * num_samples]
        # PocketSDR / MAX2771 convention: I - 1j*Q
        samples = (raw[0::2].astype(np.float32) - 1j * raw[1::2].astype(np.float32)).astype(np.complex64)

    elif fmt == "uint8":
        bytes_per_sample = 2
        offset_bytes = offset_samples * bytes_per_sample
        raw = np.fromfile(file_path, dtype=np.uint8, count=2 * num_samples, offset=offset_bytes)
        if len(raw) < 2 * num_samples:
            num_samples = len(raw) // 2
            raw = raw[:2 * num_samples]
        # Zero-center uint8 around 127.5
        i_data = (raw[0::2].astype(np.float32) - 127.5)
        q_data = (raw[1::2].astype(np.float32) - 127.5)
        samples = (i_data + 1j * q_data).astype(np.complex64)

    elif fmt == "int8":
        offset_bytes = offset_samples
        raw = np.fromfile(file_path, dtype=np.int8, count=num_samples, offset=offset_bytes)
        samples = raw.astype(np.float32).astype(np.complex64)

    else:
        raise ValueError(f"Unsupported format: {fmt}")

    return samples

def plot_pipeline_diagnostics(acq_res: AcquisitionResult,
                              tracker: SatelliteTracker,
                              output_png: str):
    """
    Plots a 4-panel diagnostic figure:
    1. 2D Acquisition Cross-Ambiguity Function (Doppler vs Code Phase)
    2. MEDLL Multi-Correlator Bank: Measured Correlation vs Reconstructed LOS + Multipath
    3. Tracking Loop Telemetry: C/N0 & Doppler stability
    4. Multipath Pseudorange Bias Mitigation (meters of error eliminated)
    """
    fig = plt.figure(figsize=(18, 12), facecolor="#0e1117")
    plt.rcParams.update({'text.color': 'white', 'axes.labelcolor': 'white',
                         'xtick.color': 'white', 'ytick.color': 'white'})
    gs = fig.add_gridspec(2, 2, hspace=0.32, wspace=0.25)

    # Panel 1: Acquisition 2D CAF Surface
    ax1 = fig.add_subplot(gs[0, 0])
    if acq_res.grid is not None and acq_res.doppler_bins is not None:
        caf_db = 10.0 * np.log10(acq_res.grid / np.median(acq_res.grid) + 1e-12)
        n_dop, n_code = caf_db.shape
        t_chips = np.linspace(0, CODE_LENGTH, n_code)
        extent = [0, CODE_LENGTH, acq_res.doppler_bins[0], acq_res.doppler_bins[-1]]
        im1 = ax1.imshow(caf_db, extent=extent, aspect="auto", origin="lower", cmap="magma")
        ax1.set_title(f"Weak Signal Acquisition — GPS PRN {acq_res.prn} (Peak SNR = {acq_res.peak_metric:.1f})",
                      fontweight="bold")
        ax1.set_xlabel("Code Phase (chips)")
        ax1.set_ylabel("Doppler Shift (Hz)")
        ax1.axvline(acq_res.code_phase_chips, color="#00ffcc", ls="--", lw=1.2, label=f"Phase: {acq_res.code_phase_chips:.2f} chips")
        ax1.axhline(acq_res.doppler_hz, color="#ff0055", ls="--", lw=1.2, label=f"Doppler: {acq_res.doppler_hz:+.1f} Hz")
        ax1.legend(loc="upper right", facecolor="#1a1c23", edgecolor="gray")
        cb1 = plt.colorbar(im1, ax=ax1)
        cb1.set_label("Relative Power (dB)", color="white")
        cb1.ax.tick_params(colors="white")

    # Panel 2: MEDLL Multi-Correlator Profile
    ax2 = fig.add_subplot(gs[0, 1])
    if tracker.history and tracker.medll is not None:
        # Take the average or latest converged epoch
        last_epoch = tracker.history[-1]
        taps = tracker.medll.taps_chips

        if last_epoch.correlator_profile_mag is not None:
            raw_mag = last_epoch.correlator_profile_mag / np.max(last_epoch.correlator_profile_mag)
            ax2.plot(taps, raw_mag, 'o-', color='#ffaa00', lw=2.0, label="Measured Correlator Bank")

            # Ideal triangle without multipath
            ideal_los = np.maximum(0.0, 1.0 - np.abs(taps - last_epoch.medll_direct_delay_chips))
            ax2.plot(taps, ideal_los, '--', color='#00ffcc', lw=2.0, label="MEDLL Estimated LOS (Pure Direct)")

            # Plot estimated multipath ray locations if any
            for idx, r_delay_m in enumerate(last_epoch.multipath_delays_m):
                r_delay_chips = r_delay_m / (C_LIGHT / CHIP_RATE)
                ax2.axvline(last_epoch.medll_direct_delay_chips + r_delay_chips,
                            color='#ff0055', ls=':', lw=1.5,
                            label=f"Multipath Ray #{idx+1} (+{r_delay_m:.1f} m)")

            ax2.set_title(f"MEDLL Multi-Correlator Decomposition (Epoch {last_epoch.epoch_ms})", fontweight="bold")
            ax2.set_xlabel("Correlator Tap Offset (chips)")
            ax2.set_ylabel("Normalized Amplitude")
            ax2.grid(True, ls=":", alpha=0.3)
            ax2.legend(loc="upper right", facecolor="#1a1c23", edgecolor="gray")

    # Panel 3: Tracking Loop Telemetry (C/N0 & Doppler)
    ax3 = fig.add_subplot(gs[1, 0])
    times_ms = [e.epoch_ms for e in tracker.history]
    cn0_vals = [e.cn0_dbhz for e in tracker.history]
    dop_vals = [e.doppler_hz for e in tracker.history]

    ax3.plot(times_ms, cn0_vals, color="#00ffcc", lw=1.8, label="Estimated C/N0 (dB-Hz)")
    ax3.set_title(f"Tracking Loop Stability — GPS PRN {tracker.prn}", fontweight="bold")
    ax3.set_xlabel("Epoch Time (ms)")
    ax3.set_ylabel("C/N0 (dB-Hz)", color="#00ffcc")
    ax3.grid(True, ls=":", alpha=0.3)

    ax3_twin = ax3.twinx()
    ax3_twin.plot(times_ms, dop_vals, color="#ff77aa", lw=1.5, ls="--", label="Doppler (Hz)")
    ax3_twin.set_ylabel("Carrier Doppler (Hz)", color="#ff77aa")
    ax3_twin.tick_params(colors="#ff77aa")

    # Panel 4: Multipath Error Mitigation
    ax4 = fig.add_subplot(gs[1, 1])
    chip_m = C_LIGHT / CHIP_RATE
    # Comparison: Standard DLL error vs MEDLL direct error
    std_errors_m = [e.dll_discriminator_chips * chip_m for e in tracker.history]
    medll_bias_m = [e.medll_direct_delay_chips * chip_m for e in tracker.history]

    ax4.plot(times_ms, std_errors_m, color="#ff4444", lw=1.5, label="Standard Early-Minus-Late Error (Distorted by Multipath)")
    ax4.plot(times_ms, medll_bias_m, color="#00ffcc", lw=2.0, label="MEDLL Estimated LOS Correction (Multipath-Free)")
    ax4.axhline(0, color="gray", ls="--", alpha=0.5)

    ax4.set_title("Multipath Bias Elimination in Pseudorange Domain", fontweight="bold")
    ax4.set_xlabel("Epoch Time (ms)")
    ax4.set_ylabel("Pseudorange Correction (meters)")
    ax4.grid(True, ls=":", alpha=0.3)
    ax4.legend(loc="upper right", facecolor="#1a1c23", edgecolor="gray")

    fig.suptitle(f"GNSS Weak Signal & MEDLL Multipath Mitigation Lab — PRN {tracker.prn}",
                 fontsize=15, fontweight="bold", color="white", y=0.98)
    plt.savefig(output_png, dpi=130, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close()
    print(f"[+] Diagnostic figure saved: {output_png}")


def run_pipeline(args):
    print("=" * 75)
    print("  GNSS Weak Signal Acquisition & MEDLL Multipath Mitigation Lab")
    print("=" * 75)
    print(f"[*] Input recording : {args.input}")
    print(f"[*] Sampling rate   : {args.fs / 1e6:.3f} MHz, IF = {args.if_freq / 1e6:.3f} MHz, Format: {args.format}")
    print(f"[*] Acquisition     : T_coh = {args.t_coh_ms} ms, N_ncoh = {args.n_ncoh} blocks (Total dwell = {args.t_coh_ms * args.n_ncoh} ms)")
    print(f"[*] Tracking        : Duration = {args.track_dur_s:.2f} s, MEDLL = {'ENABLED' if args.enable_medll else 'DISABLED'}")

    os.makedirs(args.output_dir, exist_ok=True)

    # 1. Initialize Acquisition Engine
    acq_engine = WeakSignalAcquisitionEngine(
        fs=args.fs,
        if_freq=args.if_freq,
        t_coh_ms=args.t_coh_ms,
        n_ncoh=args.n_ncoh,
        doppler_range_hz=args.doppler_span,
        detection_threshold=args.acq_threshold
    )

    # Read required samples for acquisition
    acq_samples_needed = acq_engine.total_samples_needed
    print(f"\n[1/4] Reading {acq_samples_needed} samples for weak signal acquisition...")
    acq_signal = load_gnss_raw_samples(args.input, acq_samples_needed,
                                      offset_samples=int(args.toff * args.fs),
                                      fmt=args.format)

    # 2. Acquire Satellites
    prn_candidates = [int(p.strip()) for p in args.prns.split(",")] if args.prns else list(range(1, 33))
    print(f"[2/4] Scanning PRNs {prn_candidates} with long coherent integration...")

    acquired_results: List[AcquisitionResult] = []
    for prn in prn_candidates:
        res = acq_engine.search_satellite(acq_signal, prn, save_grid=(prn == prn_candidates[0]))
        if res.acquired:
            print(f"   >>> PRN {prn:02d} DETECTED! Doppler: {res.doppler_hz:+6.1f} Hz | "
                  f"Code Phase: {res.code_phase_chips:6.2f} chips | Metric: {res.peak_metric:5.2f} | "
                  f"C/N0: ~{res.estimated_cn0_dbhz:4.1f} dB-Hz")
            acquired_results.append(res)

    if not acquired_results:
        print("[-] No satellites acquired above threshold. Try increasing --n-ncoh or lowering --acq-threshold.")
        return

    # 3. Tracking with MEDLL Multi-Correlator Bank
    print(f"\n[3/4] Launching tracking on {len(acquired_results)} acquired satellites...")
    track_samples_needed = int((args.track_dur_s + 0.1) * args.fs)
    track_signal = load_gnss_raw_samples(args.input, track_samples_needed,
                                        offset_samples=int(args.toff * args.fs),
                                        fmt=args.format)

    trackers: Dict[int, SatelliteTracker] = {}
    samples_per_ms = int(np.round(args.fs * 1e-3))
    total_epochs = int(args.track_dur_s * 1000)

    for acq_res in acquired_results:
        tracker = SatelliteTracker(
            prn=acq_res.prn,
            init_doppler_hz=acq_res.doppler_hz,
            init_code_phase_chips=acq_res.code_phase_chips,
            fs=args.fs,
            if_freq=args.if_freq,
            enable_medll=args.enable_medll,
            medll_num_correlators=args.medll_taps,
            medll_span_chips=args.medll_span
        )
        trackers[acq_res.prn] = tracker

    # Run epoch-by-epoch tracking
    t0_track = time.time()
    for ep in range(total_epochs):
        offset = ep * samples_per_ms
        epoch_slice = track_signal[offset:offset + samples_per_ms]

        for prn, tracker in trackers.items():
            tracker.process_epoch(epoch_slice)

        if ep > 0 and ep % 500 == 0:
            print(f"    -> Tracked {ep} ms / {total_epochs} ms...")

    track_time = time.time() - t0_track
    print(f"[+] Tracking completed: {total_epochs} epochs in {track_time:.2f} s ({total_epochs / track_time:.0f} epochs/s)")

    # 4. Output Data & Diagnostic Plots
    print(f"\n[4/4] Exporting telemetry and generating diagnostic visualizations...")
    pvt_solver = PvtSolver()
    measurements = pvt_solver.extract_measurements({prn: trk.history for prn, trk in trackers.items()})

    # Save pseudorange & multipath CSV
    csv_path = os.path.join(args.output_dir, "multipath_and_pseudoranges.csv")
    with open(csv_path, "w") as f:
        f.write("epoch_ms,time_s,prn,pseudorange_m,carrier_phase_cycles,doppler_hz,cn0_dbhz,medll_mitigated_bias_m,num_multipath_rays\n")
        for m in measurements:
            f.write(f"{m.epoch_ms},{m.time_s:.3f},{m.prn},{m.pseudorange_m:.3f},"
                    f"{m.carrier_phase_cycles:.3f},{m.doppler_hz:.2f},{m.cn0_dbhz:.1f},"
                    f"{m.medll_multipath_bias_m:.3f},0\n")
    print(f"[+] Measurement CSV written: {csv_path}")

    # Plot figure for the primary satellite
    primary_prn = acquired_results[0].prn
    primary_acq = acquired_results[0]
    # Re-run acquisition with grid saved for plotting
    primary_acq = acq_engine.search_satellite(acq_signal, primary_prn, save_grid=True)
    fig_path = os.path.join(args.output_dir, f"medll_multipath_diagnostic_prn{primary_prn}.png")
    plot_pipeline_diagnostics(primary_acq, trackers[primary_prn], fig_path)

    print("\n" + "=" * 75)
    print("  Processing Complete! Summary of Extracted Measurements:")
    print("=" * 75)
    for prn, trk in trackers.items():
        if trk.history:
            avg_cn0 = np.mean([e.cn0_dbhz for e in trk.history[-200:]])
            avg_dop = np.mean([e.doppler_hz for e in trk.history[-200:]])
            max_mp_bias = np.max([np.abs(e.medll_direct_delay_chips * (C_LIGHT / CHIP_RATE)) for e in trk.history[-200:]])
            print(f"  * GPS PRN {prn:02d} : Average C/N0 = {avg_cn0:4.1f} dB-Hz | "
                  f"Doppler = {avg_dop:+6.1f} Hz | Max Multipath Bias Mitigated = {max_mp_bias:5.2f} m")

    print(f"\nAll artifacts available in: {args.output_dir}")


def main():
    parser = argparse.ArgumentParser(description="Post-Processing GNSS Weak Signal & MEDLL Multipath Mitigation")
    parser.add_argument("--input", required=True, help="Path to raw GNSS IF/IQ file (.bin, .dat)")
    parser.add_argument("--fs", type=float, default=12.0e6, help="Sampling frequency in Hz (default: 12 MHz)")
    parser.add_argument("--if-freq", type=float, default=0.0, help="Intermediate frequency in Hz (default: 0.0 for zero-IF I/Q)")
    parser.add_argument("--format", choices=["int8x2", "uint8", "int8"], default="int8x2",
                        help="Raw sample format (default: int8x2 for PocketSDR/MAX2771)")
    parser.add_argument("--toff", type=float, default=0.0, help="Start offset in seconds (default: 0.0)")
    parser.add_argument("--t-coh-ms", type=int, default=10, help="Coherent integration time in ms for weak signals (default: 10 ms)")
    parser.add_argument("--n-ncoh", type=int, default=10, help="Number of non-coherent blocks (default: 10 blocks, total dwell = 100 ms)")
    parser.add_argument("--doppler-span", type=float, default=5000.0, help="Doppler search range in +/- Hz (default: 5000 Hz)")
    parser.add_argument("--acq-threshold", type=float, default=2.2, help="Peak-to-average detection threshold (default: 2.2)")
    parser.add_argument("--prns", default="29,28,31,32,26", help="Comma-separated list of PRNs to search (or empty for all 32)")
    parser.add_argument("--track-dur-s", type=float, default=1.5, help="Tracking duration in seconds (default: 1.5 s)")
    parser.add_argument("--enable-medll", action="store_true", default=True, help="Enable MEDLL multi-correlator multipath mitigation")
    parser.add_argument("--medll-taps", type=int, default=17, help="Number of correlator taps in MEDLL bank (default: 17)")
    parser.add_argument("--medll-span", type=float, default=1.2, help="Correlator bank span in chips (default: +/- 1.2 chips)")
    parser.add_argument("--output-dir", default="software/weak_signal_multipath/results", help="Directory for output figures & CSVs")

    args = parser.parse_args()
    run_pipeline(args)


if __name__ == "__main__":
    main()
