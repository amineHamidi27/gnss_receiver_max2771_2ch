% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% PLOT_SPECTRUM  Densite spectrale (Welch) et spectrogramme d'un signal I/Q.
%   plot_spectrum(x, fs, fo, pngfile)
%     x  : echantillons complexes, fs : Hz, fo : LO (Hz, pour l'axe absolu)
%     pngfile : si fourni, enregistre la figure (mode sans ecran)

function plot_spectrum(x, fs, fo, pngfile)
  if nargin < 3, fo = 0; end
  N = 4096;
  x = x(:);
  M = floor(numel(x)/N);
  if M < 1, error('Signal trop court pour la FFT'); end

  % Welch : moyenne des |FFT|^2 sur M segments fenetres (Hann)
  w = 0.5 - 0.5*cos(2*pi*(0:N-1)'/(N-1));   % fenetre de Hann (sans toolbox)
  P = zeros(N,1);
  for m = 0:M-1
    seg = x(m*N + (1:N)) .* w;
    P = P + abs(fftshift(fft(seg))).^2;
  end
  P = P / (M * sum(w.^2) * fs);
  Pdb = 10*log10(P + 1e-12);
  f = (-N/2:N/2-1).' * fs/N + fo;           % axe absolu si fo fourni

  fig = figure('visible', iif(nargin<4,'on','off'), 'position',[100 100 1000 700]);
  subplot(2,1,1);
  plot(f/1e6, Pdb, 'linewidth', 0.8); grid on;
  xlabel('Frequence (MHz)'); ylabel('DSP (dB/Hz)');
  title(sprintf('Spectre  (fs = %.3f MHz, LO = %.3f MHz)', fs/1e6, fo/1e6));
  xlim([f(1) f(end)]/1e6);

  subplot(2,1,2);
  nrow = min(M, 300); step = max(1, floor(M/nrow));
  S = zeros(nrow, N);
  for r = 1:nrow
    seg = x((r-1)*step*N + (1:N)) .* w;
    S(r,:) = 10*log10(abs(fftshift(fft(seg))).^2 + 1e-12);
  end
  imagesc((f-fo)/1e6, (0:nrow-1)*step*N/fs*1e3, S); axis xy;
  xlabel('Frequence relative au LO (MHz)'); ylabel('Temps (ms)');
  title('Spectrogramme'); colorbar; colormap(jet);

  if nargin >= 4 && ~isempty(pngfile)
    print(fig, pngfile, '-dpng', '-r110'); close(fig);
    printf('Spectre -> %s\n', pngfile);
  end
end

function r = iif(c, a, b)
  if c, r = a; else, r = b; end
end
