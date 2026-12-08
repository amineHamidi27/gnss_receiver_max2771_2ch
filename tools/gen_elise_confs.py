"""Génère les configurations Pocket SDR « elise_* » pour la carte sdr_board_max2771 (2 x MAX2771, TCXO 24 MHz).

Règles de la carte (mesurées en octobre 2026) :
  - CH1 = U1, entrée J1 câblée sur le LNA BANDE HAUTE (LNAIN_HI) : L1 / E1 / B1 / G1 / Iridium / Inmarsat
  - CH2 = U2, entrée J4 câblée sur le LNA BANDE BASSE seulement (LNAIN_LO) : L2 / L5 / E5 / G2 / G3,
    et L1 en bande haute du LO via ce même LNA (gain un peu plus faible)
  - PLL toujours en INTEGER-N : la PLL fractionnaire empêchait toute réception sur CH2 (2026-10-16)
  - Registres communs repris de pocket_board_L1L2_24MHz.conf (validée sur la carte)
Usage : python3 tools/gen_elise_confs.py   -> software/configs/pocketsdr/elise_*.conf (+ copie dans l'appli, sauf APP_SKIP)
"""
import os
import re
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "software", "configs", "pocketsdr")
APP = os.path.join(ROOT, "android_app", "elisesdr-android", "app", "src", "main", "assets", "conf")
TEMPLATE = os.path.join(OUT, "pocket_board_L1L2_24MHz.conf")
# Générées dans OUT mais pas copiées dans l'appli (EliseSDR = GNSS + RTK seulement)
APP_SKIP = {"elise_IRIDIUM_24MHz", "elise_IRIDIUM_12MHz", "elise_IRIDIUM2_24MHz", "elise_INMARSAT_24MHz", "elise_L1_INMARSAT_CH2_24MHz"}
FBW_MHZ = {0: 2.5, 1: 8.7, 2: 4.2, 3: 23.4, 4: 36.0, 7: 16.4}
REFDIV_FS = {3: 24, 2: 12}           # REFDIV -> F_ADC (MHz)
FX2 = 24.007949e6                    # 2e horloge vue en raies (quartz du FX2, +331 ppm)

# Voies : (nom, F_LO visée MHz, NDIV, RDIV, LOBAND, FBW, signaux)
L1 = ("L1/E1", 1575.42, 26257, 400, 0, 2, "L1CA E1B E1C")
L1W = ("L1/E1", 1575.42, 26257, 400, 0, 7, "L1CA E1B E1C L1CB")
L2 = ("L2", 1227.60, 20460, 400, 1, 2, "L2CM")
L5 = ("L5/E5a", 1176.45, 7843, 160, 1, 7, "L5I L5Q E5AI E5AQ")
E5B = ("E5b", 1207.14, 20119, 400, 1, 7, "E5BI E5BQ (+ G3OCD G3OCP à -5,1 MHz)")
G3 = ("G3 (L3OC)", 1202.025, 20034, 400, 1, 7, "G3OCD G3OCP (+ E5BI E5BQ à +5,1 MHz)")
G1 = ("G1 (FDMA)", 1602.00, 26700, 400, 0, 7, "G1CA")
G2 = ("G2 (FDMA)", 1246.00, 3738, 72, 1, 7, "G2CA")
L1B1 = ("L1 + B1I", 1568.28, 26138, 400, 0, 7, "L1CA E1B E1C (+7,14 MHz) B1I (-7,18 MHz)")
L1_ON_CH2 = ("L1/E1 (LNA bande basse)", 1575.42, 26257, 400, 0, 2, "L1CA E1B E1C")
B1 = ("B1I (BeiDou)", 1561.098, 26018, 400, 0, 2, "B1I")
# Galileo E6 (BPSK(5), lobe +-5,115 MHz) pour les corrections HAS : 1278,75 MHz n'est pas un multiple de 60 kHz
# (21312,5) -> RDIV 96 (250 kHz), NDIV 5115 exact ; filtre 16,4 MHz ; raie TCXO x53 = 1272 MHz à -6,75 MHz (hors du lobe)
E6 = ("E6 (Galileo HAS)", 1278.75, 5115, 96, 1, 7, "E6B (données C/NAV : corrections HAS) E6C (pilote)")
# B3I (BPSK(10), lobe +-10,23 MHz) sur CH2 : filtre 23,4 MHz < F_S ; raie TCXO x53 = 1272 MHz à +3,48 MHz dans le lobe
B3 = ("B3I (BeiDou)", 1268.52, 21142, 400, 1, 3, "B3I (BeiDou-2 et -3) ; la base ENSMM n'envoie pas B3 (pas de RTK)")
B2 = ("B2b/B2I (BeiDou)", 1207.14, 20119, 400, 1, 7, "B2BI (BeiDou-3) B2I (BeiDou-2 seulement) + Galileo E5BI E5BQ")
# E5a + E5b sur une voie à 24 MS/s : LO au centre de E5, filtre 36 MHz, les deux signaux (+-15,3 MHz) se replient
# à -+8,67 MHz. Pocket SDR ne gère pas |FI| > F_S/2 (débordement du NCO, sdr_func.c:895) : traiter chaque signal
# avec une « vue » dont le .tag porte F_LO -+ 24 MHz (tools/e5ab_vues.sh).
E5AB = ("E5a + E5b (repliés)", 1191.795, 19863, 400, 1, 4,
        "E5AI E5AQ L5I L5Q (repliés à +8,67 MHz) / E5BI B2BI (repliés à -8,67 MHz) -> tools/e5ab_vues.sh")
# L2 + E5b/B2b sur CH2 : LO entre les deux (E5b plus près du centre car plus large), filtre 23,4 MHz < F_S
L2E5B = ("L2 + E5b/B2b", 1217.37, 20289, 400, 1, 3, "L2CM (+10,26 MHz) / E5BI E5BQ B2BI (-10,20 MHz, lobe en partie coupé)")
# CH1 large : L1/E1 (+7,14) et B1I (-7,18) loin de la coupure (filtre 23,4 MHz < F_S = 24 MHz)
L1B1W = ("L1 + B1I (filtre large)", 1568.28, 26138, 400, 0, 3, "L1CA E1B E1C B1CD B1CP (+7,14 MHz) B1I (-7,18 MHz)")
# G1 sur CH2 (LNA bande basse, LO bande haute comme L1) ; filtre 8,7 MHz : coupe la raie TCXO de 1608 MHz (+6 MHz)
G1_ON_CH2 = ("G1 (FDMA, LNA bande basse)", 1602.00, 26700, 400, 0, 1, "G1CA canaux -7..+6")
# L5 en FI basse : LO 2,01 MHz sous L5 -> la composante continue (fuite du LO) sort de la recherche Doppler
# (fausses accroches à 0 Hz vues le 2026-10-18) ; FHIPEN=1 coupe en plus le continu avant le PGA.
L5LIF = ("L5/E5a en FI basse", 1174.44, 19574, 400, 1, 3,
         "L5I L5Q E5AI E5AQ à +2,01 MHz (FI basse, plus de piège à Doppler 0)",
         [("FHIPEN", 1, "couplage passe-haut filtre -> PGA : supprime le continu")])
# Radar NISAR (bande L, 1257,5 MHz +- 40 MHz, impulsions) sur CH2 : LO au centre, filtre 23,4 MHz
NISAR = ("NISAR (radar bande L)", 1257.50, 20958, 400, 1, 3, "impulsions radar NISAR (chirp 1217,5-1297,5 MHz, vu sur +-11,7 MHz)")
IRI24 = ("Iridium", 1621.25, 6485, 96, 0, 7, "Iridium (1616-1626,5 MHz)")
IRI12 = ("Iridium", 1622.25, 6489, 96, 0, 1, "Iridium (bande partielle, filtre 8,7 MHz)")
INM = ("Inmarsat", 1553.00, 1553, 24, 0, 7, "Inmarsat L-band (1525-1559 MHz)")
# Iridium sur CH2 (J4, LNA bande basse), même LO entier et même filtre que CH1 : deux antennes Iridium,
# phase entre voies (interférométrie / PDOA, experiments/261205_geoloc_qdg)
IRI24_CH2 = ("Iridium (LNA bande basse)", 1621.25, 6485, 96, 0, 7, "Iridium (1616-1626,5 MHz), même LO que CH1")
# Inmarsat sur CH2 (J4, LNA bande basse, LO bande haute comme Iridium sur CH2 qui reçoit bien) :
# LO 1546 MHz + filtre 23,4 MHz ; la page Inmarsat accepte +-0,4 F_S = +-9,6 MHz -> 1536,4-1555,6 MHz :
# STD-C / EGC (~1537-1542), AERO (~1545-1546) et la porteuse trouvée le 2026-10-12 (1554,8953 MHz, défaut de la page)
INM_CH2 = ("Inmarsat (LNA bande basse)", 1546.00, 6184, 96, 0, 3,
           "Inmarsat STD-C / EGC / AERO + porteuse 1554,895 MHz (page Inmarsat : 1536,4-1555,6 MHz)")

# (fichier, CH1, CH2, REFDIV, description)
CONFS = [
    ("elise_L1L2_24MHz", L1, L2, 3, "GPS L1 C/A + Galileo E1 sur CH1, GPS L2C sur CH2 (une antenne L1/L2 par voie)"),
    ("elise_L1L2_12MHz", L1, L2, 2, "idem à 12 MHz (fichiers deux fois plus petits)"),
    ("elise_L1L1_24MHz", L1, L1_ON_CH2, 3, "L1 sur les deux voies (deux antennes : ligne de base courte, phase entre voies)"),
    ("elise_L1L1_12MHz", L1, L1_ON_CH2, 2, "idem à 12 MHz"),
    ("elise_L1L5_24MHz", L1, L5, 3, "L1 + L5/E5a (demande une antenne qui capte L5)"),
    ("elise_L1E5b_24MHz", L1, E5B, 3, "L1 + Galileo E5b (G3 aussi visible à -5,1 MHz)"),
    ("elise_L1G3_24MHz", L1, G3, 3, "L1 + GLONASS L3OC (validée : R11 poursuivi le 2026-10-16), E5b aussi à +5,1 MHz"),
    ("elise_L1G2_24MHz", L1, G2, 3, "GPS/Galileo L1 + GLONASS G2 FDMA"),
    ("elise_G1G2_24MHz", G1, G2, 3, "GLONASS G1 + G2 FDMA"),
    ("elise_L1B1_24MHz", L1B1, L2, 3, "L1/E1 et BeiDou B1I sur CH1 (LO entre les deux), L2C sur CH2"),
    ("elise_B1B2_24MHz", B1, B2, 3, "BeiDou B1I sur CH1, BeiDou B2b (BeiDou-3) + Galileo E5b sur CH2"),
    ("elise_L1B1_E6_24MHz", L1B1, E6, 3, "CH1 : GPS L1 + Galileo E1 + BeiDou B1I ; CH2 : Galileo E6 (corrections HAS)"),
    ("elise_L1B1_B3_24MHz", L1B1, B3, 3, "CH1 : GPS L1 + Galileo E1 + BeiDou B1I ; CH2 : BeiDou B3I (pas de L2)"),
    ("elise_E1E5ab_24MHz", L1, E5AB, 3, "Galileo E1 + GPS L1 sur CH1, Galileo E5a ET E5b sur CH2 (repliés, 24 MS/s)"),
    ("elise_L1E1B1_L2E5bB2_24MHz", L1B1, L2E5B, 3, "CH1 : GPS L1 + Galileo E1 + BeiDou B1I/B1C ; CH2 : GPS L2C + Galileo E5b + BeiDou B2b"),
    ("elise_L1E1B1_L2E5bB2w_24MHz", L1B1W, L2E5B, 3, "comme elise_L1E1B1_L2E5bB2 mais filtre CH1 23,4 MHz (L1/E1/B1 loin des bords)"),
    ("elise_L1E1B1_G1_24MHz", L1B1W, G1_ON_CH2, 3, "4 constellations bande haute : GPS L1 + Galileo E1 + BeiDou B1 sur CH1, GLONASS G1 sur CH2"),
    ("elise_L1L5lif_24MHz", L1, L5LIF, 3, "L1 + L5/E5a en FI basse (+2 MHz) avec passe-haut : sans fausse accroche sur le continu"),
    ("elise_L1NISAR_24MHz", L1, NISAR, 3, "L1 sur CH1 (contrôle), radar NISAR 1257,5 MHz sur CH2"),
    ("elise_IRIDIUM_24MHz", IRI24, L1_ON_CH2, 3, "Iridium sur CH1 (antenne L1 ou Iridium sur J1), L1 sur CH2"),
    ("elise_IRIDIUM_12MHz", IRI12, L1_ON_CH2, 2, "Iridium sur CH1 à 12 MHz, L1 sur CH2"),
    ("elise_IRIDIUM2_24MHz", IRI24, IRI24_CH2, 3, "Iridium sur les deux voies : 2 antennes (phase entre voies, PDOA)"),
    ("elise_INMARSAT_24MHz", INM, L1_ON_CH2, 3, "Inmarsat sur CH1, L1 sur CH2"),
    ("elise_L1_INMARSAT_CH2_24MHz", L1, INM_CH2, 3, "L1 sur CH1, Inmarsat sur CH2 (antenne Iridium/Inmarsat sur J4)"),
]


# Validation sur la carte (antennes L1 sur J1 et L1/L2 sur J4, Besançon)
TESTED = {
    "elise_L1L2_24MHz": "2026-10-12 : L2CM PRN 7/6 à 45-46 dB-Hz (même réglage que pocket_board_L1L2_24MHz)",
    "elise_L1L1_12MHz": "2026-10-15 : deux antennes, bruit de phase double différence 3 mm",
    "elise_L1E5b_24MHz": "2026-10-16 : E5bI E04 42,5 / E06 39,1 dB-Hz",
    "elise_L1G3_24MHz": "2026-10-16 : G3OCP/G3OCD R11 37 dB-Hz poursuivi 60 s, 18 messages ; E5bI E04 44,5 dB-Hz",
    "elise_L1G2_24MHz": "2026-10-16 : G2CA canal 0 à 44,1 dB-Hz",
    "elise_G1G2_24MHz": "2026-10-16 : G1CA canaux +1/0/-3/-4 à 46,6/46,3/40,2/39,9 dB-Hz (G2 : voir elise_L1G2)",
    "elise_B1B2_24MHz": "2026-10-16 : B1I C32/C20/C37 47,2/44,8/43,7 ; B2BI C32/C37/C20 45,2/39,1/38,7 ; E5BI E04 44,2",
    "elise_L1B1_24MHz": "2026-10-16 : B1I C32/C20/C37 à 47,0/41,8/39,9 dB-Hz",
}


def section(tmpl, ch):
    """Texte de la section [CHn] du modèle."""
    m = re.search(rf"\[CH{ch}\]\n(.*?)(?=\n\[CH|\Z)", tmpl, re.S)
    return m.group(1)


def setreg(text, reg, val, comment=""):
    pat = rf"^{reg}\s*=\s*-?\d+.*$"
    if not re.search(pat, text, re.M):
        raise KeyError(reg)
    c = f"  # {comment}" if comment else ""
    return re.sub(pat, lambda m: f"{reg:<16}= {val:>7}{c}", text, count=1, flags=re.M)


def spurs(lo, fs, bw):
    """Raies parasites connues de la carte dans la bande du filtre (spectre inversé dans Pocket SDR).
    Si le filtre est plus large que F_S, les raies hors de +-F_S/2 se replient : position repliée indiquée."""
    out = []
    half = max(fs, bw) / 2
    for name, ref in (("TCXO", 24e6), ("FX2", FX2), ("FX2/2", FX2 / 2)):
        n0 = int((lo * 1e6 - half) / ref)
        for n in range(n0, n0 + 4):
            f = n * ref
            d = f - lo * 1e6
            if abs(d) < half and not (name == "FX2/2" and n % 2 == 0):
                rep = (d + fs / 2) % fs - fs / 2
                al = f", replié à {rep / 1e6:+.3f}" if abs(d) > fs / 2 else ""
                out.append(f"{f / 1e6:.3f} MHz ({name} x{n}, {d / 1e6:+.3f} MHz du LO{al})")
    return out


def build(tmpl, name, ch1, ch2, refdiv, desc):
    fs = REFDIV_FS[refdiv]
    head = [f"#", f"#  EliseSDR - carte sdr_board_max2771 (2 x MAX2771, TCXO 24 MHz) : {name}",
            f"#  {desc}", f"#  Généré par tools/gen_elise_confs.py - ne pas éditer à la main.", "#"]
    body = []
    for ch, (band, flo, ndiv, rdiv, loband, fbw, sigs, *extra) in ((1, ch1), (2, ch2)):
        lo = 24.0 / rdiv * ndiv
        assert 36 <= ndiv <= 32767 and 1 <= rdiv <= 1023
        assert abs(lo - flo) < 0.1, (name, ch, lo, flo)
        s = section(tmpl, ch)
        if ch == 1:
            s = setreg(s, "LNAMODE", 0, "LNA bande haute (J1 -> LNAIN_HI)")
            s = setreg(s, "MIXERMODE", 0, "mélangeur bande haute")
        else:
            s = setreg(s, "LNAMODE", 1, "LNA bande basse : seule entrée câblée sur U2 (J4 -> LNAIN_LO)")
            s = setreg(s, "MIXERMODE", 1, "mélangeur bande basse")
        s = setreg(s, "FBW", fbw, f"filtre FI {FBW_MHZ[fbw]} MHz")
        s = setreg(s, "LOBAND", loband, "LO bande haute (L1)" if loband == 0 else "LO bande basse (L2/L5)")
        s = setreg(s, "INT_PLL", 1, "PLL INTEGER-N (le fractionnaire empêche la réception)")
        s = setreg(s, "NDIV", ndiv, f"F_LO = 24/{rdiv} x {ndiv} = {lo:.3f} MHz")
        s = setreg(s, "RDIV", rdiv, f"fréquence de comparaison {24e3 / rdiv:.0f} kHz")
        s = setreg(s, "FDIV", 0)
        for reg, val, comment in (extra[0] if extra else ()):     # registres en plus, propres à la voie
            s = setreg(s, reg, val, comment)
        if ch == 1:
            s = setreg(s, "REFDIV", refdiv, f"F_ADC = {fs} MHz (les deux voies)")
        body.append(f"[CH{ch}]\n{s.strip()}\n")
        off = f" ({lo - flo:+.3f} MHz de la bande, corrigé par F_LO du .tag)" if abs(lo - flo) > 1e-4 else ""
        head.append(f"#  [CH{ch}] {band} : F_LO = {lo:.3f} MHz, F_ADC = {fs} MHz (IQ), filtre {FBW_MHZ[fbw]} MHz")
        if off:
            head.append(f"#        {off.strip(' ()')}")
        head.append(f"#        signaux : {sigs}")
        sp = spurs(lo, fs * 1e6, FBW_MHZ[fbw] * 1e6)
        if sp:
            head.append("#        raies parasites de la carte dans la bande :")
            head += [f"#          {x}" for x in sp]
    head.append(f"#  Testée sur la carte : {TESTED.get(name, 'pas encore')}")
    head += ["#", "#  Usage : pocket_dump -t 30 -c <cette conf> ch1.bin ch2.bin", "#", ""]
    text = "\n".join(head) + "\n" + "\n".join(body)
    # Pocket SDR lit les lignes par blocs de 127 octets (sdr_conf.c, buff[128]) : rester en dessous
    for line in text.splitlines():
        assert len(line.encode()) < 120, (name, line)
    return text


def main():
    tmpl = open(TEMPLATE).read()
    for name, ch1, ch2, refdiv, desc in CONFS:
        path = os.path.join(OUT, name + ".conf")
        open(path, "w").write(build(tmpl, name, ch1, ch2, refdiv, desc))
        if os.path.isdir(APP) and name not in APP_SKIP:
            shutil.copy(path, APP)
        print(f"{name:24} CH1 {24 / ch1[3] * ch1[2]:9.3f}  CH2 {24 / ch2[3] * ch2[2]:9.3f}  F_S {REFDIV_FS[refdiv]} MHz")


if __name__ == "__main__":
    main()
