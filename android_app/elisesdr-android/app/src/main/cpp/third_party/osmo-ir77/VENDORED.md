# osmo-ir77 codec (vendored)

- Upstream: https://github.com/osmocom/osmo-ir77 (mirror of https://gitea.osmocom.org/sdr/osmo-ir77)
- Commit: `6ac44638983f26e5adbb996c7dede554a4b5caba` (2023-08-29)
- Author: Sylvain Munaut <tnt@246tNt.com>
- License: **GNU AGPL-3.0-or-later** (the license notice is in each source file header; upstream ships no separate LICENSE file)
- Files: `codec/` without `ir77_ambe_decode.c` (CLI) and `Makefile`; `README`. Unmodified.

Only built when the CMake option `IRIDIUM_VOICE` is ON (see `README_voice.md`).
Linked into its own library, `libir77voice.so`, together with `../../ir77_voice.c` and `../../native-lib.cpp`.
