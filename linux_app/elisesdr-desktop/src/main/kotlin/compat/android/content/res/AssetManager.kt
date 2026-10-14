// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux desktop stand-in for android.content.res.AssetManager: the Android "assets" folder
// (Pocket SDR configs, FX2 firmware) read from a directory on disk.

package android.content.res

import java.io.File
import java.io.FileNotFoundException
import java.io.InputStream

class AssetManager(private val root: File) {
    fun list(path: String): Array<String>? = File(root, path).list()?.sorted()?.toTypedArray()

    fun open(fileName: String): InputStream {
        val f = File(root, fileName)
        if (!f.isFile) throw FileNotFoundException("asset not found: $fileName (in $root)")
        return f.inputStream()
    }
}
