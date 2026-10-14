// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// JNI for AmbeDecoder.kt (libir77voice.so). Iridium AMBE vocoder: osmo-ir77 (AGPL-3.0+).
// Patent caveat: AMBE is a DVSI codec; see README_voice.md before distributing a build with it.

#include <jni.h>
#include <stdint.h>
#include <mutex>
#include <vector>

extern "C" {
#include "ambe.h"
}
#include "ir77_voice.h"

namespace {
std::mutex stream_mutex;
ir77_ambe_decoder *stream_decoder = nullptr;
}

// AmbeDecoder.decodeAll(frames: LongArray): ShortArray
//   frames: IR77_VOICE_WORDS Longs per frame, 103 bits MSB-first (IridiumVoiceChannel.packBits)
//   returns IR77_VOICE_SAMPLES samples per frame, 8 kHz mono; empty on bad input
extern "C" JNIEXPORT jshortArray JNICALL
Java_com_hamidi_pocketsdr_core_AmbeDecoder_decodeAll(JNIEnv *env, jobject /* this */, jlongArray frames)
{
    if (frames == nullptr) return env->NewShortArray(0);
    jsize nw = env->GetArrayLength(frames);
    int nframes = nw / IR77_VOICE_WORDS;
    if (nframes <= 0 || nw % IR77_VOICE_WORDS != 0) return env->NewShortArray(0);

    std::vector<uint64_t> w(nw);
    env->GetLongArrayRegion(frames, 0, nw, reinterpret_cast<jlong *>(w.data()));
    std::vector<int16_t> pcm(static_cast<size_t>(nframes) * IR77_VOICE_SAMPLES);
    int ns = ir77_voice_decode_all(w.data(), nframes, pcm.data());
    if (ns < 0) return env->NewShortArray(0);

    jshortArray out = env->NewShortArray(ns);
    if (out != nullptr) env->SetShortArrayRegion(out, 0, ns, reinterpret_cast<const jshort *>(pcm.data()));
    return out;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_hamidi_pocketsdr_core_AmbeDecoder_nativeStartStream(JNIEnv *, jobject)
{
    std::lock_guard<std::mutex> lock(stream_mutex);
    if (stream_decoder) ir77_ambe_decode_release(stream_decoder);
    stream_decoder = ir77_ambe_decode_alloc();
    return stream_decoder ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jshortArray JNICALL
Java_com_hamidi_pocketsdr_core_AmbeDecoder_nativeDecodeStream(JNIEnv *env, jobject, jlongArray frames)
{
    std::lock_guard<std::mutex> lock(stream_mutex);
    if (!stream_decoder || frames == nullptr) return env->NewShortArray(0);
    const jsize nw = env->GetArrayLength(frames);
    if (nw <= 0 || nw % IR77_VOICE_WORDS != 0) return env->NewShortArray(0);

    const int nframes = nw / IR77_VOICE_WORDS;
    std::vector<uint64_t> words(static_cast<size_t>(nw));
    env->GetLongArrayRegion(frames, 0, nw, reinterpret_cast<jlong *>(words.data()));
    std::vector<int16_t> pcm(static_cast<size_t>(nframes) * IR77_VOICE_SAMPLES);
    for (int i = 0; i < nframes; ++i)
        ir77_voice_decode_frame(stream_decoder, pcm.data() + i * IR77_VOICE_SAMPLES,
                                words.data() + i * IR77_VOICE_WORDS);

    jshortArray out = env->NewShortArray(static_cast<jsize>(pcm.size()));
    if (out) env->SetShortArrayRegion(out, 0, static_cast<jsize>(pcm.size()),
                                      reinterpret_cast<const jshort *>(pcm.data()));
    return out;
}

extern "C" JNIEXPORT void JNICALL
Java_com_hamidi_pocketsdr_core_AmbeDecoder_nativeStopStream(JNIEnv *, jobject)
{
    std::lock_guard<std::mutex> lock(stream_mutex);
    if (stream_decoder) {
        ir77_ambe_decode_release(stream_decoder);
        stream_decoder = nullptr;
    }
}
