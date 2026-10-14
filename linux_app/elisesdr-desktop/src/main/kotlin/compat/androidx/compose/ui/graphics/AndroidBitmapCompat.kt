// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package androidx.compose.ui.graphics

import org.jetbrains.skia.ColorAlphaType
import org.jetbrains.skia.Image
import org.jetbrains.skia.ImageInfo

/** android.graphics.Bitmap.asImageBitmap() for the desktop Bitmap stand-in (via Skia). */
fun android.graphics.Bitmap.asImageBitmap(): ImageBitmap {
    val bytes = ByteArray(width * height * 4)
    for (i in pixels.indices) {                     // ARGB int -> BGRA bytes (Skia N32, little endian)
        val p = pixels[i]
        bytes[4 * i] = p.toByte()
        bytes[4 * i + 1] = (p shr 8).toByte()
        bytes[4 * i + 2] = (p shr 16).toByte()
        bytes[4 * i + 3] = (p ushr 24).toByte()
    }
    val info = ImageInfo.makeN32(width, height, ColorAlphaType.UNPREMUL)
    return Image.makeRaster(info, bytes, width * 4).toComposeImageBitmap()
}
