// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package android.net

import java.io.File

/** Linux desktop stand-in for android.net.Uri: a local file. */
class Uri(val file: File) {
    override fun toString() = file.toURI().toString()
}
