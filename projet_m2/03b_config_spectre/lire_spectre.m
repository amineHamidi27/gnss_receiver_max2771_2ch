% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% Cours 3b : lire la sortie de pocket_dump et afficher le spectre (GNU Octave).
% Reproduit l'exemple du PDF, en lisant le format I/Q 8 bits entrelace.
%
%   lire_spectre('/tmp/1.bin', 4)    % fichier, fs en MHz

function lire_spectre(fichier, fs_MHz)
  if nargin < 1, fichier = '/tmp/1.bin'; end
  if nargin < 2, fs_MHz = 4; end
  fs = fs_MHz;                              % MHz
  N  = 1e5;                                 % nombre d'echantillons
  fr = linspace(-fs/2, fs/2 - fs/N, N);

  f = fopen(fichier, 'r');
  if f < 0, error('fichier introuvable : %s', fichier); end
  d = fread(f, 2*N, 'int8');                % 2N octets (I,Q entrelaces)
  fclose(f);
  d = d(1:2:end) - 1j*d(2:2:end);           % I/Q -> complexe, I - jQ (spectre du MAX2771 inverse, comme Pocket SDR)

  plot(fr, abs(fftshift(fft(d))));
  xlabel('frequence (MHz)'); ylabel('|FFT|'); grid on;
  title(sprintf('Spectre %s (fs = %g MHz)', fichier, fs_MHz));
end
