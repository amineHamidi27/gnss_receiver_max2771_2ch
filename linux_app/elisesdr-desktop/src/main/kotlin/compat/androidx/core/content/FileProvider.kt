// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package androidx.core.content

import android.content.Context
import android.net.Uri
import java.io.File

/** Linux desktop stand-in for androidx.core.content.FileProvider: no URI permission needed. */
object FileProvider {
    @JvmStatic
    fun getUriForFile(context: Context, authority: String, file: File): Uri = Uri(file)
}
