#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
"""Map of the fixed-target radar result (radar_fixe.py --save), as a local HTML page (Leaflet, Esri satellite / CARTO map tiles).

Back-projection: for each ground point P (horizontal offset e, n from the receiver, same height), each satellite
would see its echo at the extra path dR(P) = |P| - cos(el) (e sin az + n cos az); the map is the sum over the
satellites of max(z, 0) at dR(P) (cells inside the direct-path lobe left out). Where several satellites agree,
the sum peaks: on the reflector if there is one. Also drawn: for each satellite with z > threshold, the ellipse
of its strongest peak (focus at the receiver), the expected target (distance / azimuth given to radar_fixe.py).

The receiver position is the median GNSS fix of the app log ($POS lines); it is only written into the local HTML
file (never printed). The page loads the map tiles (Esri World Imagery, CARTO) when opened;
OpenStreetMap's own tile server refuses pages opened from a local file (no Referer, 403).
Usage: carte_radar.py radar_fixe.npz --log ~/EliseSDR/elisesdr_*.log [--half 2500] [--out carte_radar.html]
       (or --ref LAT,LON for a synthetic test)
"""
import argparse
import base64
import io
import json
import os
import numpy as np

R_E = 6371e3


def median_fix(path):
    llh = []
    for line in open(path, errors="replace"):
        if line.startswith("$POS"):
            f = line.strip().split(",")
            try:
                la, lo = float(f[8]), float(f[9])
            except (ValueError, IndexError):
                continue
            if abs(la) <= 90 and abs(lo) <= 180 and (la, lo) != (0.0, 0.0):
                llh.append((la, lo))
    if len(llh) < 10:
        raise SystemExit("not enough $POS lines in the log")
    a = np.array(llh)
    return float(np.median(a[:, 0])), float(np.median(a[:, 1]))


def backprojection(d, half, step):
    x = np.arange(-half, half + step / 2, step)
    E, N = np.meshgrid(x, x)                                     # row = north index from the south
    r = np.hypot(E, N)
    S = np.zeros_like(E)
    for k in range(len(d["prn"])):
        if not d["testable"][k]:
            continue
        az, el = np.radians(d["az"][k]), np.radians(d["el"][k])
        dr = r - np.cos(el) * (E * np.sin(az) + N * np.cos(az))
        z = np.interp(dr, d["dm"], d["z"][k], left=0.0, right=0.0)
        z[dr < d["lobe"]] = 0.0
        S += np.maximum(z, 0.0)
    return x, S


def ellipse(dr, az, el, n=180):
    """(e, n) points of r(theta) = dr / (1 - cos el cos(theta - az))."""
    th = np.linspace(0, 2 * np.pi, n)
    r = dr / (1 - np.cos(np.radians(el)) * np.cos(th - np.radians(az)))
    return r * np.sin(th), r * np.cos(th)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("npz"); ap.add_argument("--log"); ap.add_argument("--ref")
    ap.add_argument("--half", type=float, default=2500.0); ap.add_argument("--step", type=float, default=20.0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--all", action="store_true", help="also draw (dashed) the ellipse of satellites whose expected "
                    "echo is inside the direct-path lobe (not testable: indicative only)")
    a = ap.parse_args()
    d = dict(np.load(a.npz))
    if a.ref:
        lat0, lon0 = (float(v) for v in a.ref.split(","))
    elif a.log:
        lat0, lon0 = median_fix(os.path.expanduser(a.log))
    else:
        raise SystemExit("--log or --ref needed")
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.npz)), "carte_radar.html")
    k_lat = np.degrees(1 / R_E); k_lon = np.degrees(1 / (R_E * np.cos(np.radians(lat0))))

    def ll(e, n):
        return [lat0 + n * k_lat, lon0 + e * k_lon]

    x, S = backprojection(d, a.half, a.step)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import cm
    vmax = max(float(np.max(S)), 1e-9)
    t = np.clip(S / vmax, 0, 1)
    rgba = cm.turbo(t)
    rgba[..., 3] = np.where(S > 0, 0.15 + 0.6 * t, 0.0)
    buf = io.BytesIO()
    plt.imsave(buf, rgba[::-1], format="png")                     # image row 0 = north
    img = base64.b64encode(buf.getvalue()).decode()
    h = a.half + a.step / 2
    bounds = [ll(-h, -h), ll(h, h)]
    zth = float(d["zth"])
    shapes = []
    colors = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#42d4f4", "#f032e6", "#9a6324"]
    for k in range(len(d["prn"])):
        if not d["testable"][k] and not a.all:
            continue
        w = np.abs(d["dm"] - d["dr"][k]) <= 293.0
        zz = np.where(w, d["z"][k], -np.inf)
        j = int(np.argmax(zz))
        if zz[j] <= zth:
            continue
        e, n = ellipse(float(d["dm"][j]), float(d["az"][k]), float(d["el"][k]))
        shapes.append(dict(pts=[ll(ei, ni) for ei, ni in zip(e, n)], color=colors[k % len(colors)],
                           dash="" if d["testable"][k] else "6 6",
                           label=f"G{int(d['prn'][k]):02d} : écho à {d['dm'][j]:.0f} m de trajet en plus, z {zz[j]:.1f}"
                                 + ("" if d["testable"][k] else " (dans le lobe : indicatif)")))
    CHIP_M = 299792458.0 / 1.023e6
    lobe0 = float(d["lobe"]) - CHIP_M                       # npz "lobe" = main lobe + 1 chip
    sel = (d["dm"] > 0)
    dm_list = [round(float(v), 1) for v in d["dm"][sel]]
    sv = [dict(prn=int(d["prn"][k]), az=float(d["az"][k]), el=float(d["el"][k]),
               z=[round(float(v), 2) for v in d["z"][k][sel]]) for k in range(len(d["prn"]))]
    tgt = ll(float(d["dist"]) * np.sin(np.radians(float(d["az_tgt"]))), float(d["dist"]) * np.cos(np.radians(float(d["az_tgt"]))))
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Radar passif GNSS - cible fixe</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>html,body,#m{{height:100%;margin:0}} .lg{{background:#fff;padding:6px 8px;font:12px sans-serif;line-height:1.5}}</style>
</head><body><div id="m"></div><script>
var m=L.map('m').setView({json.dumps([lat0, lon0])},15);
var sat=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}',{{maxZoom:19,attribution:'Tiles &copy; Esri &mdash; Esri, Maxar, Earthstar Geographics'}}).addTo(m);
var plan=L.tileLayer('https://{{s}}.basemaps.cartocdn.com/light_all/{{z}}/{{x}}/{{y}}{{r}}.png',{{maxZoom:20,subdomains:'abcd',attribution:'&copy; OpenStreetMap contributors &copy; CARTO'}});
L.control.layers({{'satellite':sat,'plan':plan}},{{}},{{position:'bottomleft'}}).addTo(m);
var ov=L.imageOverlay('data:image/png;base64,{img}',{json.dumps(bounds)},{{opacity:1}}).addTo(m);
L.circleMarker({json.dumps([lat0, lon0])},{{radius:6,color:'#000',fillColor:'#2a6df4',fillOpacity:1}}).addTo(m).bindTooltip('récepteur');
L.circle({json.dumps([lat0, lon0])},{{radius:{float(d['dist'])},color:'#555',weight:1,dashArray:'4 4',fill:false}}).addTo(m);
L.circleMarker({json.dumps(tgt)},{{radius:9,color:'#d00',weight:2,fill:false}}).addTo(m).bindTooltip('cible estimée : {float(d["dist"]):.0f} m, azimut {float(d["az_tgt"]):.0f}°');
var sh={json.dumps(shapes)};
var SV={json.dumps(sv)}, DM={json.dumps(dm_list)}, LOBE={lobe0:.1f}, CHIPM={CHIP_M:.1f}, ZTH={zth:g};
var O={json.dumps([lat0, lon0])}, KLAT={float(k_lat)!r}, KLON={float(k_lon)!r};
function zat(z,x){{if(x<=DM[0]||x>=DM[DM.length-1])return NaN;var i=1;while(DM[i]<x)i++;
 var f=(x-DM[i-1])/(DM[i]-DM[i-1]);return z[i-1]+f*(z[i]-z[i-1]);}}
function winmax(z,x){{var b=-1e9,bx=NaN;for(var i=0;i<DM.length;i++)if(Math.abs(DM[i]-x)<=CHIPM&&DM[i]>LOBE&&z[i]>b){{b=z[i];bx=DM[i];}}return [b,bx];}}
m.on('click',function(ev){{var n=(ev.latlng.lat-O[0])/KLAT, e=(ev.latlng.lng-O[1])/KLON;
 var r=Math.hypot(e,n), az=(Math.atan2(e,n)*180/Math.PI+360)%360;
 var h='<b>point cliqué : '+r.toFixed(0)+' m, azimut '+az.toFixed(0)+'&deg;</b><table style="font:12px sans-serif">'+
  '<tr><th>sat</th><th>trajet en plus</th><th>z</th><th>max &plusmn;1 chip</th><th></th></tr>';
 SV.forEach(function(s){{var a=s.az*Math.PI/180, c=Math.cos(s.el*Math.PI/180);
  var dr=r-c*(e*Math.sin(a)+n*Math.cos(a)), z=zat(s.z,dr), w=winmax(s.z,dr);
  var ok=dr>LOBE+0.5*CHIPM;
  h+='<tr><td>G'+s.prn+'</td><td>'+dr.toFixed(0)+' m</td><td>'+(isNaN(z)?'-':z.toFixed(1))+'</td><td>'+
   (w[0]>-1e8?w[0].toFixed(1)+' @ '+w[1].toFixed(0)+' m':'-')+'</td><td>'+
   (ok?(w[0]>ZTH?'<b style="color:#080">écho ?</b>':'rien'):'<span style="color:#888">dans le lobe</span>')+'</td></tr>';}});
 L.popup().setLatLng(ev.latlng).setContent(h+'</table><small>lobe du trajet direct : &lt; '+(LOBE+0.5*CHIPM).toFixed(0)+
  ' m de trajet en plus (non testable)</small>').openOn(m);}});
sh.forEach(function(s){{L.polyline(s.pts,{{color:s.color,weight:2,dashArray:s.dash}}).addTo(m).bindTooltip(s.label);}});
var lg=L.control({{position:'topright'}});
lg.onAdd=function(){{var d=L.DomUtil.create('div','lg');d.innerHTML='<b>Radar passif GNSS (cible fixe)</b><br>'+
 'couleur : somme des scores z des satellites (rétroprojection)<br>'+
 '<span style="color:#d00">&#9711;</span> cible estimée ; pointillés : {float(d["dist"]):.0f} m<br>'+
 (sh.length?sh.map(function(s){{return '<span style="color:'+s.color+'">&#9473;</span> '+s.label;}}).join('<br>'):'aucun satellite au-dessus du seuil')+
 '<br><i>clic sur la carte : distance, azimut et score de chaque satellite au point</i>'+
 '<br><label><input type="checkbox" checked onchange="this.checked?ov.addTo(m):m.removeLayer(ov)"> rétroprojection</label>';return d;}};
lg.addTo(m);
</script></body></html>"""
    with open(out, "w") as f:
        f.write(html)
    print(f"written {out} (local file: contains the receiver position)")
    print(f"{len(shapes)} satellite ellipse(s) above z {zth:g}")
    te = float(d["dist"]) * np.sin(np.radians(float(d["az_tgt"])))
    tn = float(d["dist"]) * np.cos(np.radians(float(d["az_tgt"])))
    for i, (pe, pn, v) in enumerate(local_maxima(x, S)):
        print(f"back-projection maximum {i + 1}: sum z {v:.1f}, {np.hypot(pe, pn):.0f} m from the receiver, azimuth "
              f"{(np.degrees(np.arctan2(pe, pn)) + 360) % 360:.0f} deg, {np.hypot(pe - te, pn - tn):.0f} m from the expected target")


def local_maxima(x, S, k=3, border=3, min_sep=150.0):
    """Top-k local maxima of S (3x3 neighbourhood), away from the grid border (where an ellipse that leaves the
    grid makes a false maximum), at least min_sep m apart. Returns [(e, n, value)]."""
    n = S.shape[0]
    P = np.pad(S, 1, constant_values=-np.inf)
    nb = np.max([P[1 + di:n + 1 + di, 1 + dj:n + 1 + dj] for di in (-1, 0, 1) for dj in (-1, 0, 1)
                 if (di, dj) != (0, 0)], axis=0)
    m = (S > 0) & (S >= nb)
    m[:border, :] = m[-border:, :] = m[:, :border] = m[:, -border:] = False
    ii, jj = np.nonzero(m)
    out = []
    for o in np.argsort(-S[ii, jj]):
        e, nn, v = x[jj[o]], x[ii[o]], float(S[ii[o], jj[o]])
        if all(np.hypot(e - a, nn - b) >= min_sep for a, b, _ in out):
            out.append((e, nn, v))
        if len(out) == k:
            break
    return out


if __name__ == "__main__":
    main()
