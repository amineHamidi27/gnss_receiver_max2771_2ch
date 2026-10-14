% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% GEN_CA_CODE  Generateur du code C/A GPS L1 (IS-GPS-200, registres G1/G2).
%   code = gen_ca_code(prn) renvoie les 1023 chips du PRN (1..32) en +1/-1.

function code = gen_ca_code(prn)
  % selecteurs de phase G2 (table 3-Ia), colonnes = retards [tap1 tap2]
  g2taps = [2 6; 3 7; 4 8; 5 9; 1 9; 2 10; 1 8; 2 9; 3 10; 2 3; ...
            3 4; 5 6; 6 7; 7 8; 8 9; 9 10; 1 4; 2 5; 3 6; 4 7; ...
            5 8; 6 9; 1 3; 4 6; 5 7; 6 8; 7 9; 8 10; 1 6; 2 7; 3 8; 4 9];
  if prn < 1 || prn > 32, error('PRN hors de 1..32'); end
  a = g2taps(prn, 1); b = g2taps(prn, 2);

  g1 = ones(1, 10); g2 = ones(1, 10);
  code = zeros(1, 1023);
  for i = 1:1023
    code(i) = xor(g1(10), xor(g2(a), g2(b)));
    f1 = xor(g1(3), g1(10));                                   % 1 + x^3 + x^10
    f2 = mod(g2(2)+g2(3)+g2(6)+g2(8)+g2(9)+g2(10), 2);         % 1+x^2+x^3+x^6+x^8+x^9+x^10
    g1 = [f1 g1(1:9)];
    g2 = [f2 g2(1:9)];
  end
  code = 1 - 2 * code;   % {0,1} -> {+1,-1}
end
