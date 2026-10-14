% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% Cours 4c : gain de compression d'impulsion. On cache un motif connu p (de N chips +/-1)
% sous du bruit (SNR < 0 dB), puis on cross-correle avec p : le gain de SNR est 10*log10(N).
% C'est le principe de l'acquisition GNSS (code connu) et du RADAR a bruit.
%
%   pulse_compression_snr(N, snr_in_dB)

function pulse_compression_snr(N, snr_in_dB)
  if nargin < 1, N = 1023; end
  if nargin < 2, snr_in_dB = -15; end

  p = 2*(rand(N,1) > 0.5) - 1;                 % motif connu +/-1 (ex: code C/A)
  A = sqrt(10^(snr_in_dB/10));                 % amplitude signal pour le SNR voulu (bruit = 1)
  pos = round(N/3);                            % retard du motif dans le signal recu
  s = randn(3*N, 1);                           % bruit
  s(pos + (1:N)) = s(pos + (1:N)) + A * p;     % motif noye dans le bruit

  % cross-correlation glissante avec le motif connu
  c = zeros(2*N, 1);
  for n = 1:2*N
    c(n) = sum(p .* s(n + (0:N-1)));
  end

  [pk, k] = max(abs(c));
  plancher = std(c([1:k-20, k+20:end]));
  snr_out = 20*log10(pk / plancher);
  printf('N = %d, SNR entree = %d dB, retard vrai = %d, detecte = %d\n', N, snr_in_dB, pos, k-1);
  printf('SNR sortie = %.1f dB, gain mesure = %.1f dB (theorie 10*log10(N) = %.1f dB)\n', ...
    snr_out, snr_out - snr_in_dB, 10*log10(N));

  figure('visible','off');
  subplot(2,1,1); plot(s); title('signal recu (motif noye dans le bruit)'); xlabel('echantillon');
  subplot(2,1,2); plot(abs(c)); hold on; plot(k, pk, 'ro'); grid on;
  title(sprintf('cross-correlation : pic au retard %d (gain %.0f dB)', k-1, 10*log10(N)));
  xlabel('retard (echantillon)');
end
