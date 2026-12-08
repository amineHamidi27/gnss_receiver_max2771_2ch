                #!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Live Spectrum Analyzer — FX2LP + MAX2771 + AD9851
Interactive controls:
  - Offset slider  : décale l'axe fréquence (correction LO / IF)
  - Zoom slider    : zoom centré sur l'offset choisi
  - LO slider      : modifie la fréquence AD9851 via commande USB VR_AD9851
  - Avg slider     : nombre de trames moyennées
  - Bouton Reset   : réinitialise la moyenne
  - Bouton Read REG: lit les registres MAX2771 CH1 et affiche
"""

import usb.core, usb.util
import numpy as np
import matplotlib
matplotlib.use('TkAgg')   # backend compatible sliders
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.widgets import Slider, Button
import threading, queue, struct, sys, time

# ─── Constantes ───────────────────────────────────────────────────────────────
VID         = 0x04b4
PID         = 0x1004
EP_IN       = 0x86          # Bulk IN
SAMP_RATE   = 24e6          # Hz
CENTER_F    = 1575.42e6     # GPS L1 (MHz, affichage)
CHUNK       = 65536         # bytes / transfer
NFFT        = 8192
USB_TO      = 1000          # ms

# Vendor request codes (usb_vendor.h)
VR_STAT     = 0x40
VR_REG_READ = 0x41
VR_AD9851   = 0x50
VR_START    = 0x44

# AD9851 — fréquence de sortie = tuning_word * fclk / 2^32
# fclk = 180 MHz (6x mode), donc pour 24 MHz : word = 24e6 * 2^32 / 180e6
AD9851_FCLK = 180e6

def freq_to_ad9851(f_hz: float) -> int:
    return int(round(f_hz * (2**32) / AD9851_FCLK)) & 0xFFFFFFFF

# ─── USB ──────────────────────────────────────────────────────────────────────
def open_device():
    dev = usb.core.find(idVendor=VID, idProduct=PID)
    if dev is None:
        print(f"[ERROR] {VID:04x}:{PID:04x} non trouvé. Flasher d'abord la firmware.")
        sys.exit(1)
    try: dev.set_configuration()
    except: pass
    try: usb.util.claim_interface(dev, 0)
    except: pass
    print(f"[OK] {VID:04x}:{PID:04x} — EP 0x{EP_IN:02x} @ {SAMP_RATE/1e6:.0f} MSPS")
    # S'assurer que le bulk transfer est actif
    try:
        dev.ctrl_transfer(0x40, VR_START, 0, 0, None, timeout=500)
    except: pass
    return dev

def usb_read_register(dev, channel: int, addr: int) -> int | None:
    """Lit un registre MAX2771 via VR_REG_READ (addr=wIndex[lo], channel=wIndex[hi])"""
    try:
        data = dev.ctrl_transfer(
            0xC0, VR_REG_READ,
            addr & 0xFF,            # wValue low = addr
            channel & 0xFF,         # wIndex low = channel
            4, timeout=500
        )
        if len(data) == 4:
            return struct.unpack('>I', bytes(data))[0]
    except Exception as e:
        print(f"[WARN] reg_read ch{channel} addr{addr}: {e}")
    return None

def usb_set_ad9851(dev, freq_hz: float):
    """Change la fréquence de l'AD9851 via VR_AD9851"""
    word = freq_to_ad9851(freq_hz)
    payload = struct.pack('>IB', word, 0x01)  # tuning word + mode byte
    try:
        dev.ctrl_transfer(0x40, VR_AD9851, 0, 0, payload, timeout=500)
        print(f"[AD9851] → {freq_hz/1e6:.3f} MHz  (word=0x{word:08X})")
    except Exception as e:
        print(f"[WARN] AD9851 write: {e}")

# ─── Capture thread ───────────────────────────────────────────────────────────
buf_q   = queue.Queue(maxsize=8)
running = threading.Event()
running.set()

def capture_thread(dev):
    err_count = 0
    while running.is_set():
        try:
            data = dev.read(EP_IN, CHUNK, timeout=USB_TO)
            if not buf_q.full():
                buf_q.put(bytes(data))
            err_count = 0
        except usb.core.USBTimeoutError:
            print("[WARN] Timeout USB")
            err_count += 1
        except usb.core.USBError as e:
            print(f"[ERR] USB: {e}")
            err_count += 1
        if err_count > 15:
            print("[FATAL] Trop d'erreurs, arrêt.")
            running.clear()

# ─── DSP ──────────────────────────────────────────────────────────────────────
psd_avg   = np.zeros(NFFT)
avg_count = [0]
AVG_N     = [8]

def process(raw: bytes) -> np.ndarray | None:
    samples = np.frombuffer(raw, dtype=np.int8).astype(np.float32)
    if len(samples) < 2: return None
    iq = samples[0::2] - 1j * samples[1::2]   # I - jQ: the MAX2771 spectrum is mirrored: Pocket SDR reads INT8X2 files as I - jQ (sdr_rcv.c, 'Q-inverted')
    n  = min(NFFT, len(iq))
    chunk = iq[:n]
    if n < NFFT:
        chunk = np.pad(chunk, (0, NFFT - n))
    win = np.blackman(NFFT)
    fft = np.fft.fftshift(np.fft.fft(chunk * win))
    psd = 20 * np.log10(np.abs(fft) / NFFT + 1e-10)
    n_avg = AVG_N[0]
    psd_avg[:] = (psd_avg * avg_count[0] + psd) / (avg_count[0] + 1)
    avg_count[0] = min(avg_count[0] + 1, n_avg)
    return psd_avg.copy()

# ─── Fréquences ───────────────────────────────────────────────────────────────
freq_base = np.fft.fftshift(np.fft.fftfreq(NFFT, d=1/SAMP_RATE)) / 1e6  # MHz

# ─── Figure ───────────────────────────────────────────────────────────────────
fig = plt.figure(figsize=(14, 9), facecolor='#0d1117')
fig.suptitle(
    f'Analyseur de Spectre Live — FX2LP + MAX2771  |  Fs = {SAMP_RATE/1e6:.0f} MSPS  |  GPS L1 = {CENTER_F/1e6:.2f} MHz',
    color='#e6edf3', fontsize=11, fontweight='bold'
)

# Layout: spectre haut, waterfall bas, sliders à droite
gs = fig.add_gridspec(3, 1, left=0.08, right=0.72, hspace=0.35,
                      top=0.92, bottom=0.06,
                      height_ratios=[2, 1.5, 0.01])
ax1 = fig.add_subplot(gs[0])   # Spectre
ax2 = fig.add_subplot(gs[1])   # Waterfall

for ax in (ax1, ax2):
    ax.set_facecolor('#161b22')
    ax.tick_params(colors='#8b949e')
    ax.grid(True, alpha=0.2, color='#30363d')
    for sp in ax.spines.values(): sp.set_color('#30363d')

# Spectre
line_psd,  = ax1.plot(freq_base, np.zeros(NFFT), color='#58a6ff', lw=1.0, label='PSD')
line_avg,  = ax1.plot(freq_base, np.zeros(NFFT), color='#3fb950', lw=0.7, alpha=0.6, label='Avg')
line_peak, = ax1.plot([], [], 'r^', ms=9, zorder=5, label='Pic')
vline_gps  = ax1.axvline(0, color='#f78166', lw=1.2, ls='--', alpha=0.8)
ax1.text(0.3, -5, 'L1', color='#f78166', fontsize=8)
ax1.set_xlim(-SAMP_RATE/2/1e6, SAMP_RATE/2/1e6)
ax1.set_ylim(-90, 30)
ax1.set_xlabel('Offset fréquence (MHz)', color='#8b949e', fontsize=9)
ax1.set_ylabel('Puissance (dBFS)', color='#8b949e', fontsize=9)
ax1.set_title('Densité Spectrale de Puissance', color='#e6edf3', pad=6)
ax1.legend(loc='upper right', facecolor='#21262d', edgecolor='#30363d',
           labelcolor='#e6edf3', fontsize=8)
txt_status = ax1.text(0.02, 0.96, 'En attente...', transform=ax1.transAxes,
                      color='#3fb950', fontsize=8, va='top',
                      bbox=dict(boxstyle='round', fc='#21262d', alpha=0.85))
txt_peak   = ax1.text(0.02, 0.86, '', transform=ax1.transAxes,
                      color='#f0883e', fontsize=8, va='top',
                      bbox=dict(boxstyle='round', fc='#21262d', alpha=0.85))

# Waterfall
WF_H = 80
wf_data = np.full((WF_H, NFFT), -90.0)
wf_img  = ax2.imshow(wf_data, aspect='auto', origin='upper',
                     extent=[-SAMP_RATE/2/1e6, SAMP_RATE/2/1e6, WF_H, 0],
                     vmin=-90, vmax=10, cmap='plasma')
ax2.set_xlabel('Offset fréquence (MHz)', color='#8b949e', fontsize=9)
ax2.set_ylabel('Trames', color='#8b949e', fontsize=9)
ax2.set_title('Waterfall', color='#e6edf3', pad=6)
plt.colorbar(wf_img, ax=ax2, label='dBFS', pad=0.01)

# ─── Sliders ──────────────────────────────────────────────────────────────────
slider_color  = '#21262d'
slider_handle = '#58a6ff'

def make_slider(rect, label, valmin, valmax, valinit, valfmt='%.2f'):
    ax_s = fig.add_axes(rect, facecolor=slider_color)
    s = Slider(ax_s, label, valmin, valmax, valinit=valinit,
               color=slider_handle, valfmt=valfmt)
    s.label.set_color('#e6edf3'); s.label.set_fontsize(8)
    s.valtext.set_color('#58a6ff'); s.valtext.set_fontsize(8)
    return s

# Offset affiché (décalage axe X)
sl_offset = make_slider([0.76, 0.80, 0.20, 0.025],
                        'Offset (MHz)', -SAMP_RATE/2/1e6, SAMP_RATE/2/1e6, 0.0)
# Zoom (fenêtre ± MHz)
sl_zoom   = make_slider([0.76, 0.74, 0.20, 0.025],
                        'Zoom ± (MHz)', 0.1, SAMP_RATE/2/1e6, SAMP_RATE/2/1e6)
# LO — fréquence AD9851 (env 24 MHz)
sl_lo     = make_slider([0.76, 0.68, 0.20, 0.025],
                        'LO (MHz)', 20.0, 30.0, 24.0, '%.3f')
# Nombre de moyennes
sl_avg    = make_slider([0.76, 0.62, 0.20, 0.025],
                        'Moyenne N', 1, 64, 8, '%d')
# Seuil min axe Y
sl_ymin   = make_slider([0.76, 0.56, 0.20, 0.025],
                        'Y min (dBFS)', -120, 0, -90, '%d')

# ─── Boutons ──────────────────────────────────────────────────────────────────
btn_color = '#21262d'
ax_breset = fig.add_axes([0.76, 0.48, 0.09, 0.035])
btn_reset = Button(ax_breset, 'Reset avg', color=btn_color, hovercolor='#30363d')
btn_reset.label.set_color('#e6edf3'); btn_reset.label.set_fontsize(8)

ax_bread  = fig.add_axes([0.87, 0.48, 0.09, 0.035])
btn_read  = Button(ax_bread, 'Read REG', color=btn_color, hovercolor='#30363d')
btn_read.label.set_color('#e6edf3'); btn_read.label.set_fontsize(8)

ax_blo    = fig.add_axes([0.76, 0.43, 0.20, 0.035])
btn_apply_lo = Button(ax_blo, '▶ Appliquer LO → AD9851', color='#1f6feb', hovercolor='#388bfd')
btn_apply_lo.label.set_color('#e6edf3'); btn_apply_lo.label.set_fontsize(8)

# Zone texte registres
ax_reg = fig.add_axes([0.76, 0.06, 0.20, 0.34], facecolor='#161b22')
ax_reg.axis('off')
txt_reg = ax_reg.text(0.02, 0.98, 'Registres MAX2771 CH1:\n(clic Read REG)',
                      transform=ax_reg.transAxes, color='#8b949e',
                      fontsize=7, va='top', fontfamily='monospace',
                      wrap=True)

# ─── Callbacks ────────────────────────────────────────────────────────────────
lo_pending = [False]
lo_freq_mhz = [24.0]

def on_reset(event):
    avg_count[0] = 0
    psd_avg[:] = 0
    print("[RESET] Moyenne réinitialisée")

def on_read_reg(event):
    lines = ['Registres MAX2771 CH1:\n']
    for addr in range(11):
        val = usb_read_register(dev, 0, addr)
        if val is not None:
            lines.append(f'  R{addr:02d}: 0x{val:08X}')
        else:
            lines.append(f'  R{addr:02d}: ERREUR')
    txt_reg.set_text('\n'.join(lines))
    fig.canvas.draw_idle()
    print('\n'.join(lines))

def on_apply_lo(event):
    f_mhz = sl_lo.val
    lo_freq_mhz[0] = f_mhz
    lo_pending[0]  = True

def on_avg_change(val):
    AVG_N[0] = max(1, int(val))
    avg_count[0] = min(avg_count[0], AVG_N[0])

btn_reset.on_clicked(on_reset)
btn_read.on_clicked(on_read_reg)
btn_apply_lo.on_clicked(on_apply_lo)
sl_avg.on_changed(on_avg_change)

def on_zoom(val):
    z = sl_zoom.val
    off = sl_offset.val
    ax1.set_xlim(off - z, off + z)
    ax2.set_extent = None   # waterfall reste full
    fig.canvas.draw_idle()

def on_offset(val):
    z = sl_zoom.val
    off = sl_offset.val
    ax1.set_xlim(off - z, off + z)
    vline_gps.set_xdata([off, off])
    fig.canvas.draw_idle()

def on_ymin(val):
    ax1.set_ylim(val, 30)
    wf_img.set_clim(val, 10)
    fig.canvas.draw_idle()

sl_zoom.on_changed(on_zoom)
sl_offset.on_changed(on_offset)
sl_ymin.on_changed(on_ymin)

# ─── Animation ────────────────────────────────────────────────────────────────
frame_n = [0]
t0      = [time.time()]
last_psd = [None]

def update(frame):
    global psd_avg

    # Appliquer LO si demandé
    if lo_pending[0]:
        usb_set_ad9851(dev, lo_freq_mhz[0] * 1e6)
        lo_pending[0] = False

    psd = None
    while not buf_q.empty():
        try:
            raw = buf_q.get_nowait()
            psd = process(raw)
        except queue.Empty:
            break

    if psd is None:
        return line_psd, line_peak, wf_img, txt_status, txt_peak

    last_psd[0] = psd
    frame_n[0] += 1
    elapsed = time.time() - t0[0]
    fps     = frame_n[0] / max(elapsed, 0.001)

    # Décalage fréquence affiché
    off = sl_offset.val
    freq_shifted = freq_base + off

    line_psd.set_xdata(freq_shifted)
    line_psd.set_ydata(psd)
    line_avg.set_xdata(freq_shifted)
    line_avg.set_ydata(psd)

    peak_idx = np.argmax(psd)
    peak_f   = freq_shifted[peak_idx]
    peak_p   = psd[peak_idx]
    line_peak.set_data([peak_f], [peak_p])

    # Waterfall
    wf_data[1:] = wf_data[:-1]
    wf_data[0]  = psd
    wf_img.set_data(wf_data)

    # Textes
    txt_status.set_text(
        f'Frame {frame_n[0]}  |  {fps:.1f} fps  |  {elapsed:.1f}s\n'
        f'Offset: {off:+.2f} MHz  |  LO: {lo_freq_mhz[0]:.3f} MHz\n'
        f'Moy: {avg_count[0]}/{AVG_N[0]}  |  NFFT: {NFFT}'
    )
    txt_peak.set_text(
        f'Pic: {peak_f:+.3f} MHz  →  {peak_f + CENTER_F/1e6:.4f} MHz abs\n'
        f'    Puissance: {peak_p:.1f} dBFS'
    )

    return line_psd, line_avg, line_peak, wf_img, txt_status, txt_peak

# ─── Main ─────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    dev = open_device()
    t   = threading.Thread(target=capture_thread, args=(dev,), daemon=True)
    t.start()
    print("[INFO] Fenêtre interactive ouverte. Fermer pour arrêter.")
    print("       Sliders : Offset, Zoom, LO (AD9851), Moyenne, Y-min")
    print("       Boutons : Reset avg  |  Read REG MAX2771  |  Appliquer LO")

    ani = animation.FuncAnimation(fig, update, interval=120,
                                  blit=False, cache_frame_data=False)
    try:
        plt.show()
    except KeyboardInterrupt:
        pass
    finally:
        running.clear()
        print("[INFO] Arrêté.")
