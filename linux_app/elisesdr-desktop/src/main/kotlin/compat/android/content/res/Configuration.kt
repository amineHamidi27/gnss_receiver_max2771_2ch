// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux desktop stand-in for android.content.res.Configuration (orientation only): the window
// is "landscape" when wider than tall, which selects the side navigation rail layouts.

package android.content.res

class Configuration(@JvmField var orientation: Int = ORIENTATION_LANDSCAPE) {
    companion object {
        const val ORIENTATION_PORTRAIT = 1
        const val ORIENTATION_LANDSCAPE = 2
    }
}
