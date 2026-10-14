// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package android.util

/** Linux desktop stand-in for android.util.Log: messages go to the standard error stream. */
object Log {
    private fun out(level: Char, tag: String?, msg: String, tr: Throwable? = null): Int {
        System.err.println("$level/$tag: $msg")
        tr?.printStackTrace()
        return 0
    }
    @JvmStatic fun v(tag: String?, msg: String) = out('V', tag, msg)
    @JvmStatic fun d(tag: String?, msg: String) = out('D', tag, msg)
    @JvmStatic fun i(tag: String?, msg: String) = out('I', tag, msg)
    @JvmStatic fun w(tag: String?, msg: String) = out('W', tag, msg)
    @JvmStatic fun w(tag: String?, msg: String, tr: Throwable?) = out('W', tag, msg, tr)
    @JvmStatic fun e(tag: String?, msg: String) = out('E', tag, msg)
    @JvmStatic fun e(tag: String?, msg: String, tr: Throwable?) = out('E', tag, msg, tr)
}
