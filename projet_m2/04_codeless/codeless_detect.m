% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% Cours 4 : detection SANS code (codeless). Le signal GNSS est ~10 dB sous le bruit.
% On eleve le signal au CARRE : la modulation BPSK (phase 0/pi) disparait (exp(j*0 ou j*pi)^2
% = exp(j*0 ou j*2pi) = 1), et toute l'energie s'accumule en une porteuse propre a 2*df.
% La FFT du signal au carre montre alors un pic a 2*df (df = Doppler + offset du LO).
% Immunite au Doppler : xcorr(s,s) = |xcorr(p,p)| (voir PDF).
%
%   [df, snr] = codeless_detect(x, fs)      % x complexe, fs en Hz
%   [df, snr] = codeless_detect(x, fs, dcHz, maxHz)
%       dcHz  : zone exclue autour de 0 Hz (defaut 300 Hz)
%       maxHz : |df| maximal cherche (defaut 10 kHz = Doppler +/-5 kHz + decalage du LO) ; au-dela
%               ce sont des raies parasites de la carte (ex. +672 kHz sur la capture a 4 MHz)

function [df, snr] = codeless_detect(x, fs, dcHz, maxHz)
  if nargin < 3, dcHz = 300; end
  if nargin < 4, maxHz = 10e3; end
  x = x(:) - mean(x);                     % retirer la composante continue (fuite LO)
  N = 2^nextpow2(numel(x));
  X = abs(fftshift(fft(x.^2, N))).^2;     % spectre du signal au carre
  fr = (-N/2:N/2-1).' * fs / N;

  % ignorer la zone DC (residu) pour chercher le pic
  % la fuite du LO et la derive lente du continu restent quelques Hz a centaines de Hz autour de 0 :
  % avec 4 cases seulement (~8 Hz sur 0,5 s) le maximum tombait sur ce residu (df = -4 / -25 Hz)
  dc = abs(fr) < max(4*fs/N, dcHz) | abs(fr) > 2*maxHz;   % le pic est a 2*df
  Xs = X; Xs(dc) = 0;
  [pk, k] = max(Xs);
  plancher = median(X(~dc));
  snr = 10*log10(pk / plancher);
  df = fr(k) / 2;                         % le pic est a 2*df

  % affichage
  plot(fr/1e3, 10*log10(X + 1e-9)); grid on; hold on;
  plot(2*df/1e3, 10*log10(pk), 'ro', 'markersize', 8);
  xlabel('frequence (kHz)'); ylabel('|FFT(x^2)|^2 (dB)');
  title(sprintf('Detection codeless : pic a 2*df = %.0f Hz -> df = %.0f Hz (SNR %.1f dB)', ...
    2*df, df, snr)); hold off;
end
