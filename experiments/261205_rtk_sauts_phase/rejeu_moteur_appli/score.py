import sys, numpy as np
ref=np.load("/home/amine/Desktop/gnss_receiver_max2771/data/exp_261205_rtk/reference_llh.npy"); R=6378137.0; c=np.cos(np.radians(ref[0]))
def s(t): h,m,x=map(float,t.split(":")); return h*3600+m*60+x
for f in sys.argv[1:]:
    rows=[l.split() for l in open(f) if not l.startswith("%")]
    rows=[r for r in rows if r[5] in "12"]
    if not rows: print(f, "aucune solution"); continue
    t0=s(rows[0][1]); e=lambda r: np.array([(float(r[3])-ref[1])*np.pi/180*R*c,(float(r[2])-ref[0])*np.pi/180*R,float(r[4])-ref[2]])
    fx=[(r,e(r)) for r in rows if r[5]=="1"]; ok=[x for r,x in fx if np.linalg.norm(x)<0.05]; bad=[(r,x) for r,x in fx if np.linalg.norm(x)>=0.05]
    ts=[r[1] for r in rows]; good={r[1] for r,x in fx if np.linalg.norm(x)<0.05}
    st=next((round(s(t)-t0) for i,t in enumerate(ts) if t in good and len(ts[i:i+30])==30 and sum(x in good for x in ts[i:i+30])>=27),None)
    E=np.array(ok) if ok else np.zeros((1,3))
    print(f"{f:28s} {len(rows)} ép. fix {len(fx)} justes {len(ok)} FAUX {len(bad)} | 1er fix {round(s(fx[0][0][1])-t0) if fx else '-'} s, stable {st} s | std ENU {(E.std(0)*100).round(1)} cm"+ (f" | pire faux {max(np.linalg.norm(x) for r,x in bad)*100:.0f} cm" if bad else ""))
