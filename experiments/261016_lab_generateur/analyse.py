"""Analyse des mesures au générateur (carte MAX2771, deux voies, INT8X2).

Usage (depuis la racine du dépôt) :
  python3 experiments/261016_lab_generateur/analyse.py raie NOM            raie de chaque voie, écart du TCXO
  python3 experiments/261016_lab_generateur/analyse.py puissance           SNR en fonction du niveau, compression
  python3 experiments/261016_lab_generateur/analyse.py phase NOM [NOM ...] phase CH1 - CH2 dans le temps et d'une mesure à l'autre
Options : --dir data/lab_AAMMJJ (défaut : le dossier lab le plus récent), --fs 12 (MHz), --flo 1575.42 (MHz)
Les figures vont dans DIR/figures/.
"""
import argparse
import csv
import glob
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def load(path, fs, dur=1.0, skip=0.3):
    """dur secondes de signal complexe, après skip secondes (démarrage de l'AGC et de l'USB)."""
    n = int(fs * dur)
    raw = np.fromfile(path, dtype=np.int8, count=2 * n, offset=2 * int(fs * skip))
    if len(raw) < 2 * n:
        raise SystemExit(f"{path} : trop court ({len(raw) // 2 / fs:.2f} s lus)")
    x = raw[0::2].astype(np.float32) + 1j * raw[1::2].astype(np.float32)
    return x - x.mean()


def spectrum(x, fs):
    """Densité spectrale (dB, résolution 1/durée), fréquences en Hz."""
    w = np.hanning(len(x))
    s = np.fft.fftshift(np.fft.fft(x * w))
    p = 10 * np.log10(np.abs(s) ** 2 / np.sum(w ** 2) + 1e-20)
    f = np.fft.fftshift(np.fft.fftfreq(len(x), 1 / fs))
    return f, p


def tone(x, fs):
    """Fréquence de la raie la plus forte (interpolation parabolique) et SNR (dB-Hz : raie / densité de bruit)."""
    f, p = spectrum(x, fs)
    k = int(np.argmax(p))
    a, b, c = p[k - 1], p[k], p[k + 1]
    d = 0.5 * (a - c) / (a - 2 * b + c)
    df = f[1] - f[0]
    floor = np.median(p)                              # densité de bruit par case de df Hz
    snr = b - floor - 10 * np.log10(df)               # dB-Hz
    return f[k] + d * df, snr, f, p


def carnet(d):
    path = os.path.join(d, "carnet.csv")
    if not os.path.exists(path):
        return {}
    return {r["nom"]: r for r in csv.DictReader(open(path))}


def files(d, nom):
    return [os.path.join(d, f"{nom}_ch{c}.bin") for c in (1, 2)]


def cmd_raie(a, d, notes):
    fs = a.fs * 1e6
    os.makedirs(os.path.join(d, "figures"), exist_ok=True)
    for nom in a.noms:
        r = notes.get(nom, {})
        fgen = float(r["f_gen_MHz"]) * 1e6 if r.get("f_gen_MHz") else None
        fig, ax = plt.subplots(2, 2, figsize=(11, 6))
        print(f"== {nom}  (générateur : {r.get('f_gen_MHz') or '?'} MHz, {r.get('niveau_dBm') or '?'} dBm)")
        for i, path in enumerate(files(d, nom)):
            x = load(path, fs)
            f0, snr, f, p = tone(x, fs)
            line = f"  CH{i + 1} : raie à {f0 / 1e3:+10.3f} kHz, SNR {snr:5.1f} dB-Hz, rms {np.sqrt(np.mean(np.abs(x) ** 2)):.2f}"
            if fgen:
                exp = fgen - a.flo * 1e6
                inv = abs(f0 + exp) < abs(f0 - exp)          # voie I/Q inversée : la raie sort à -exp
                meas = -f0 if inv else f0
                err = exp - meas                             # LO réel = LO nominal + err
                line += (f" | attendu {exp / 1e3:+.3f} kHz{' (spectre inversé)' if inv else ''}"
                         f" -> LO décalé de {err:+.1f} Hz = {err / (a.flo * 1e6) * 1e9:+.1f} ppb")
            print(line)
            ax[0, i].plot(f / 1e6, p, lw=.4)
            ax[0, i].axvline(f0 / 1e6, color="r", lw=.6, ls="--")
            ax[0, i].set_title(f"CH{i + 1} : raie {f0 / 1e3:+.3f} kHz, SNR {snr:.0f} dB-Hz")
            ax[0, i].set_xlabel("f (MHz)"); ax[0, i].set_ylabel("dB")
            z = np.abs(f - f0) < 5e3
            ax[1, i].plot((f[z] - f0), p[z], lw=.8)
            ax[1, i].set_xlabel(f"f - {f0 / 1e3:.3f} kHz (Hz)"); ax[1, i].set_ylabel("dB")
        fig.suptitle(f"{nom} : spectre des deux voies")
        fig.tight_layout(); fig.savefig(os.path.join(d, "figures", f"raie_{nom}.png"), dpi=130)
        print(f"  figure : {os.path.join(d, 'figures', f'raie_{nom}.png')}")


def cmd_puissance(a, d, notes):
    fs = a.fs * 1e6
    rows = [r for r in notes.values() if r["test"].strip() == "puissance" and r["niveau_dBm"]]
    if not rows:
        raise SystemExit("aucune mesure « puissance » dans le carnet")
    rows.sort(key=lambda r: float(r["niveau_dBm"]))
    lv = np.array([float(r["niveau_dBm"]) for r in rows])
    snr = np.zeros((len(rows), 2)); rms = np.zeros((len(rows), 2))
    print(f"{'nom':10} {'niveau':>7} | {'SNR CH1':>8} {'SNR CH2':>8} dB-Hz | {'rms1':>5} {'rms2':>5}")
    for k, r in enumerate(rows):
        for i, path in enumerate(files(d, r["nom"])):
            x = load(path, fs)
            snr[k, i] = tone(x, fs)[1]
            rms[k, i] = np.sqrt(np.mean(np.abs(x) ** 2))
        print(f"{r['nom']:10} {lv[k]:7.1f} | {snr[k, 0]:8.1f} {snr[k, 1]:8.1f}       | {rms[k, 0]:5.2f} {rms[k, 1]:5.2f}")
    fig, ax = plt.subplots(figsize=(8, 5))
    for i in range(2):
        ax.plot(lv, snr[:, i], "o-", label=f"CH{i + 1}")
        lin = lv <= max(lv.min() + 15, np.sort(lv)[min(2, len(lv) - 1)])   # zone linéaire : 15 premiers dB, 3 points mini
        if lin.sum() >= 3:
            off = np.mean(snr[lin, i] - lv[lin])                   # pente 1 imposée
            ax.plot(lv, lv + off, "--", lw=.8, color=ax.lines[-1].get_color())
            dev = snr[:, i] - (lv + off)
            c1 = lv[np.argmax(dev < -1)] if np.any(dev < -1) else None
            print(f"CH{i + 1} : C/N0 = niveau + {off:.1f} dB dans la zone linéaire"
                  f" (bruit équivalent {-off:.1f} dBm/Hz, facteur de bruit ~{-off + 174:.1f} dB)"
                  + (f" ; écart > 1 dB à la droite à partir de {c1:.0f} dBm" if c1 is not None else " ; pas de compression vue"))
    ax.set_xlabel("niveau à l'entrée de la carte (dBm)"); ax.set_ylabel("SNR de la raie (dB-Hz)")
    ax.grid(alpha=.3); ax.legend(); ax.set_title("Linéarité et compression des deux voies (tirets : pente 1)")
    os.makedirs(os.path.join(d, "figures"), exist_ok=True)
    fig.tight_layout(); fig.savefig(os.path.join(d, "figures", "puissance.png"), dpi=130)
    print(f"figure : {os.path.join(d, 'figures', 'puissance.png')}")


def cmd_phase(a, d, notes):
    fs = a.fs * 1e6
    blk = int(fs * 0.01)                                           # blocs de 10 ms
    os.makedirs(os.path.join(d, "figures"), exist_ok=True)
    fig, ax = plt.subplots(2, 1, figsize=(10, 6))
    means = []
    for nom in a.noms:
        p1, p2 = files(d, nom)
        dur = os.path.getsize(p1) / 2 / fs - 0.4
        x1 = load(p1, fs, dur=dur); x2 = load(p2, fs, dur=dur)
        f0 = tone(x1[:int(fs)], fs)[0]
        n = (len(x1) // blk) * blk
        lo = np.exp(-2j * np.pi * f0 * np.arange(n) / fs)
        z1 = (x1[:n] * lo).reshape(-1, blk).mean(axis=1)
        z2 = (x2[:n] * lo).reshape(-1, blk).mean(axis=1)
        dph = np.degrees(np.unwrap(np.angle(z1 * np.conj(z2))))
        amp = 20 * np.log10(np.abs(z1).mean() / np.abs(z2).mean())
        t = np.arange(len(dph)) * 0.01
        slope = np.polyfit(t, dph, 1)[0] * 60
        m = np.degrees(np.angle(np.mean(z1 * np.conj(z2))))
        means.append((nom, m))
        print(f"{nom:10} raie {f0 / 1e3:+9.3f} kHz | phase CH1-CH2 moyenne {m:+7.1f}°, écart-type {dph.std():5.2f}°, "
              f"dérive {slope:+6.2f}°/min | amplitude CH1/CH2 {amp:+5.1f} dB | {notes.get(nom, {}).get('remarque', '')}")
        ax[0].plot(t, dph - dph[0], lw=.7, label=nom)
    ax[0].set_xlabel("temps (s)"); ax[0].set_ylabel("phase CH1-CH2, relative (°)"); ax[0].grid(alpha=.3)
    ax[0].legend(fontsize=7, ncol=4); ax[0].set_title("Stabilité de phase entre les voies (blocs de 10 ms)")
    ax[1].plot(range(len(means)), [m for _, m in means], "o-")
    ax[1].set_xticks(range(len(means))); ax[1].set_xticklabels([n for n, _ in means], rotation=45, fontsize=7)
    ax[1].set_ylabel("phase moyenne (°)"); ax[1].set_ylim(-180, 180); ax[1].grid(alpha=.3)
    ax[1].set_title("Phase moyenne d'une mesure à l'autre")
    fig.tight_layout()
    out = os.path.join(d, "figures", f"phase_{a.noms[0]}_{a.noms[-1]}.png")
    fig.savefig(out, dpi=130)
    print(f"figure : {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("test", choices=["raie", "puissance", "phase"])
    ap.add_argument("noms", nargs="*")
    ap.add_argument("--dir")
    ap.add_argument("--fs", type=float, default=12.0, help="fréquence d'échantillonnage (MHz)")
    ap.add_argument("--flo", type=float, default=1575.42, help="oscillateur local (MHz)")
    a = ap.parse_args()
    d = a.dir or max(glob.glob(os.path.join(ROOT, "data", "lab_*")), default=None)
    if not d:
        raise SystemExit("pas de dossier data/lab_* : passe --dir")
    if a.test in ("raie", "phase") and not a.noms:
        raise SystemExit("donne au moins un NOM de mesure")
    notes = carnet(d)
    {"raie": cmd_raie, "puissance": cmd_puissance, "phase": cmd_phase}[a.test](a, d, notes)


if __name__ == "__main__":
    main()
