import sys, numpy as np
# deux fichiers INT8X2 (valeurs +-1, +-3, Q tel qu'enregistre) -> RAW8 Pocket SDR (CH1 bits 0-3, CH2 bits 4-7)
# Pocket SDR lit INT8X2 en (I, -Q) et RAW8 avec valI = {1,3,-1,-3}, valQ = {-1,-3,1,3} : meme code pour I et Q.
lut = np.zeros(7, np.uint8); lut[[1+3, 3+3, -1+3, -3+3]] = [0, 1, 2, 3]
f1, f2, out = sys.argv[1:4]; N = 12_000_000
with open(f1, 'rb') as a, open(f2, 'rb') as b, open(out, 'wb') as o:
    while True:
        x = np.frombuffer(a.read(2*N), np.int8); y = np.frombuffer(b.read(2*N), np.int8)
        n = min(len(x), len(y)) // 2 * 2
        if n == 0: break
        x, y = lut[x[:n] + 3], lut[y[:n] + 3]
        o.write((x[0::2] | x[1::2] << 2 | y[0::2] << 4 | y[1::2] << 6).astype(np.uint8).tobytes())
