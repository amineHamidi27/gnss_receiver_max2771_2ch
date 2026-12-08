#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
"""
Saut de phase GPS L1 du rover (carte MAX2771) contre la base ENSMM, sans RTKLIB.
- DD rover/base moins la géométrie (éphémérides diffusées), référence G24 : sauts > 0,25 cycle.
- Différence entre satellites sur UN récepteur, dérivée seconde : dit si le saut vient du rover ou de la base.
À lancer dans le dossier qui contient rov.obs, base.obs, base.nav (convbin) et v_gpsonly.pos (position flottante).
"""
import numpy as np, collections
C=299792458.0; LAM=C/1575.42e6; MU=3.986005e14; OM=7.2921151467e-5
def rnx_obs(f, code):
    hdr,body=open(f).read().split("END OF HEADER")
    types={}
    for l in hdr.splitlines():
        if "SYS / # / OBS TYPES" in l and l[0]!=' ': types[l[0]]=l[7:58].split()
    out=collections.defaultdict(dict); t=None
    for l in body.splitlines():
        if l.startswith('>'):
            p=l[2:].split(); t=int(p[3])*3600+int(p[4])*60+round(float(p[5])); continue
        if t is None or l[0]!='G': continue
        ty=types['G']; vals={}
        for i,k in enumerate(ty):
            s=l[3+16*i:3+16*i+14].strip(); vals[k]=float(s) if s else None
        if vals.get('C1C') and vals.get('L1C'): out[t][l[:3]]=(vals['C1C'],vals['L1C'])
    return out
def rnx_nav(f):
    body=open(f).read().split("END OF HEADER")[1].splitlines(); E={}
    i=0
    while i<len(body):
        l=body[i]
        if l[:1]=='G':
            rec=[l[23:]]+[x[4:] for x in body[i+1:i+8]]
            nums=[]
            for r in rec:
                r=r.replace('D','E')
                for k in range(0,len(r.rstrip()),19):
                    s=r[k:k+19].strip()
                    if s: nums.append(float(s))
            E.setdefault(l[:3],[]).append(nums); i+=8
        else: i+=1
    return E
def satpos(e,tsow):
    (af0,af1,af2,iode,crs,dn,m0,cuc,ecc,cus,sqa,toe,cic,om0,cis,i0,crc,w,omd,idot)=e[:20]
    tk=tsow-toe; A=sqa**2; n=np.sqrt(MU/A**3)+dn; M=m0+n*tk; Ek=M
    for _ in range(10): Ek=M+ecc*np.sin(Ek)
    v=np.arctan2(np.sqrt(1-ecc**2)*np.sin(Ek),np.cos(Ek)-ecc); u=v+w
    du=cus*np.sin(2*u)+cuc*np.cos(2*u); dr=crs*np.sin(2*u)+crc*np.cos(2*u); di=cis*np.sin(2*u)+cic*np.cos(2*u)
    u+=du; r=A*(1-ecc*np.cos(Ek))+dr; ii=i0+di+idot*tk
    x,y=r*np.cos(u),r*np.sin(u); Om=om0+(omd-OM)*tk-OM*toe
    return np.array([x*np.cos(Om)-y*np.cos(ii)*np.sin(Om), x*np.sin(Om)+y*np.cos(ii)*np.cos(Om), y*np.sin(ii)])
def rng(e,tsow,rx):
    tau=0.07
    for _ in range(3):
        p=satpos(e,tsow-tau); a=OM*tau
        p=np.array([p[0]*np.cos(a)+p[1]*np.sin(a), -p[0]*np.sin(a)+p[1]*np.cos(a), p[2]])
        rr=np.linalg.norm(p-rx); tau=rr/C
    return rr,p
import sys
rov=rnx_obs("rov.obs",'1C'); bas=rnx_obs("base.obs",'1C'); nav=rnx_nav("base.nav")
BX=np.array([4313726.9591,452872.5035,4661056.3655])
# rover position: median of float RTK solution (llh) -> ecef
lat,lon,h=np.median(np.array([[float(x) for x in l.split()[2:5]] for l in open("v_gpsonly.pos") if l[0]!='%' and l.split()[5]=='2']),axis=0)
a=6378137.0; f=1/298.257223563; e2=f*(2-f); la,lo=np.radians(lat),np.radians(lon); N=a/np.sqrt(1-e2*np.sin(la)**2)
RX=np.array([(N+h)*np.cos(la)*np.cos(lo),(N+h)*np.cos(la)*np.sin(lo),(N*(1-e2)+h)*np.sin(la)])
SOW0=5*86400  # 2026-12-05 is a Saturday -> sow = 6*86400 + tod
SOW0=6*86400
ts=sorted(set(rov)&set(bas)); REF='G24'
def eph(s,t): return min(nav[s],key=lambda e:abs(e[11]-t))
series=collections.defaultdict(list)
for t in ts:
    sow=SOW0+t; r,b=rov[t],bas[t]
    if REF not in r or REF not in b: continue
    def sd(s):
        e=eph(s,sow); g1,_=rng(e,sow,RX); g2,_=rng(e,sow,BX)
        return (r[s][1]-b[s][1])*LAM-(g1-g2), (r[s][0]-b[s][0])-(g1-g2)
    p0,c0=sd(REF)
    for s in r:
        if s==REF or s not in b or s not in nav: continue
        p,c=sd(s); series[s].append((t,(p-p0)/LAM,(c-c0)))
for s in sorted(series):
    a_=np.array(series[s]); t,ph,co=a_.T
    ph=ph-np.round(np.median(ph)); 
    d=np.diff(ph); tr=np.polyfit(t,ph,1)
    res=ph-np.polyval(tr,t)
    jumps=[(int(t[i+1]-t[0]),round(d[i],2)) for i in range(len(d)) if abs(d[i]-np.median(d))>0.25]
    print(f"{REF}-{s}: n={len(t):3d} pente {tr[0]*60:+.2f} cyc/min  rms(phase détrendée) {res.std():.3f} cyc  code-phase rms {np.std(co-ph*LAM):.2f} m  sauts>0.25cyc: {jumps[:8]}")
print("\n--- différence entre satellites, UN SEUL récepteur (horloge récepteur éliminée), quadratique retirée par fenêtre de 20 s ---")
for name,obs,X in (("rover",rov,RX),("base",bas,BX)):
    for s in ["G10","G12","G13","G23"]:
        tt=[];v=[]
        for t in ts:
            o=obs[t]
            if REF in o and s in o:
                sow=SOW0+t
                g=rng(eph(s,sow),sow,X)[0]-rng(eph(REF,sow),sow,X)[0]
                tt.append(t); v.append(o[s][1]-o[REF][1]-g/LAM)
        tt=np.array(tt); v=np.array(v)
        # second difference removes smooth clock/atmo terms; a step of 0.5 shows as +0.5 then -0.5
        d2=np.diff(v,2)
        idx=[(int(tt[i+1]-tt[0]),round(d2[i],2)) for i in range(len(d2)) if abs(d2[i])>0.3]
        print(f"{name:5s} {REF}-{s}: diff2 rms {d2.std():.3f} cyc, sauts: {idx[:10]}")
