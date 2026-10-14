// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package android.app

import java.io.File

/** Linux desktop stand-in for android.app.ActivityManager: free memory from /proc/meminfo. */
class ActivityManager {
    class MemoryInfo {
        @JvmField var availMem: Long = 0
        @JvmField var totalMem: Long = 0
        @JvmField var lowMemory: Boolean = false
    }

    fun getMemoryInfo(out: MemoryInfo) {
        val kb = runCatching {
            File("/proc/meminfo").readLines().associate { l ->
                val (k, v) = l.split(':', limit = 2)
                k.trim() to (v.trim().substringBefore(' ').toLongOrNull() ?: 0L)
            }
        }.getOrDefault(emptyMap())
        out.totalMem = (kb["MemTotal"] ?: 0L) * 1024
        out.availMem = (kb["MemAvailable"] ?: kb["MemFree"] ?: 0L) * 1024
        out.lowMemory = out.availMem < 256L * 1024 * 1024
    }
}
