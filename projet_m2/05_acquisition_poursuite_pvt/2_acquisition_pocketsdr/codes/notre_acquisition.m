% Etape 2 du cours 5 : notre acquisition GPS L1 C/A (MATLAB/Octave) sur la meme capture que pocket_acq.py
%   octave-cli --eval "notre_acquisition"   (depuis 2_acquisition_pocketsdr/codes)
f = '../../../../data/acq_261012/ch1_L1_12MHz_245s.bin';   % capture du 12/10 (CH1, L1, 245 s)
[x, fs] = read_gnss(f, 0.02, 0.0);                    % 20 ms au debut du fichier (comme pocket_acq.py)
opt.dopMax = 15000;                                    % meme plage Doppler que pocket_acq.py -d 15000
res = acquire_l1ca(x, fs, 1:32, opt);
fid = fopen('../notre_acquisition.txt', 'w');
fprintf(fid, 'PRN  Doppler(Hz)  code(chips)  metrique\n');
for r = res(:)', fprintf(fid, '%3d  %+8d  %9.1f  %7.1f\n', r.prn, r.doppler, r.codephase, r.metric); end
fclose(fid); type('../notre_acquisition.txt');
% carte frequence-code du satellite le plus fort -> fichier .mat, tracee par fig_carte_prn.py
% (Octave ne peut pas imprimer une figure sans affichage graphique ici)
r = res(1); caf = r.caf; prn = r.prn; metric = r.metric; dopp = -opt.dopMax:250:opt.dopMax;
save('-v7', '../../../../data/acq_261012/carte_prn.mat', 'caf', 'prn', 'metric', 'dopp', 'fs');
