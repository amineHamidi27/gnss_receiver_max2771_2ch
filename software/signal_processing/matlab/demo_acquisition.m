% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% DEMO_ACQUISITION  Chaine complete d'acquisition GPS L1 C/A avec nos propres codes,
% sans Pocket SDR : lecture (ou signal synthetique) -> spectre -> acquisition -> figures.
%
% Usage :
%   demo_acquisition                       % signal synthetique (sans materiel)
%   demo_acquisition('capture.bin')        % capture pocket_dump reelle
%   demo_acquisition('capture.bin', 1:32)  % PRN a chercher

function demo_acquisition(file, prns, outdir)
  if nargin < 2 || isempty(prns), prns = 1:32; end
  if nargin < 3 || isempty(outdir), outdir = pwd; end
  here = fileparts(mfilename('fullpath')); addpath(here);

  if nargin < 1 || isempty(file)
    printf('== Signal synthetique (PRN 5, 12, 20) ==\n');
    [x, fs, truth] = gen_signal_demo(4.092e6, 0.02, [], 45);
    fo = 1575.42e6;
    printf('Verite terrain :\n'); disp(truth);
  else
    printf('== Capture %s ==\n', file);
    [x, fs, fo, isIQ] = read_gnss(file, 0.02, 1.0);
    printf('fs = %.3f MHz, LO = %.3f MHz, %s\n', fs/1e6, fo/1e6, iif(isIQ==2,'I/Q','I seul'));
  end

  % 1) spectre
  plot_spectrum(x, fs, fo, fullfile(outdir, 'demo_spectre.png'));

  % 2) acquisition
  printf('\nAcquisition (%d ms coherent x non-coherent)...\n', 1);
  res = acquire_l1ca(x, fs, prns, struct('dopMax',6000,'dopStep',250,'nnc',10,'thr',3.0));
  printf('\n%d satellite(s) detecte(s) :\n', numel(res));
  printf('  PRN   Doppler(Hz)   code(chip)   metrique   C/N0(dB-Hz)\n');
  for k = 1:numel(res)
    printf('  %3d    %+6d        %6.1f        %5.1f       %5.1f\n', ...
      res(k).prn, res(k).doppler, res(k).codephase, res(k).metric, res(k).cn0);
  end

  % 3) figures : barres C/N0 + carte d'ambiguite du plus fort
  if ~isempty(res)
    fig = figure('visible','off','position',[100 100 1000 420]);
    bar([res.prn], [res.metric]); grid on;
    xlabel('PRN'); ylabel('metrique pic/plancher'); title('Satellites detectes');
    print(fig, fullfile(outdir,'demo_acq_bars.png'), '-dpng','-r110'); close(fig);

    r = res(1);
    [nd, ns] = size(r.caf);
    dopp = linspace(-6000, 6000, nd);
    cp = (0:ns-1) * 1.023e6 / fs;
    fig = figure('visible','off','position',[100 100 900 600]);
    mesh(cp, dopp, r.caf); xlabel('phase de code (chip)'); ylabel('Doppler (Hz)');
    zlabel('|correlation|^2'); title(sprintf('Carte d''acquisition PRN %d', r.prn));
    view(45,45);
    print(fig, fullfile(outdir,'demo_acq_caf.png'), '-dpng','-r110'); close(fig);
    printf('\nFigures : demo_spectre.png, demo_acq_bars.png, demo_acq_caf.png\n');
  end
end

function r = iif(c, a, b)
  if c, r = a; else, r = b; end
end
