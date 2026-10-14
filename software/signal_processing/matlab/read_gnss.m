% SPDX-License-Identifier: BSD-2-Clause
% Copyright (c) 2026 Mohamed Amine Hamidi Touati
% Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
%
% READ_GNSS  Lecture d'une capture pocket_dump (format .bin + .tag).
%   [x, fs, fo, isIQ] = read_gnss(file, tsec, toff)
%     file : chemin du .bin ; le .tag associe (file + ".tag") donne F_S, F_LO, IQ, FMT
%     tsec : duree a lire (s), defaut toute la capture
%     toff : decalage de depart (s), defaut 0
%   Sorties :
%     x    : echantillons complexes (colonne). I seul -> partie imaginaire nulle.
%     fs   : frequence d'echantillonnage (Hz)
%     fo   : frequence du LO (Hz)
%     isIQ : 2 si I/Q complexe (INT8X2), 1 si I seul (INT8)

function [x, fs, fo, isIQ] = read_gnss(file, tsec, toff)
  if nargin < 2, tsec = inf; end
  if nargin < 3, toff = 0; end

  fs = 24e6; fo = 1575.42e6; isIQ = 2; fmt = 'INT8X2';
  tag = [file '.tag'];
  if exist(tag, 'file')
    fid = fopen(tag, 'r');
    while ~feof(fid)
      l = fgetl(fid);
      kv = regexp(l, '^\s*(\w+)\s*=\s*(\S+)', 'tokens', 'once');
      if isempty(kv), continue; end
      switch kv{1}
        case 'F_S',  fs = str2double(kv{2}) * 1e6;
        case 'F_LO', fo = str2double(kv{2}) * 1e6;
        case 'IQ',   isIQ = str2double(kv{2});
        case 'FMT',  fmt = kv{2};
      end
    end
    fclose(fid);
  else
    warning('read_gnss:notag', 'Pas de .tag : fs=24 MHz, LO=1575.42 MHz, I/Q supposes.');
  end

  perSamp = isIQ;                         % octets par echantillon (I/Q = 2, I = 1)
  fid = fopen(file, 'rb');
  if fid < 0, error('Fichier introuvable : %s', file); end
  fseek(fid, round(toff * fs) * perSamp, 'bof');
  n = inf; if isfinite(tsec), n = round(tsec * fs) * perSamp; end
  raw = fread(fid, n, 'int8=>double');
  fclose(fid);

  if isIQ == 2
    x = raw(1:2:end) - 1i * raw(2:2:end);   % I - jQ : the MAX2771 spectrum is mirrored: Pocket SDR reads INT8X2 files as I - jQ (sdr_rcv.c, "Q-inverted")
  else
    x = raw;                              % I seul (reel)
  end
  x = x(:);
end
