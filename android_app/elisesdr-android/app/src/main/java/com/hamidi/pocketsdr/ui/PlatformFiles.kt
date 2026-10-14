// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.ui

/**
 * File chooser of the platform, set by the app shell (Linux: desktop Main.kt). Null hides the
 * "Open a config file…" button. [openConf] shows the chooser and calls back with the file name
 * and its text.
 */
object PlatformFiles {
    var openConf: ((onPicked: (name: String, text: String) -> Unit) -> Unit)? = null
}
