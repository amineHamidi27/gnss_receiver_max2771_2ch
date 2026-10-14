% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% NAV_L1CA  Message de navigation GPS L1 C/A (cours 5, etape 4) a partir de la poursuite.
%
%   nav = nav_l1ca(trk)
%     trk : sortie de track_l1ca (prompt I toutes les 1 ms)
%   nav : struct
%     .bitoff  : ms (0..19) ou commencent les bits (synchro bit)
%     .bits    : bits (+1/-1) a 50 bit/s, decides par le signe de la somme sur 20 ms
%     .sf      : sous-trames trouvees : debut (indice de bit), id (1..5), tow (s, heure de la
%                sous-trame suivante), parity (nombre de mots sur 10 a parite juste), inv (polarite)
%
% Synchro bit : la PLL de Costas laisse un signe arbitraire, mais les changements de signe de I
%   n'arrivent qu'aux frontieres de bit (toutes les 20 ms) : histogramme des positions modulo 20.
% Synchro trame : preambule 10001011 en tete de chaque sous-trame (300 bits = 6 s), sous les
%   deux polarites ; on garde un preambule si le mot TLM a une parite juste et si un autre
%   preambule de meme polarite se trouve 300 bits avant ou apres.
% Parite (IS-GPS-200, 20.3.5) : 6 bits de parite par mot de 30 bits, avec D29*, D30* du mot
%   precedent ; si D30* = 1, les 24 bits de donnees sont inverses.

function nav = nav_l1ca(trk)
  I = trk.I(:)';
  I = I(~isnan(I));
  I = I(1001:end);                                % sans la 1re seconde (accrochage)
  t0 = 1000;                                      % ms ecartees
  s = sign(I); s(s == 0) = 1;
  tr = find(diff(s) ~= 0);                        % changements de signe
  h = accumarray(mod(tr(:), 20) + 1, 1, [20 1]);
  [~, b] = max(h); nav.bitoff = mod(b - 1 + t0, 20);  % position du changement (ms, mod 20)
  nav.hist = h';
  k0 = b;                                         % changement apres l'echantillon tr = b-1 (mod 20) -> bit en b
  nb = floor((numel(I) - k0 + 1) / 20);
  bits = sign(sum(reshape(I(k0:k0 + 20*nb - 1), 20, nb), 1));
  bits(bits == 0) = 1;
  nav.bits = bits;
  nav.bitms = t0 + k0 - 1 + 20 * (0:nb-1);        % ms (depuis le debut de la poursuite) de chaque bit

  pre = [1 -1 -1 -1 1 -1 1 1];                    % 10001011 en +1/-1 (1 -> +1)
  nav.sf = struct('start', {}, 'id', {}, 'tow', {}, 'parity', {}, 'inv', {});
  for i = 2:numel(bits) - 300 + 1                 % i-1 : D30 du mot precedent
    for inv = [1 -1]
      if ~isequal(inv * bits(i:i+7), pre), continue; end
      d = (inv * bits(i-1:i+299) > 0) * 1;        % 0/1 (+1 -> 1) ; d(1) = D30* du mot precedent
      np = 0; D29 = 0; D30 = d(1); w = {};
      words = zeros(10, 24);
      for wi = 1:10
        wd = d(1 + (wi-1)*30 + (1:30));
        [ok, data] = parity(wd, D29, D30);
        np = np + ok; words(wi, :) = data;
        D29 = wd(29); D30 = wd(30);
      end
      if np < 2, continue; end
      if ~parity(d(2:31), 0, d(1)), continue; end % TLM
      how = words(2, :);
      tow = sum(how(1:17) .* 2.^(16:-1:0)) * 6;    % TOW de la sous-trame suivante (s)
      id = sum(how(20:22) .* [4 2 1]);
      nav.sf(end+1) = struct('start', i, 'id', id, 'tow', tow, 'parity', np, 'inv', inv);
    end
  end
  % un vrai debut de sous-trame se repete 300 bits plus loin (ou plus tot) avec la meme polarite :
  % un mot de donnees qui commence par 10001011 sur une frontiere de mot passe aussi la parite
  if numel(nav.sf) > 1
    st = [nav.sf.start]; iv = [nav.sf.inv];
    keep = arrayfun(@(j) any(abs(st - st(j)) == 300 & iv == iv(j)), 1:numel(st));
    nav.sf = nav.sf(keep);
  end
end

% Parite d'un mot (30 bits 0/1, D1..D30) avec D29*, D30* du mot precedent.
% Renvoie ok (parite juste) et les 24 bits de donnees corriges de la polarite.
function [ok, d] = parity(w, D29s, D30s)
  d = w(1:24);
  if D30s, d = 1 - d; end
  idx = { [1 2 3 5 6 10 11 12 13 14 17 18 20 23], ...
          [2 3 4 6 7 11 12 13 14 15 18 19 21 24], ...
          [1 3 4 5 7 8 12 13 14 15 16 19 20 22], ...
          [2 4 5 6 8 9 13 14 15 16 17 20 21 23], ...
          [1 3 5 6 7 9 10 14 15 16 17 18 21 22 24], ...
          [3 5 6 8 9 10 11 13 15 19 22 23 24] };
  st = [D29s D30s D29s D30s D30s D29s];
  p = zeros(1, 6);
  for j = 1:6, p(j) = mod(st(j) + sum(d(idx{j})), 2); end
  ok = isequal(p, w(25:30));
end
