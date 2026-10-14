% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% Cours 4b : modulation BOC de Galileo E1 (Binary Offset Carrier).
% GPS L1 C/A est un BPSK simple ; Galileo E1 ajoute une SOUS-PORTEUSE qui scinde le spectre
% en deux lobes autour de la porteuse (d'ou une bande ~2x plus large, ~8 MHz utiles).
%
% Suit la formule du PDF (OS SIS ICD) : E1 = sqrt(10/11)*BOC(1,1) + sqrt(1/11)*BOC(6,1)
%   sce1a = sqrt(10/11)*sign(sin(2*pi*Rsa*t))   (sous-porteuse 1.023 MHz)
%   sce1b = sqrt(1/11) *sign(sin(2*pi*Rsb*t))   (sous-porteuse 6.138 MHz)
%   signal = (sce1a + sce1b) .* code
%
% Le code primaire E1B est un "memory code" (table), non genere par registre : se charge depuis
% GNSS-matlab (danipascual) : load codes_E1B.mat. Ici on prend un code aleatoire pour montrer
% la FORME du spectre BOC ; remplacer `code` par le vrai code E1B pour l'acquisition.
%
%   gen_e1_boc(fs)     % fs en Hz (defaut 24e6)

function gen_e1_boc(fs)
  if nargin < 1, fs = 24e6; end
  Rc  = 1.023e6;                      % debit chip E1
  Rsa = 1.023e6;                      % sous-porteuse BOC(1,1)
  Rsb = 6.138e6;                      % sous-porteuse BOC(6,1)
  dur = 4e-3;                         % 4 ms (code E1B dure 4 ms)
  N = round(fs*dur); t = (0:N-1).'/fs;

  % code primaire E1B : ICI aleatoire (remplacer par codes_E1B.mat pour le vrai signal)
  nchip = round(Rc*dur);
  chips = 2*(rand(nchip,1) > 0.5) - 1;
  idx = mod(floor(t*Rc), nchip) + 1;
  code = chips(idx);

  sce1a = sqrt(10/11) * (sign(sin(2*pi*Rsa*t)));
  sce1b = sqrt(1/11)  * (sign(sin(2*pi*Rsb*t)));
  sig_boc  = (sce1a - sce1b) .* code;          % E1 (CBOC approx : BOC(1,1) - BOC(6,1))
  sig_bpsk = code;                             % GPS L1 C/A : BPSK sans sous-porteuse

  % spectres compares
  Nf = 2^nextpow2(N); fr = (-Nf/2:Nf/2-1).'*fs/Nf/1e6;
  P1 = 20*log10(abs(fftshift(fft(sig_bpsk, Nf))) + 1);
  P2 = 20*log10(abs(fftshift(fft(sig_boc,  Nf))) + 1);

  figure('visible','off','position',[100 100 900 500]);
  plot(fr, P1 - max(P1), 'b', fr, P2 - max(P2), 'r'); grid on; xlim([-10 10]);
  xlabel('frequence relative (MHz)'); ylabel('spectre (dB, normalise)');
  legend('BPSK (GPS L1 C/A)', 'BOC (Galileo E1)', 'location', 'south');
  title('BPSK vs BOC : la sous-porteuse BOC scinde le spectre en deux lobes');
  printf('BOC E1 genere : la sous-porteuse %gkHz ecarte les lobes a +/-%gMHz de la porteuse.\n', ...
    Rsa/1e3, Rsa/1e6);
end
