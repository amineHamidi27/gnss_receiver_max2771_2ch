#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
get_position.py - Lance pocket_trk en temps reel sur la carte firmware_sdr,
suit GPS L1 + Galileo E1, et affiche la POSITION des qu'un fix est obtenu.

Usage:
  python3 get_position.py            # tourne jusqu'au fix (Ctrl-C pour stop)
  python3 get_position.py -t 120     # s'arrete apres 120 s
"""
import subprocess, sys, os, time, signal, argparse

PSDR = "/home/amine/Desktop/Project_Mic/part_1/pocketsdr/PocketSDR"
TRK  = f"{PSDR}/app/pocket_trk/pocket_trk"
CONF = f"{PSDR}/conf/pocket_L1L5_24MHz.conf"
NMEA = "/tmp/pos.nmea"
LOG  = "/tmp/trk.log"

def dm_to_deg(dm, hemi):
    # NMEA ddmm.mmmm -> degres decimaux
    if not dm: return None
    d = int(float(dm)/100)
    m = float(dm) - d*100
    deg = d + m/60.0
    if hemi in ("S", "W"): deg = -deg
    return deg

def parse_gga(line):
    f = line.split(",")
    if len(f) < 10: return None
    try:
        lat = dm_to_deg(f[2], f[3]); lon = dm_to_deg(f[4], f[5])
        qual = int(f[6] or 0); nsat = int(f[7] or 0)
        hdop = f[8]; alt = f[9]
        return dict(lat=lat, lon=lon, qual=qual, nsat=nsat, hdop=hdop, alt=alt)
    except ValueError:
        return None

def status(logpath):
    # suit SIGNAL FOUND/LOST -> signaux actuellement verrouilles + C/N0,
    # + nb de sats avec OBS (pret pour le fix) + nb de trames NAV decodees
    if not os.path.exists(logpath): return 0, 0.0, 0, 0
    found={}; obs=set(); nav=0
    try:
        for ln in open(logpath).read().splitlines():
            if "SIGNAL FOUND" in ln:
                p=ln.split(",")
                key=(p[2],p[3])
                try: found[key]=float(ln.split("(")[1].split(",")[0])
                except: found[key]=0.0
            elif "SIGNAL LOST" in ln:
                p=ln.split(","); found.pop((p[2],p[3]), None)
            elif ln.startswith("$OBS,"):
                p=ln.split(",")
                if len(p)>10: obs.add(p[8])
            elif ln.startswith("$NAV,"):
                nav+=1
    except: pass
    best=max(found.values()) if found else 0.0
    return len(found), best, len(obs), nav

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-t", type=int, default=0, help="duree max en s (0=infini)")
    ap.add_argument("--file", default=None, help="traiter un fichier capture (hors-ligne) au lieu du device live")
    a = ap.parse_args()
    FILE_IN = a.file

    for p in (NMEA, LOG):
        try: os.remove(p)
        except FileNotFoundError: pass

    if FILE_IN:
        # Mode hors-ligne : fichier mono-canal bande L1 (GPS L1CA + Galileo E1).
        # Galileo E1 decode bien la nav ici -> ephemerides -> fix (offline = pas d'overflow).
        cmd = [TRK, "-f", "24", "-fmt", "INT8X2", "-IQ", "2", "-bits", "2", "-fo", "0",
               "-sig", "L1CA", "-prn", "1-32",
               "-sig", "E1B",  "-prn", "1-36",
               "-sig", "E1C",  "-prn", "1-36",
               "-nmea", NMEA, "-log", LOG, FILE_IN]
    else:
        # Temps reel allege : GPS L1CA seul (32 canaux) -> CPU OK.
        cmd = [TRK, "-f", "24", "-fmt", "INT8X2",
               "-sig", "L1CA", "-prn", "1-32",
               "-c", CONF, "-nmea", NMEA, "-log", LOG]
    print("Lancement temps reel :", " ".join(cmd))
    print("Antenne plein ciel... recherche de satellites + ephemerides.\n")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    t0 = time.time(); last = 0; got_fix = False
    try:
        while True:
            if a.t and time.time()-t0 > a.t:
                print("\n[timeout] arret."); break
            if proc.poll() is not None:
                print("\n[pocket_trk s'est arrete]"); break
            time.sleep(2)
            # progression tracking
            ns, best, nobs, nnav = status(LOG)
            el = int(time.time()-t0)
            # derniere GGA
            fix = None
            if os.path.exists(NMEA):
                for ln in open(NMEA).read().splitlines()[::-1]:
                    if "GGA" in ln:
                        fix = parse_gga(ln); break
            if fix and fix["qual"] > 0 and fix["lat"] is not None:
                print(f"\n  *** FIX OBTENU (t={el}s) ***")
                print(f"  Latitude : {fix['lat']:.7f}")
                print(f"  Longitude: {fix['lon']:.7f}")
                print(f"  Altitude : {fix['alt']} m")
                print(f"  Sats fix : {fix['nsat']}   HDOP: {fix['hdop']}   qualite: {fix['qual']}")
                print(f"  -> https://maps.google.com/?q={fix['lat']:.7f},{fix['lon']:.7f}")
                got_fix = True
                break
            else:
                print(f"  t={el:3d}s  signaux locks={ns:2d}  meilleur C/N0={best:4.1f} dB-Hz  "
                      f"OBS={nobs}  NAV={nnav}  "
                      f"{'(decodage ephemerides...)' if ns>=4 else '(acquisition...)'}")
    except KeyboardInterrupt:
        print("\n[Ctrl-C]")
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT); time.sleep(1)
            if proc.poll() is None: proc.kill()
    # verif finale du fix (utile en mode fichier qui vient de se terminer)
    if not got_fix and os.path.exists(NMEA):
        for ln in open(NMEA).read().splitlines()[::-1]:
            if "GGA" in ln:
                fix = parse_gga(ln)
                if fix and fix["qual"] > 0 and fix["lat"] is not None:
                    print(f"\n  *** FIX (fin de traitement) ***")
                    print(f"  Lat {fix['lat']:.7f}  Lon {fix['lon']:.7f}  Alt {fix['alt']} m  sats={fix['nsat']}")
                    print(f"  -> https://maps.google.com/?q={fix['lat']:.7f},{fix['lon']:.7f}")
                    got_fix = True
                break
    if not got_fix:
        print("\nPas de fix cette fois. Conseils: antenne bien degagee, attendre 1-2 min,")
        print("viser C/N0 > 40 dB-Hz sur >=4 sats. Log: ", LOG, " NMEA: ", NMEA)

if __name__ == "__main__":
    main()
