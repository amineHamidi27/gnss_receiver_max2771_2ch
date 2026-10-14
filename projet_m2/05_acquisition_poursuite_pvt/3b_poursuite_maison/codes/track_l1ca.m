% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% TRACK_L1CA  Poursuite GPS L1 C/A "maison" (cours 5, etape 3), sur le modele de
% track_sig() de Pocket SDR (src/sdr_ch.c) : une iteration par periode de code (1 ms).
%
%   trk = track_l1ca(file, prn, dop0, cp0, opt)
%     file : capture pocket_dump (.bin + .tag), lue par blocs de 1 s (read_gnss, I - jQ)
%     prn  : satellite ; dop0 (Hz), cp0 (chips) : Doppler et phase de code de l'acquisition
%     opt  : .dur (s, def 30) .bpll (Hz, def 20) .bfll (Hz, def 10, pendant .tfll s, def 0.5)
%            .bdll (Hz, def 2) .sp (espacement E-L en chips, def 1 : E et L a +-0.5 chip, cours 5)
%   trk : struct de vecteurs (une valeur par ms) :
%         t (s), I, Q (prompt), E, L (|.|), dop (Hz), perr (cycles, discriminateur Costas),
%         derr (chips, discriminateur DLL), fine (chips, ajustement parabolique du pic),
%         cn0 (dB-Hz, toutes les 20 ms, sinon NaN), lock (indicateur de phase cos(2 phi)).
%
% Boucles (comme Pocket SDR) :
%   PLL de Costas 2e ordre : phi = atan(Q/I) (insensible aux bits de navigation), bande .bpll.
%     Notre TCXO bouge de ~15-20 Hz a L1 : 5 Hz decroche, 20 Hz tient (etape 3, cn0_selon_pll.png).
%   FLL (produit croise / scalaire entre deux prompts) pendant le demarrage, bande .bfll.
%   DLL avance-retard normalisee e = (|E|-|L|)/(|E|+|L|), aidee par la porteuse
%     (frequence de code = 1.023 MHz x (1 + Doppler/1575.42 MHz)).
%   Pic de correlation : parabole sur (E, P, L) -> position fine du maximum (fraction de chip).
%   C/N0 (toutes les 1 s) par les moments, PLL verrouillee : signal A = moyenne de |I| (insensible
%   aux bits), bruit sigma^2 = variance de Q ; C/N0 = A^2 / (2 sigma^2 T). (Le rapport bande large /
%   bande etroite sur 20 ms sous-estimait de ~13 dB : bits de navigation non synchronises.)

function trk = track_l1ca(file, prn, dop0, cp0, opt)
  if nargin < 5, opt = struct(); end
  d = struct('dur', 30, 'bpll', 20, 'bfll', 10, 'tfll', 0.5, 'bdll', 2, 'sp', 1);
  for f = fieldnames(d)', if ~isfield(opt, f{1}), opt.(f{1}) = d.(f{1}); end, end

  [~, fs] = read_gnss(file, 1e-3);                   % lit le .tag (fs)
  fL1 = 1575.42e6; Rc0 = 1.023e6; T = 1e-3;
  ca = gen_ca_code(prn);
  cae = [ca(end) ca ca(1)];                          % code etendu (indices 0..1024)

  % ---- etat initial : debut de code dans le flux (echantillons), Doppler fin ----
  % cp0 = phase de code du signal recu au debut du fichier (chips), convention acquire_l1ca :
  % le code commence (chip 0) a l'echantillon (1023 - cp0)/1023 ms.
  s0 = mod((1023 - cp0) / Rc0 * fs, T * fs);           % echantillon du 1er debut de code
  dop = fine_doppler(file, fs, cae, s0, dop0);
  phi = 0;                                           % phase porteuse (cycles)

  % coefficients des boucles (Kaplan, 2e ordre, zeta = 0.707)
  wnp = opt.bpll / 0.53;  wnd = opt.bdll / 0.53;
  pll_i = dop;  dll_i = 0;  pe_old = 0;  Pold = [];
  nms = floor(opt.dur / T) - 2;
  z = nan(nms, 1);
  trk = struct('t', z, 'I', z, 'Q', z, 'E', z, 'L', z, 'dop', z, 'perr', z, 'derr', z, ...
               'fine', z, 'cn0', z, 'lock', z, 'prn', prn, 'fs', fs);

  blk = []; blk0 = -inf; spos = s0;                  % spos : debut du code courant (echantillon, reel)
  nb = round(fs);                                    % bloc de lecture : 1 s
  cn0acc = [];
  for k = 1:nms
    codef = Rc0 * (1 + dop / fL1);                   % frequence de code aidee par la porteuse
    nsamp = 1023 / codef * fs;                       % echantillons dans cette periode de code
    i0 = floor(spos); frac = spos - i0;
    n = ceil(nsamp - frac) + 2;
    if i0 + n > blk0 + numel(blk)                    % recharger un bloc de 1 s
      blk0 = i0;
      blk = read_gnss(file, (nb + n) / fs, i0 / fs);
      if numel(blk) < n, trk = cut(trk, k - 1); return; end
    end
    x = blk(i0 - blk0 + (1:n)).';                    % ligne
    tt = ((0:n-1) - frac) / fs;                      % temps depuis le debut du code
    carr = exp(-2j * pi * (phi + dop * tt));
    xb = x .* carr;
    ch = tt * codef;                                 % position dans le code (chips)
    m = (ch >= 0) & (ch < 1023);
    idx = @(off) cae(floor(ch(m) + off) + 2);        % indices 1-based dans cae
    P = sum(xb(m) .* idx(0));
    E = sum(xb(m) .* idx(opt.sp/2));
    L = sum(xb(m) .* idx(-opt.sp/2));

    % ---- PLL (Costas) / FLL ----
    pe = atan(imag(P) / real(P)) / (2 * pi);         % cycles, insensible au signe des bits
    if k * T < opt.tfll && ~isempty(Pold)
      cr = real(Pold) * imag(P) - imag(Pold) * real(P);
      dt = real(Pold) * real(P) + imag(Pold) * imag(P);
      fe = atan(cr / dt) / (2 * pi * T);             % Hz (atan : insensible aux bits)
      pll_i = pll_i + 4 * opt.bfll * T * fe;
      dop = pll_i;
    else
      pll_i = pll_i + wnp^2 * pe * T;
      dop = pll_i + 2 * 0.707 * wnp * pe;
    end
    pe_old = pe; Pold = P;
    phi = phi + dop * nsamp / fs;                    % phase porteuse au debut du code suivant
    phi = phi - floor(phi);

    % ---- DLL (avance-retard normalisee) ----
    aE = abs(E); aL = abs(L); aP = abs(P);
    de = (aE - aL) / (aE + aL) * (1 - opt.sp/2);     % chips
    dll_i = dll_i + wnd^2 * de * T;
    corr = dll_i + 2 * 0.707 * wnd * de;             % chips/s
    spos = spos + nsamp - corr / codef * fs * T;     % debut du code suivant

    % ---- pic par parabole (E = -sp/2, P = 0, L = +sp/2) ----
    den = aE - 2 * aP + aL;
    fine = 0; if den < 0, fine = (aE - aL) / (2 * den) * (opt.sp / 2); end

    % ---- C/N0 (moments, 1 s) ----
    cn0acc(end+1) = P;
    if numel(cn0acc) == 1000
      A = mean(abs(real(cn0acc))); s2 = var(imag(cn0acc));
      trk.cn0(k) = 10 * log10(A^2 / (2 * s2 * T));
      cn0acc = [];
    end
    trk.t(k) = spos / fs; trk.I(k) = real(P); trk.Q(k) = imag(P);
    trk.E(k) = aE; trk.L(k) = aL; trk.dop(k) = dop; trk.perr(k) = pe;
    trk.derr(k) = de; trk.fine(k) = fine;
    trk.lock(k) = (real(P)^2 - imag(P)^2) / (abs(P)^2 + eps);
  end
end

% Recherche fine du Doppler autour de l'acquisition (cours : ecart de frequence << 1/duree
% integree) : correlation COHERENTE sur 10 ms (resolution ~100 Hz, pic a ~10 Hz pres), pas de
% 5 Hz sur +-300 Hz, sur deux fenetres successives de 10 ms ; on garde la meilleure, car un
% changement de bit de navigation (toutes les 20 ms au plus) n'en touche qu'une.
function dop = fine_doppler(file, fs, cae, s0, dop0)
  ncode = round(fs * 1e-3);
  x = read_gnss(file, 22e-3, floor(s0) / fs).';
  tt = (0:numel(x)-1) / fs;
  c = cae(floor(mod(tt * 1.023e6, 1023)) + 2);
  w1 = 1:10*ncode; w2 = 10*ncode + (1:10*ncode);
  y0 = x(1:20*ncode) .* c(1:20*ncode);
  best = -1; dop = dop0;
  for df = -300:5:300
    y = y0 .* exp(-2j * pi * (dop0 + df) * tt(1:20*ncode));
    v = max(abs(sum(y(w1)))^2, abs(sum(y(w2)))^2);
    if v > best, best = v; dop = dop0 + df; end
  end
end

function trk = cut(trk, n)
  for f = {'t','I','Q','E','L','dop','perr','derr','fine','cn0','lock'}
    trk.(f{1}) = trk.(f{1})(1:n);
  end
end
