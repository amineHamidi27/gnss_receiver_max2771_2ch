% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% Cours 4c : bilan de liaison GNSS (pourquoi le signal est sous le bruit).
% Reproduit les chiffres du PDF pour GPS L1.
%
%   budget_liaison()            % GPS L1 par defaut
%   budget_liaison(f, d, Ptx, B, gant)

function budget_liaison(f_Hz, d_m, Ptx_dBm, B_Hz, gant_dB)
  if nargin < 1, f_Hz  = 1575.42e6; end     % L1
  if nargin < 2, d_m   = 20000e3;   end     % altitude GPS ~20 000 km
  if nargin < 3, Ptx_dBm = 47;      end     % 50 W emis par le satellite
  if nargin < 4, B_Hz  = 2e6;       end     % bande L1 ~2 MHz
  if nargin < 5, gant_dB = 13;      end     % gains d'antenne (~13 dB)

  % pertes espace libre (Free Space Path Loss)
  FSPL = 20*log10(f_Hz) + 20*log10(d_m) - 147.55;
  Prx  = Ptx_dBm - FSPL + gant_dB;

  % bruit thermique : -174 dBm/Hz x bande
  N_dBm = -174 + 10*log10(B_Hz);
  SNR   = Prx - N_dBm;

  printf('--- Bilan de liaison GNSS ---\n');
  printf('Frequence        : %.3f MHz\n', f_Hz/1e6);
  printf('Distance         : %.0f km\n', d_m/1e3);
  printf('Puissance emise  : %.0f dBm (%.0f W)\n', Ptx_dBm, 10^((Ptx_dBm-30)/10));
  printf('FSPL             : %.1f dB\n', FSPL);
  printf('Puissance recue  : %.0f dBm (gains antenne %+d dB)\n', Prx, gant_dB);
  printf('Bruit thermique  : %.0f dBm (bande %.1f MHz)\n', N_dBm, B_Hz/1e6);
  printf('SNR              : %.0f dB  => signal %s le bruit\n', SNR, ...
    ternaire(SNR<0, 'SOUS', 'au-dessus de'));
  printf('C/N0             : %.0f dB-Hz\n', Prx - (-174));
end

function r = ternaire(c, a, b)
  if c, r = a; else, r = b; end
end
