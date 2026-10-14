// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package android.util

/** Linux desktop stand-in for android.util.Base64 (encoding only, used by the NTRIP client). */
object Base64 {
    const val DEFAULT = 0
    const val NO_PADDING = 1
    const val NO_WRAP = 2

    @JvmStatic
    fun encodeToString(input: ByteArray, flags: Int): String {
        val enc = if (flags and NO_PADDING != 0) java.util.Base64.getEncoder().withoutPadding()
                  else java.util.Base64.getEncoder()
        val s = enc.encodeToString(input)
        return if (flags and NO_WRAP != 0) s else s.chunked(76).joinToString("\n", postfix = "\n")
    }
}
