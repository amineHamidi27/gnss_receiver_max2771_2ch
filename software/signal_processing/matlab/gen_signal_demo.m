% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% GEN_SIGNAL_DEMO  Genere une capture GPS L1 C/A synthetique (zero-IF, I/Q),
% pour tester la chaine sans materiel.
%   [x, fs, truth] = gen_signal_demo(fs, dur, sats, cn0)
%     fs   : freq d'echantillonnage (Hz), defaut 4.092e6
%     dur  : duree (s), defaut 0.1
%     sats : [prn doppler(Hz) codephase(chips)] par ligne
%     cn0  : C/N0 (dB-Hz), defaut 45
%   truth : la table sats utilisee (verite terrain).

function [x, fs, truth] = gen_signal_demo(fs, dur, sats, cn0)
  if nargin < 1 || isempty(fs),  fs  = 4.092e6; end
  if nargin < 2 || isempty(dur), dur = 0.1; end
  if nargin < 3 || isempty(sats)
    sats = [ 5  1200   345.0;
            12 -2500   810.5;
            20  3100    57.3 ];
  end
  if nargin < 4 || isempty(cn0), cn0 = 45; end

  N = round(fs * dur);
  t = (0:N-1).' / fs;
  Rc = 1.023e6;                              % debit chip C/A
  amp = sqrt(2 * 10^(cn0/10) / fs);          % amplitude pour ce C/N0 (bruit unite)
  x = (randn(N,1) + 1i*randn(N,1)) / sqrt(2);  % bruit complexe, puissance 1

  for k = 1:size(sats,1)
    prn = sats(k,1); fd = sats(k,2); cp = sats(k,3);
    code = gen_ca_code(prn);
    % indice de chip pour chaque echantillon (Doppler sur le code inclus)
    chip = mod(floor((t * Rc * (1 + fd/1575.42e6)) + cp), 1023) + 1;
    carr = exp(1i * 2*pi * fd .* t);         % porteuse Doppler (bande de base)
    x = x + amp * code(chip).' .* carr;
  end
  truth = sats;
end
