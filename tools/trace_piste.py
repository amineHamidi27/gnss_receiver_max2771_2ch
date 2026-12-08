#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
"""
Trace d'une piste (marche, tour de terrain...) à partir d'un fichier .pos (RTKLIB / appli EliseSDR) ou .gpx,
comme une montre de sport : carte HTML (orthophoto IGN ou OpenStreetMap), points colorés par qualité
(vert FIX, orange FLOAT, gris SINGLE), distance parcourue, cercle ajusté (rayon, diamètre, circonférence)
et écart entre le départ et l'arrivée.

    python3 tools/trace_piste.py <fichier.pos|.gpx> [-o carte.html] [--qmax 2] [--t0 hh:mm:ss] [--t1 hh:mm:ss]

  --qmax 2  : n'utilise que FIX (1) et FLOAT (2) pour la distance et le cercle (5 = tout, y compris SINGLE)
  --sdmax 0.5 : et seulement les points dont l'incertitude horizontale annoncée (sdn, sde du .pos) est < 0,5 m
  --t0/--t1 : ne garde que cette plage horaire (heure du fichier, GPST pour un .pos)

Distance : un pas n'est compté que lorsque la position s'est éloignée du dernier point compté de plus de
0,20 m (FIX), 0,5 m (FLOAT) ou 3 m (SINGLE) : le bruit d'une antenne immobile ne fait pas monter la distance.
La carte s'ouvre dans un navigateur (Leaflet et les tuiles sont chargés depuis internet). Elle contient la
position : ne pas la publier telle quelle.
"""
import argparse
import html
import json
import math
import os
import re
import sys

R = 6378137.0
STEP = {1: 0.20, 2: 0.50}           # m, pas minimal compté par qualité ; autres : 3 m
QNAME = {1: "FIX", 2: "FLOAT", 4: "DGPS", 5: "SINGLE"}
QCOL = {1: "#1eb45a", 2: "#f2a33a", 4: "#4a90d9", 5: "#9a9a9a"}


def read_pos(path):
    pts = []
    for l in open(path, errors="replace"):
        if l.startswith("%") or not l.strip():
            continue
        s = l.split()
        try:
            sd = math.hypot(float(s[7]), float(s[8])) if len(s) > 8 else 0.0      # incertitude horizontale annoncée (m)
            pts.append(dict(t=s[1][:12], lat=float(s[2]), lon=float(s[3]), h=float(s[4]), q=int(s[5]), ns=int(s[6]), sd=sd))
        except (IndexError, ValueError):
            continue
    return pts


def read_gpx(path):
    txt = open(path, errors="replace").read()
    pts = []
    for m in re.finditer(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)">(.*?)</trkpt>', txt, re.S):
        body = m.group(3)
        t = re.search(r"<time>[^T]*T([\d:.]+)", body)
        e = re.search(r"<ele>([-\d.]+)</ele>", body)
        pts.append(dict(t=t.group(1)[:12] if t else "", lat=float(m.group(1)), lon=float(m.group(2)),
                        h=float(e.group(1)) if e else 0.0, q=5, ns=0, sd=0.0))
    return pts


def sec(t):
    try:
        h, m, s = t.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    except ValueError:
        return None


def enu(p, o):
    """Coordonnées locales (m) Est/Nord du point p autour de l'origine o (approximation plane, < 10 km)."""
    la = math.radians(o["lat"])
    return ((p["lon"] - o["lon"]) * math.pi / 180 * R * math.cos(la), (p["lat"] - o["lat"]) * math.pi / 180 * R)


def fit_circle(xy):
    """Cercle des moindres carrés (méthode de Kasa) : centre, rayon, écart radial rms."""
    n = len(xy)
    if n < 10:
        return None
    mx = sum(x for x, _ in xy) / n
    my = sum(y for _, y in xy) / n
    u = [(x - mx, y - my) for x, y in xy]
    suu = sum(a * a for a, _ in u); svv = sum(b * b for _, b in u); suv = sum(a * b for a, b in u)
    suuu = sum(a ** 3 for a, _ in u); svvv = sum(b ** 3 for _, b in u)
    suvv = sum(a * b * b for a, b in u); svuu = sum(b * a * a for a, b in u)
    det = suu * svv - suv * suv
    if abs(det) < 1e-9:
        return None
    a = 0.5 * (suuu + suvv); b = 0.5 * (svvv + svuu)
    uc = (a * svv - b * suv) / det; vc = (b * suu - a * suv) / det
    r = math.sqrt(uc * uc + vc * vc + (suu + svv) / n)
    cx, cy = uc + mx, vc + my
    res = [math.hypot(x - cx, y - cy) - r for x, y in xy]
    rms = math.sqrt(sum(e * e for e in res) / n)
    # part du cercle parcourue (secteurs de 10° couverts)
    sect = {int((math.degrees(math.atan2(y - cy, x - cx)) + 360) % 360 // 10) for x, y in xy}
    return cx, cy, r, rms, len(sect) / 36


def stats(pts, qmax, sdmax):
    use = [p for p in pts if p["q"] <= qmax and p["sd"] <= sdmax]
    o = use[0] if use else pts[0]
    dist = 0.0
    anchor = None
    vmax = 0.0
    prev = None
    for p in use:
        x, y = enu(p, o)
        if anchor is None:
            anchor = (x, y)
        else:
            d = math.hypot(x - anchor[0], y - anchor[1])
            if d > STEP.get(p["q"], 3.0):
                dist += d
                anchor = (x, y)
        if prev is not None:
            dt = (sec(p["t"]) or 0) - (sec(prev[2]) or 0)
            if 0 < dt <= 2:
                vmax = max(vmax, math.hypot(x - prev[0], y - prev[1]) / dt)
        prev = (x, y, p["t"])
    xy = [enu(p, o) for p in use]
    circ = fit_circle(xy)
    k = min(20, len(use) // 4)
    gap = None
    if k >= 3:
        a = [sum(c) / k for c in zip(*xy[:k])]
        b = [sum(c) / k for c in zip(*xy[-k:])]
        gap = math.hypot(a[0] - b[0], a[1] - b[1])
    t0, t1 = sec(pts[0]["t"]), sec(pts[-1]["t"])
    return dict(n=len(pts), nuse=len(use), dist=dist, vmax=vmax, circle=circ, gap=gap, origin=o,
                dur=(t1 - t0) if t0 is not None and t1 is not None else None,
                count={q: sum(p["q"] == q for p in pts) for q in sorted({p["q"] for p in pts})})


def circle_latlon(c, o, npt=120):
    cx, cy, r = c[0], c[1], c[2]
    la = math.radians(o["lat"])
    out = []
    for i in range(npt + 1):
        a = 2 * math.pi * i / npt
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        out.append([o["lat"] + y / R * 180 / math.pi, o["lon"] + x / (R * math.cos(la)) * 180 / math.pi])
    return out


def report(st, name, qmax):
    lines = [f"{name}", f"{st['n']} points"
             + (f", {st['dur'] / 60:.1f} min" if st["dur"] else "")
             + " ; " + ", ".join(f"{QNAME.get(q, q)} {n}" for q, n in st["count"].items()),
             f"Distance (qualité ≤ {QNAME.get(qmax, qmax)}, {st['nuse']} points utilisés) : {st['dist']:.1f} m"]
    if st["vmax"]:
        lines.append(f"Vitesse max : {st['vmax']:.1f} m/s ({st['vmax'] * 3.6:.1f} km/h)")
    c = st["circle"]
    if c and (c[4] < 0.5 or c[2] < 1.0):
        c = st["circle"] = None             # moins d'un demi-tour : pas de cercle
    if c:
        lines.append(f"Cercle ajusté : rayon {c[2]:.2f} m, diamètre {2 * c[2]:.2f} m, circonférence "
                     f"{2 * math.pi * c[2]:.1f} m ; écart au cercle {c[3] * 100:.0f} cm rms ; "
                     f"{c[4] * 100:.0f} % du tour couvert")
    if st["gap"] is not None:
        lines.append(f"Écart départ / arrivée (moyenne de 20 points) : {st['gap'] * 100:.0f} cm")
    return lines


def write_html(path, pts, st, lines, qmax):
    segs = []                                    # segments de même qualité
    for p in pts:
        ll = [round(p["lat"], 9), round(p["lon"], 9)]
        if segs and segs[-1]["q"] == p["q"]:
            segs[-1]["ll"].append(ll)
        else:
            if segs:
                segs[-1]["ll"].append(ll)        # relie au segment suivant
            segs.append(dict(q=p["q"], ll=[ll]))
    dots = [[round(p["lat"], 9), round(p["lon"], 9), p["q"], p["t"], p["ns"]] for p in pts]
    circ = circle_latlon(st["circle"], st["origin"]) if st["circle"] else []
    data = json.dumps(dict(segs=segs, dots=dots, circ=circ, col=QCOL,
                           start=dots[0][:2], end=dots[-1][:2]))
    info = "<br>".join(html.escape(l) for l in lines)
    page = f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>Piste EliseSDR</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>html,body,#map{{height:100%;margin:0}} #info{{position:absolute;top:10px;right:10px;z-index:1000;
background:rgba(255,255,255,.93);padding:10px 12px;font:13px/1.45 sans-serif;border-radius:6px;max-width:420px}}
.lg span{{display:inline-block;width:10px;height:10px;border-radius:5px;margin:0 4px 0 10px}}</style></head>
<body><div id="map"></div><div id="info">{info}<div class="lg"><span style="background:{QCOL[1]}"></span>FIX
<span style="background:{QCOL[2]}"></span>FLOAT<span style="background:{QCOL[5]}"></span>SINGLE</div></div>
<script>
const D={data};
const ign=L.tileLayer('https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=ORTHOIMAGERY.ORTHOPHOTOS&STYLE=normal&TILEMATRIXSET=PM&FORMAT=image/jpeg&TILEMATRIX={{z}}&TILEROW={{y}}&TILECOL={{x}}',
  {{maxNativeZoom:19,maxZoom:24,attribution:'© IGN'}});
const osm=L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png',{{maxNativeZoom:19,maxZoom:24,attribution:'© OpenStreetMap'}});
const map=L.map('map',{{layers:[ign],maxZoom:24}});
L.control.layers({{'Orthophoto IGN':ign,'OpenStreetMap':osm}}).addTo(map);
L.control.scale({{imperial:false,maxWidth:200}}).addTo(map);
const all=[];
for(const s of D.segs){{L.polyline(s.ll,{{color:D.col[s.q]||'#9a9a9a',weight:4,opacity:.9}}).addTo(map);all.push(...s.ll);}}
for(const d of D.dots){{L.circleMarker([d[0],d[1]],{{radius:2.5,color:D.col[d[2]]||'#9a9a9a',weight:1,fillOpacity:1}})
  .bindTooltip(d[3]+'  Q'+d[2]+'  ns '+d[4]).addTo(map);}}
if(D.circ.length) L.polyline(D.circ,{{color:'#3b6fd8',weight:2,dashArray:'6 6'}}).addTo(map).bindTooltip('cercle ajusté');
L.marker(D.start,{{title:'départ'}}).addTo(map).bindTooltip('départ');
L.circleMarker(D.end,{{radius:7,color:'#d33',weight:3,fill:false}}).addTo(map).bindTooltip('arrivée');
map.fitBounds(L.latLngBounds(all).pad(0.15));
</script></body></html>
"""
    open(path, "w").write(page)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fichier")
    ap.add_argument("-o", "--out")
    ap.add_argument("--qmax", type=int, default=2)
    ap.add_argument("--sdmax", type=float, default=0.5, help="incertitude horizontale max (m) d'un point utilisé")
    ap.add_argument("--t0")
    ap.add_argument("--t1")
    a = ap.parse_args()
    pts = read_gpx(a.fichier) if a.fichier.lower().endswith(".gpx") else read_pos(a.fichier)
    if a.t0 or a.t1:
        t0 = sec(a.t0) if a.t0 else -1
        t1 = sec(a.t1) if a.t1 else 1e9
        pts = [p for p in pts if t0 <= (sec(p["t"]) or 0) <= t1]
    if len(pts) < 2:
        sys.exit("pas assez de points")
    st = stats(pts, a.qmax, a.sdmax)
    lines = report(st, os.path.basename(a.fichier), a.qmax)
    out = a.out or os.path.splitext(a.fichier)[0] + "_carte.html"
    write_html(out, pts, st, lines, a.qmax)
    print("\n".join(lines))
    print(f"carte : {out}")


if __name__ == "__main__":
    main()
