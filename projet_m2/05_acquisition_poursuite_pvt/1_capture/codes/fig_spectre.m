% Etape 1 du cours 5 : spectre et spectrogramme de la capture (verifie que le signal est present)
%   octave-cli --eval "fig_spectre"   (depuis 1_capture/codes)
f = '../../../../data/cours5/ch2_L1_12MHz_90s.bin';
[x, fs, fo] = read_gnss(f, 0.02, 1.0);           % 20 ms a partir de t = 1 s
plot_spectrum(x, fs, fo, '../spectre_capture.png');
