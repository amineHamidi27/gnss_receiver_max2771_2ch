% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% POURSUITE_UN_PRN  Notre chaine pour un satellite : acquisition (20 ms) -> poursuite -> navigation.
%   poursuite_un_prn(file, prn, dur, outmat)
%   Ecrit outmat (format -v7, lisible par Python) : vecteurs de poursuite (1 ms) et sous-trames.
% Lance un satellite par processus Octave (voir run_poursuite_maison.sh) : 5 satellites x 240 s
% en ~10 min au lieu de ~45 min a la suite.

function poursuite_un_prn(file, prn, dur, outmat)
  [x, fs] = read_gnss(file, 0.02, 0);
  a = acquire_l1ca(x, fs, prn, struct('dopMax', 5000, 'dopStep', 100, 'thr', 0, 'thrRel', 0));
  clear x
  t = track_l1ca(file, prn, a(1).doppler, a(1).codephase, struct('dur', dur));
  n = nav_l1ca(t);
  S = struct('prn', prn, 'acq_dop', a(1).doppler, 'acq_cp', a(1).codephase, ...
             't', t.t, 'I', t.I, 'Q', t.Q, 'E', t.E, 'L', t.L, 'dop', t.dop, 'perr', t.perr, ...
             'fine', t.fine, 'cn0', t.cn0, 'lock', t.lock, 'bitoff', n.bitoff, 'hist', n.hist, ...
             'sf_start', [n.sf.start], 'sf_id', [n.sf.id], 'sf_tow', [n.sf.tow], 'sf_par', [n.sf.parity]);
  save('-v7', outmat, 'S');
  printf('G%02d : %d sous-trames, %d/%d mots a parite juste\n', prn, numel(n.sf), sum([n.sf.parity]), 10 * numel(n.sf));
end
