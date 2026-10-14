% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% ACQUIRE_L1CA  Acquisition GPS L1 C/A par recherche parallele en phase de code
% (correlation circulaire par FFT), balayage Doppler, sommation non coherente.
%
%   res = acquire_l1ca(x, fs, prns, opt)
%     x    : echantillons complexes (bande de base, zero-IF)
%     fs   : freq d'echantillonnage (Hz)
%     prns : liste de PRN a chercher (defaut 1:32)
%     opt  : struct optionnel .dopMax (Hz, def 6000) .dopStep (Hz, def 250)
%            .nnc (blocs 1 ms sommes, def 4) .thr (seuil pic/plancher minimal, def 2.5)
%            .thrRel (def 1.5) : avec >= 8 PRN cherches, seuil = max(thr, thrRel x mediane des
%            metriques). La plupart des PRN sont absents, la mediane mesure donc le niveau atteint
%            par le bruit seul, qui depend de fs (~3.3 a 4 MHz, ~5.6 a 24 MHz) : un seuil fixe
%            laissait passer le bruit (21 a 27 "satellites" sur des captures reelles).
%   res : struct array (un par PRN detecte) avec champs
%         prn, doppler, codephase (chips), metric (pic/plancher), cn0 (dB-Hz), caf (carte).

function res = acquire_l1ca(x, fs, prns, opt)
  if nargin < 3 || isempty(prns), prns = 1:32; end
  if nargin < 4, opt = struct(); end
  if ~isfield(opt,'dopMax'),  opt.dopMax  = 6000; end
  if ~isfield(opt,'dopStep'), opt.dopStep = 250;  end
  if ~isfield(opt,'nnc'),     opt.nnc     = 4;    end
  if ~isfield(opt,'thr'),     opt.thr     = 2.5;  end
  if ~isfield(opt,'thrRel'),  opt.thrRel  = 1.5;  end

  Rc = 1.023e6; Tc = 1e-3;
  Ns = round(fs * Tc);                 % echantillons par ms (1 periode de code)
  need = Ns * (opt.nnc + 1);
  if numel(x) < need, error('Signal trop court : %d ms requis', opt.nnc+1); end

  dopp = -opt.dopMax:opt.dopStep:opt.dopMax;
  prns = prns(:).';

  % 1) metrique de chaque PRN (sans garder les cartes : 32 cartes = ~300 Mo a 24 MHz)
  m = zeros(size(prns)); dm = m; cm = m;
  for i = 1:numel(prns)
    caf = search_prn(x, fs, prns(i), dopp, opt.nnc, Ns, Rc);
    [pk, lin] = max(caf(:));
    [dm(i), cm(i)] = ind2sub(size(caf), lin);
    m(i) = pk / mean(caf(:));
  end

  % 2) seuil adaptatif (niveau du bruit = mediane des metriques)
  thr = opt.thr;
  if numel(prns) >= 8, thr = max(thr, opt.thrRel * median(m)); end

  % 3) satellites detectes, avec leur carte Doppler x code (recalculee)
  res = struct('prn',{},'doppler',{},'codephase',{},'metric',{},'cn0',{},'caf',{});
  for i = find(m >= thr)
    r.prn = prns(i);
    r.doppler = dopp(dm(i));
    r.codephase = mod(-(cm(i)-1) * Rc / fs, 1023);          % en chips (convention IS-GPS)
    r.metric = m(i);
    r.cn0 = 10*log10(max(m(i)-1,1e-3) / (opt.nnc*Tc));     % estimation grossiere
    r.caf = search_prn(x, fs, prns(i), dopp, opt.nnc, Ns, Rc);
    res(end+1) = r; %#ok<AGROW>
  end

  if ~isempty(res)
    [~, o] = sort([res.metric], 'descend'); res = res(o);
  end
end

% carte Doppler x phase de code d'un PRN : correlation circulaire par FFT, nnc blocs de 1 ms
function caf = search_prn(x, fs, prn, dopp, nnc, Ns, Rc)
  t = (0:Ns-1).' / fs;
  code = gen_ca_code(prn);
  idx = mod(floor((0:Ns-1) * Rc / fs), 1023) + 1;      % code reechantillonne a fs (1 ms)
  CF = conj(fft(code(idx).'));
  caf = zeros(numel(dopp), Ns);
  for di = 1:numel(dopp)
    acc = zeros(Ns, 1);
    for b = 0:nnc-1
      seg = x(b*Ns + (1:Ns)) .* exp(-1i*2*pi*dopp(di).*t);
      acc = acc + abs(ifft(fft(seg) .* CF)).^2;
    end
    caf(di,:) = acc.';
  end
end
