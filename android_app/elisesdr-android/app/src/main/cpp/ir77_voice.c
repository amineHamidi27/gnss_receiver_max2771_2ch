// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Iridium AMBE vocoder entry point for already channel-decoded frames.
// The channel decoding (deinterleave, Golay/Hamming, scrambler, priority order) is done in
// Kotlin (IridiumVoiceChannel.kt); this file only runs the osmo-ir77 parameter decoding and
// synthesis on the resulting 103-bit frames.
//
// ir77_voice_decode_frame() is ir77_ambe_decode_speech() + the type switch of
// ir77_ambe_decode_superframe() from third_party/osmo-ir77/codec/ambe.c (osmo-ir77 commit
// 6ac44638983f), copied here because ir77_ambe_decode_speech() is static there.

#include <stdint.h>
#include <string.h>

#include "private.h"
#include "ambe.h"
#include "ir77_voice.h"

/* osmo-ir77 ambe.c ir77_ambe_decode_speech(): 103 de-prioritized bits -> 360 samples. */
static void
decode_speech(struct ir77_ambe_decoder *dec, int16_t *audio, const ubit_t *frame_lin)
{
	struct ir77_ambe_raw_params rp;
	struct ir77_ambe_subframe sf[2];

	/* Deviation from upstream: zero sf[]. synth.c ir77_ambe_synth_audio() counts unvoiced bands
	 * with sf->Vl[l] for l < max(L_prev, L) (lines 209-210) without the l >= sf->L guard used on
	 * line 224, so upstream reads uninitialized stack when L < L_prev and its output is not
	 * deterministic. Zero = unvoiced beyond L, which is what line 224 assumes. */
	memset(sf, 0, sizeof(sf));

	ir77_ambe_frame_unpack_raw(&rp, frame_lin);
	ir77_ambe_frame_decode_params(sf, &dec->sf_prev, &rp);

	ir77_ambe_subframe_expand(&sf[0]);
	ir77_ambe_subframe_expand(&sf[1]);

	ir77_ambe_synth_enhance(&dec->synth, &sf[0]);
	ir77_ambe_synth_enhance(&dec->synth, &sf[1]);

	ir77_ambe_synth_audio(&dec->synth, audio      , &sf[0], &dec->sf_prev);
	ir77_ambe_synth_audio(&dec->synth, audio + 180, &sf[1], &sf[0]);

	memcpy(&dec->sf_prev, &sf[1], sizeof(struct ir77_ambe_subframe));
}

int
ir77_voice_decode_frame(struct ir77_ambe_decoder *dec, int16_t *audio, const uint64_t *w)
{
	ubit_t frame_lin[IR77_VOICE_INFO_BITS];
	int k, type;

	/* Same packing as IridiumVoiceChannel.packBits(): bit k -> word k/64, bit 63 - k%64 */
	for (k = 0; k < IR77_VOICE_INFO_BITS; k++)
		frame_lin[k] = (w[k / 64] >> (63 - k % 64)) & 1;

	type = ir77_ambe_frame_classify(frame_lin);
	switch (type) {
	case AMBE_SPEECH:
		decode_speech(dec, audio, frame_lin);
		break;
	case AMBE_TONE:
		ir77_ambe_decode_tone(dec, audio, IR77_VOICE_SAMPLES, frame_lin);
		break;
	default:	/* AMBE_SILENCE, AMBE_INVALID (and bad frames, replaced by silence in Kotlin) */
		memset(audio, 0, sizeof(int16_t) * IR77_VOICE_SAMPLES);
		break;
	}
	return type;
}

int
ir77_voice_decode_all(const uint64_t *words, int nframes, int16_t *audio)
{
	struct ir77_ambe_decoder *dec = ir77_ambe_decode_alloc();
	int i;

	if (!dec)
		return -1;
	for (i = 0; i < nframes; i++)
		ir77_voice_decode_frame(dec, audio + i * IR77_VOICE_SAMPLES,
		                        words + i * IR77_VOICE_WORDS);
	ir77_ambe_decode_release(dec);
	return nframes * IR77_VOICE_SAMPLES;
}
