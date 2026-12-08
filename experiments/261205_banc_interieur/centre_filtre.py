import sys, numpy as np
FS=24e6; N=int(2*FS); NFFT=4096
for p in sys.argv[1:]:
    r=np.fromfile(p,np.int8,count=2*N,offset=2*int(1*FS)).astype(np.float32)
    z=r[0::2]+1j*r[1::2]; z-=z.mean()
    w=np.hanning(NFFT).astype(np.float32); acc=np.zeros(NFFT)
    for k in range(0,z.size-NFFT,NFFT//2): acc+=np.abs(np.fft.fft(z[k:k+NFFT]*w))**2
    f=np.fft.fftshift(np.fft.fftfreq(NFFT,1/FS)); P=np.fft.fftshift(acc)
    P=np.convolve(P,np.ones(31)/31,'same')        # lisse (et efface les raies)
    floor=np.median(P[np.abs(f)>9e6]); S=P-floor  # retire le plancher de quantification
    db=10*np.log10(np.maximum(S,1e-12)/S.max())
    out=[f"{p.split('_')[-1]}"]
    for lvl in (3,6,10):
        m=f[db>-lvl]; out.append(f"-{lvl}dB: {m.min()/1e6:+.2f}..{m.max()/1e6:+.2f} centre {0.5*(m.min()+m.max())/1e3:+.0f} kHz")
    band=np.abs(f)<6e6; c=np.sum(f[band]*S[band])/np.sum(S[band])
    out.append(f"barycentre {c/1e3:+.0f} kHz")
    print(" | ".join(out))
