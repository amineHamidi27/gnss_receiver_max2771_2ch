# Post-Processing GNSS Weak Signal Acquisition & Multipath Mitigation Lab

A modular, high-performance Python framework for post-processing raw GNSS IF/IQ recordings, featuring **long coherent weak signal acquisition** and **MEDLL (Multipath Estimating Delay Lock Loop)** multi-correlator mitigation.

---

## 1. Architecture & Pipeline Overview

```
                        ┌──────────────────────────────────────────────┐
                        │        Raw GNSS Recording (.bin / .dat)      │
                        │    (INT8X2 MAX2771 / UINT8 RTL-SDR / INT8)   │
                        └──────────────────────┬───────────────────────┘
                                               │
                                               ▼
                        ┌──────────────────────────────────────────────┐
                        │         Weak Signal Acquisition Engine       │
                        │  - Long Coherent Integration (T_coh >= 10 ms)│
                        │  - Non-Coherent Block Combining (N_ncoh)     │
                        │  - Half-Bit Navigation Transition Resilience │
                        └──────────────────────┬───────────────────────┘
                                               │ Acquired (PRN, f_d, tau_0)
                                               ▼
                        ┌──────────────────────────────────────────────┐
                        │      Multi-Correlator MEDLL Tracking         │
                        │  - Costas PLL (BPSK Bit Invariant)           │
                        │  - Multi-Correlator Bank (17 taps, +/-1.2 ch)│
                        │  - Sequential Maximum Likelihood Decomposer  │
                        │  - Direct Path (LOS) vs Multipath Isolation  │
                        └──────────────────────┬───────────────────────┘
                                               │ Cleaned Pseudoranges & Phases
                                               ▼
                        ┌──────────────────────────────────────────────┐
                        │            PVT & Telemetry Exporter          │
                        │  - Multipath Bias Elimination Metrics (m)    │
                        │  - Multipath Delay, Amplitude & Phase Log    │
                        │  - Clean Pseudoranges & Carrier Phases CSV   │
                        │  - 4-Panel High-Resolution Diagnostic Plots  │
                        └──────────────────────────────────────────────┘
```

---

## 2. Directory Structure

```
software/weak_signal_multipath/
├── ca_code.py           # GPS L1 C/A PRN Gold code generator & ideal correlation function
├── acquisition.py       # Weak signal acquisition engine (long coherent + M blocks)
├── medll.py             # MEDLL multi-correlator bank & Maximum Likelihood estimator
├── tracking.py          # Tracking loop (PLL Costas + MEDLL code discriminator)
├── pvt.py               # Pseudorange extraction & Least-Squares positioning
├── main_pipeline.py     # Main CLI entrypoint
├── README.md            # Technical documentation & usage instructions
└── results/             # Generated plots, CSV logs, and metrics
```

---

## 3. Mathematical Foundations

### A. Weak Signal Acquisition (Coherent + Non-Coherent Gain)
Standard GNSS acquisition integrates over a single $1\text{ ms}$ code epoch, limiting sensitivity to $C/N_0 \ge 38\text{ dB-Hz}$. For weak signals (indoor, foliage, urban canyon), the engine performs **coherent integration over $T_{\text{coh}} = 10\text{ ms}$ (half of a $20\text{ ms}$ navigation bit)**, combined non-coherently over $N_{\text{ncoh}} = 10$ blocks (total dwell time $100\text{ ms}$):

$$S_{\text{CAF}}(\tau, f_d) = \frac{1}{N_{\text{ncoh}}} \sum_{m=0}^{N_{\text{ncoh}}-1} \left| \mathcal{F}^{-1} \left\{ \mathcal{F}\left\{ s_m(t) e^{-j 2\pi f_d t} \right\} \cdot \mathcal{F}^*\left\{ c(\tau) \right\} \right\} \right|^2$$

* **Coherent Processing Gain**: $G_{\text{coh}} = 10 \log_{10}(T_{\text{coh}} / 1\text{ ms}) = 10\text{ dB}$.
* **Bit Transition Resilience**: Limiting $T_{\text{coh}} \le 10\text{ ms}$ guarantees that at most one half of a navigation bit can undergo a sign flip, preventing total destructive cancellation.

### B. MEDLL (Multipath Estimating Delay Lock Loop)
In standard tracking, multipath reflections distort the triangular correlation peak, causing the conventional Early-Minus-Late (E-L) discriminator to track a biased zero-crossing (up to $50\text{ m}$ of error).

MEDLL samples the correlation function across a **bank of $M = 17$ correlators** spanning $\tau \in [-1.2, +1.2]\text{ chips}$. It models the incoming vector $\mathbf{y} \in \mathbb{C}^M$ as:

$$\mathbf{y}(\boldsymbol{\tau}) = \alpha_0 e^{j\phi_0} \boldsymbol{\Lambda}(\boldsymbol{\tau} - \tau_0) + \sum_{k=1}^K \alpha_k e^{j\phi_k} \boldsymbol{\Lambda}(\boldsymbol{\tau} - \tau_k) + \mathbf{n}$$

1. **Step 1**: Initial estimate of dominant LOS ray $(\hat{\alpha}_0, \hat{\tau}_0, \hat{\phi}_0)$.
2. **Step 2**: Calculate residual $\mathbf{r} = \mathbf{y} - \hat{\alpha}_0 e^{j\hat{\phi}_0} \boldsymbol{\Lambda}(\boldsymbol{\tau} - \hat{\tau}_0)$.
3. **Step 3**: Estimate secondary multipath reflection $(\hat{\alpha}_1, \hat{\tau}_1, \hat{\phi}_1)$ on delayed side ($\tau_1 > \tau_0$).
4. **Step 4**: Subtract all multipath contributions from the original measurement and re-estimate the purified Line-Of-Sight delay $\hat{\tau}_0$.
5. **Step 5**: The purified LOS delay $\hat{\tau}_0$ drives the code loop filter, eliminating the multipath pseudorange envelope bias.

---

## 4. Usage Instructions

### Running on your MAX2771 / PocketSDR Recordings

```bash
python3 software/weak_signal_multipath/main_pipeline.py \
    --input data/radar_261016_202348/radar_ref_ch1.bin \
    --fs 12e6 \
    --if-freq 0.0 \
    --format int8x2 \
    --t-coh-ms 10 \
    --n-ncoh 10 \
    --prns 29,28,31,32 \
    --track-dur-s 1.5 \
    --enable-medll \
    --output-dir software/weak_signal_multipath/results
```

### Running on 24 MHz Dual-Channel Recordings
```bash
python3 software/weak_signal_multipath/main_pipeline.py \
    --input data/acq_261012/ch1_L1_12MHz_245s.bin \
    --fs 12e6 \
    --if-freq 0.0 \
    --format int8x2 \
    --track-dur-s 2.0
```

### Running on RTL-SDR 2.048 MHz Captures
```bash
python3 software/weak_signal_multipath/main_pipeline.py \
    --input data/sample_ion_rtl_20mb.bin \
    --fs 2.048e6 \
    --if-freq 0.0 \
    --format uint8 \
    --prns 5,13,15,20,21,28,30
```

---

## 5. Generated Outputs

* **Diagnostic Figures**: `results/medll_multipath_diagnostic_prn<X>.png`
  * 2D CAF Weak Signal Acquisition Surface (Doppler vs Code Phase)
  * Multi-Correlator Bank Decomposition (Measured Profile vs Pure LOS vs Multipath Ray)
  * Tracking Loop Stability (Carrier Doppler & $C/N_0$ evolution)
  * Multipath Pseudorange Bias Elimination in meters
* **Telemetry CSV**: `results/multipath_and_pseudoranges.csv`
  * Per-epoch pseudorange ($m$), carrier phase (cycles), Doppler ($\text{Hz}$), $C/N_0$ ($\text{dB-Hz}$), and eliminated multipath bias ($m$).
