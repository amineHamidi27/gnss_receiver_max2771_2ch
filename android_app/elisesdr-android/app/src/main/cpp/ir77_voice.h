// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
#ifndef IR77_VOICE_H
#define IR77_VOICE_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define IR77_VOICE_INFO_BITS 103    /* info bits per AMBE frame */
#define IR77_VOICE_WORDS     2      /* uint64 words per frame (IridiumVoiceChannel.packBits) */
#define IR77_VOICE_SAMPLES   360    /* 45 ms @ 8 kHz per frame */

struct ir77_ambe_decoder;

/* Decodes one packed frame with an existing decoder (state carried across frames).
 * Returns the osmo-ir77 frame type (0 invalid, 1 speech, 2 silence, 3 tone). */
int ir77_voice_decode_frame(struct ir77_ambe_decoder *dec, int16_t *audio, const uint64_t *w);

/* Decodes nframes packed frames (IR77_VOICE_WORDS words each) with a fresh decoder.
 * audio must hold nframes * IR77_VOICE_SAMPLES samples. Returns the sample count, -1 on error. */
int ir77_voice_decode_all(const uint64_t *words, int nframes, int16_t *audio);

#ifdef __cplusplus
}
#endif

#endif
