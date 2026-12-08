#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Quasi-direct geolocation (QDG) of a CW emitter from one moving receiver - simulation.

Re-implements the method of G. Pojani, J. Tegedor, J. Fortuny-Guasch, "Low-Complexity Direct
Geolocation of Terrestrial GNSS Jammers from Low Earth Orbit", arXiv:2606.22751 (EuGRD 2026 talk):
  1. STFT of the I/Q samples (Hann, 50 % overlap, df ~ 10 Hz)                      (paper eq. 9)
  2. compression: keep only the bins above a CFAR noise threshold                  (eq. 11)
  3. grid search in the position domain, the STFT used as a look-up table:
       1 antenna : Doppler matching   E1(p) = sum_acq sum_m |Y0[m, n(p)[m]]|^2
       2 antennas: + interferometry   E2(p) = sum_acq |sum_m Y0 Y1*[m, n(p)[m]] e^{-j dphi(p)[m]}|^2   (eq. 15)
     n(p)[m] = bin of the Doppler predicted for an emitter at p, dphi = predicted phase difference
     between the antennas (-2 pi f (rho0 - rho1) / c).
Compared with the classic two-step: FOA (frequency of the peak) per STFT frame, then least squares.

Scenario (like OPS-SAT PRETTY at Jammertest 2025): circular orbit, 27 acquisitions of 1 s every 9 s,
a CW emitter on the ground, two antennas on the satellite with an along-track baseline. Simplifications:
spherical Earth, no Earth rotation (same model for the simulation and the estimator), LO offset known to
8 Hz rms (paper: residual ~8 Hz rms), the uncalibrated phase between the antennas is unknown.

Single pass, Doppler only: the position is ambiguous left / right of the ground track (mirror peak, paper
Fig. 3). Errors are measured after folding the estimate onto the emitter's side of the track.

Usage: python3 qdg_sim.py [trials] [--map]     (--map: SNR map of one trial in qdg_map.png)
"""
import sys
import numpy as np

C = 299792458.0
R_E = 6371e3
GM = 3.986004418e14

# ---------------- scenario ----------------
F_TX = 1626.27e6           # Hz (Iridium-band CW; the method does not depend on it much)
FS = 125e3                 # complex samples/s after decimation (covers +/- 40 kHz of Doppler)
DF = 10.0                  # STFT frequency resolution (Hz)
NW = int(FS / DF)          # window = FFT size (12500)
HOP = NW // 2              # 50 % overlap -> dt = 50 ms
T_ACQ = 1.0                # s per acquisition
N_ACQ = 27
ACQ_STEP = 9.0             # s between acquisitions
ALT = 780e3                # m (Iridium altitude)
CROSS = 400e3              # m, ground distance of the emitter from the ground track
BASE = 0.06                # m, antenna baseline (our two patches are ~6 cm apart, 0.33 lambda)
PFA = 1e-3
LO_SIGMA = 8.0             # Hz rms, residual LO offset knowledge

LAT0, LON0 = 45.0, 5.0     # emitter truth (arbitrary test point)


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def llh_vec(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.array([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


E0 = llh_vec(LAT0, LON0)                       # emitter unit vector
EAST = unit(np.cross([0, 0, 1.0], E0))
NORTH = np.cross(E0, EAST)
P_TX = R_E * E0

# orbit: ground track heading north, closest approach CROSS metres west of the emitter at t = 0
_a = CROSS / R_E
G_U = np.cos(_a) * E0 - np.sin(_a) * EAST
G_W = unit(NORTH - (NORTH @ G_U) * G_U)
R_ORB = R_E + ALT
OMEGA = np.sqrt(GM / R_ORB ** 3)


def sat_pv(t):
    """Satellite position and velocity (ECEF, no Earth rotation), t in s (array)."""
    t = np.asarray(t, float)[..., None]
    p = R_ORB * (np.cos(OMEGA * t) * G_U + np.sin(OMEGA * t) * G_W)
    v = R_ORB * OMEGA * (-np.sin(OMEGA * t) * G_U + np.cos(OMEGA * t) * G_W)
    return p, v


def antenna_pos(t, i):
    """Position of antenna i (0 front, 1 behind, along-track baseline)."""
    p, v = sat_pv(t)
    return p - i * BASE * unit(v)


T_START = -(N_ACQ - 1) / 2 * ACQ_STEP + np.arange(N_ACQ) * ACQ_STEP   # acquisition start times
N_FR = (int(FS * T_ACQ) - NW) // HOP + 1                                # STFT frames per acquisition
T_FR = T_START[:, None] + (np.arange(N_FR) * HOP + NW / 2) / FS          # frame centre times (acq, m)


# ---------------- signal ----------------
def simulate(cn0_db, dlo, rng):
    """I/Q of the two antennas, per acquisition: (N_ACQ, 2, K) complex64."""
    K = int(FS * T_ACQ)
    sig2 = FS / 10 ** (cn0_db / 10)          # noise variance per complex sample, carrier amplitude 1
    ph_rx = rng.uniform(0, 2 * np.pi)        # uncalibrated phase between the antennas
    out = np.empty((N_ACQ, 2, K), np.complex64)
    for a, t0 in enumerate(T_START):
        t = t0 + np.arange(K) / FS
        for i in range(2):
            rho = np.linalg.norm(antenna_pos(t, i) - P_TX, axis=-1)
            ph = -2 * np.pi * F_TX * rho / C + 2 * np.pi * dlo * t + i * ph_rx
            n = np.sqrt(sig2 / 2) * (rng.standard_normal(K) + 1j * rng.standard_normal(K))
            out[a, i] = np.exp(1j * ph) + n
    return out


def stft(x):
    """(..., K) -> (..., N_FR, NW), Hann window, hop NW/2 (paper eq. 9)."""
    w = np.hanning(NW).astype(np.float32)
    idx = np.arange(N_FR)[:, None] * HOP + np.arange(NW)[None, :]
    return np.fft.fft(x[..., idx] * w, axis=-1).astype(np.complex64)


def compress(Z):
    """Zero the bins below the CFAR threshold (eq. 11). Returns the kept fraction."""
    P = np.abs(Z) ** 2
    mean_noise = np.median(P) / np.log(2)    # |Z|^2 of noise ~ exponential: median = mean ln 2
    keep = P > -mean_noise * np.log(PFA)
    Z[~keep] = 0
    return keep.mean()


# ---------------- grid model ----------------
def ground_points(cx, cy, half, step):
    """Grid of ground points around (cx, cy) metres east / north of the truth: (G, 3) ECEF, (G, 2) en."""
    g = np.arange(-half, half + step / 2, step)
    X, Y = np.meshgrid(cx + g, cy + g)
    en = np.c_[X.ravel(), Y.ravel()]
    q = P_TX + en[:, :1] * EAST + en[:, 1:] * NORTH
    return R_E * unit(q), en


# geometry of each frame, precomputed (antenna 0 and 1 positions, velocity)
_P0, _V = sat_pv(T_FR.ravel())
_P1 = _P0 - BASE * unit(_V)


def predict(P, dlo_model):
    """For grid points P (G, 3): Doppler-bin index (G, F) and antenna phase difference (G, F)."""
    r = _P0[None] - P[:, None]                       # (G, F, 3)
    rho0 = np.linalg.norm(r, axis=-1)
    fd = -F_TX / C * np.einsum('gfk,fk->gf', r, _V) / rho0 + dlo_model
    n = np.rint(fd / DF).astype(np.int64) % NW
    rho1 = np.linalg.norm(_P1[None] - P[:, None], axis=-1)
    dphi = -2 * np.pi * F_TX * (rho0 - rho1) / C
    return n, fd, dphi


def costs(P, Y0, Y01, foa, foa_ok, dlo_model):
    """Cost of each grid point for: QDG 1 antenna, QDG 2 antennas, two-step (higher = better)."""
    out = np.empty((3, len(P)))
    fr = np.arange(N_ACQ * N_FR)
    for s in range(0, len(P), 2048):
        n, fd, dphi = predict(P[s:s + 2048], dlo_model)
        y0 = Y0[fr[None], n]                                             # (G, F)
        out[0, s:s + 2048] = np.sum(np.abs(y0) ** 2, axis=1)
        y01 = (Y01[fr[None], n] * np.exp(-1j * dphi)).reshape(-1, N_ACQ, N_FR)
        out[1, s:s + 2048] = np.sum(np.abs(y01.sum(axis=2)) ** 2, axis=1)
        out[2, s:s + 2048] = -np.sum(((fd - foa[None]) ** 2)[:, foa_ok], axis=1)
    return out


def two_step_foa(Z0):
    """FOA per frame: peak bin of |Z0|^2 + parabolic interpolation; ok if the peak is above threshold."""
    P = np.abs(Z0.reshape(-1, NW)) ** 2
    k = np.argmax(P, axis=1)
    a, b, c = P[np.arange(len(k)), (k - 1) % NW], P[np.arange(len(k)), k], P[np.arange(len(k)), (k + 1) % NW]
    d = np.where(b > 0, 0.5 * (a - c) / np.where(a - 2 * b + c == 0, -1, a - 2 * b + c), 0)
    f = (k + d) * DF
    f = np.where(f > FS / 2, f - FS, f)
    return f, b > 0


LEVELS = ((300e3, 2e3), (6e3, 100.0), (300.0, 5.0))


def fold(en):
    """Reflect an estimate onto the emitter's side of the ground track (single-pass mirror ambiguity)."""
    p = R_E * unit(P_TX + en[0] * EAST + en[1] * NORTH)
    nrm = unit(np.cross(G_U, G_W))
    side_tx, side = P_TX @ nrm, p @ nrm
    if np.sign(side) != np.sign(side_tx):
        p = p - 2 * side * nrm
    return p


def run_trial(cn0, rng, want_map=False):
    dlo = rng.uniform(-3e3, 3e3)
    dlo_model = dlo + LO_SIGMA * rng.standard_normal()
    x = simulate(cn0, dlo, rng)
    Z = stft(x)                                   # (acq, ant, m, n)
    kept = 0.5 * (compress(Z[:, 0]) + compress(Z[:, 1]))
    Y0 = Z[:, 0].reshape(-1, NW)
    Y01 = (Z[:, 0] * Z[:, 1].conj()).reshape(-1, NW)
    foa, ok = two_step_foa(Z[:, 0])
    errs = []
    maps = None
    P, en = ground_points(0.0, 0.0, *LEVELS[0])            # coarse level: shared by the 3 methods
    c0 = costs(P, Y0, Y01, foa, ok, dlo_model)
    if want_map:
        maps = {m: (en, c0[m]) for m in range(3)}
    for meth in range(3):
        cx, cy = en[np.argmax(c0[meth])]
        for half, step in LEVELS[1:]:
            P2, en2 = ground_points(cx, cy, half, step)
            cx, cy = en2[np.argmax(costs(P2, Y0, Y01, foa, ok, dlo_model)[meth])]
        errs.append(np.linalg.norm(fold((cx, cy)) - P_TX))
    return errs, kept, ok.mean(), maps


def save_map(maps):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = ["QDG 1 antenne (Doppler)", "QDG 2 antennes (+ interférométrie)", "2 étapes (FOA + MC)"]
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.6))
    for k in range(3):
        en, c = maps[k]
        n = int(np.sqrt(len(c)))
        c = c.reshape(n, n)
        c = (c - c.min()) / (np.ptp(c) or 1)
        ext = np.array([en[:, 0].min(), en[:, 0].max(), en[:, 1].min(), en[:, 1].max()]) / 1e3
        im = ax[k].imshow(10 * np.log10(c + 1e-6), origin="lower", extent=ext, vmin=-30, vmax=0, cmap="viridis")
        ax[k].plot(0, 0, "r+", ms=12)
        ax[k].set_title(names[k]); ax[k].set_xlabel("Est (km)"); ax[k].set_ylabel("Nord (km)")
        fig.colorbar(im, ax=ax[k], label="dB (normalisé)")
    fig.suptitle("Coût sur la grille ±300 km (croix rouge = émetteur ; trace au sol à 400 km à l'ouest)")
    fig.tight_layout()
    fig.savefig("qdg_map.png", dpi=110)


def main():
    trials = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 5
    rng = np.random.default_rng(7)
    el_min = np.degrees(np.arcsin(np.clip(np.einsum('fk,k->f', unit(_P0 - P_TX), E0), -1, 1))).min()
    print(f"orbit {ALT/1e3:.0f} km, emitter {CROSS/1e3:.0f} km from the ground track, min elevation {el_min:.1f} deg")
    print(f"{N_ACQ} x {T_ACQ:.0f} s every {ACQ_STEP:.0f} s, STFT {NW} pts (df {DF:.0f} Hz, dt {HOP/FS*1e3:.0f} ms), "
          f"{N_FR} frames/acq, baseline {BASE*100:.0f} cm")
    print(f"{'C/N0':>6} {'kept bins':>10} {'QDG 1 ant':>12} {'QDG 2 ant':>12} {'2-step':>12}   (median / worst error, m)")
    for cn0 in (15, 20, 25, 30, 40):
        E, K = [], []
        for _ in range(trials):
            e, kept, _, _ = run_trial(cn0, rng)
            E.append(e); K.append(kept)
        E = np.array(E)
        cell = lambda e: f"{np.median(e):6.0f}/{e.max():<6.0f}"
        print(f"{cn0:6d} {100*np.mean(K):9.3f}% {cell(E[:,0]):>12} {cell(E[:,1]):>12} {cell(E[:,2]):>12}")
    if "--map" in sys.argv:
        _, _, _, maps = run_trial(25, rng, want_map=True)
        save_map(maps)
        print("map: qdg_map.png")


if __name__ == "__main__":
    main()
